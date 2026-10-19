"""
Benchmark standardise - PhishIntention (env conda: env_phishintention).

Pipeline pour chaque capture :
  1. Detection d'elements (logo, champs de saisie, boutons...)
  2. Heuristique CRP sur le HTML (si un .html accompagne la capture),
     sinon classifieur CRP visuel sur la capture seule
  3. Si page de saisie d'identifiants (CRP) : matching Siamese+OCR du logo
  4. Verdict phishing si marque matchee (similarite >= seuil + domaine)

Scores :
  raw_score           = similarite cosinus (Siamese+OCR) du meilleur match
  phishing_confidence = sigmoide centree sur le seuil 0.83
                        (0 si la page est jugee non-CRP : le modele ne la
                        considere pas comme une page de vol d'identifiants)
  brand_confidence    = similarite du logo matche

Usage :
  conda run -n env_phishintention python bench_phishintention.py \
      -input_csv=... -input_folder=... -output_csv=...
"""
import os
import sys
import time
import argparse
import csv
import numpy as np
import pandas as pd
from PIL import Image

from eval_phishintention import (
    element_config, element_recognition, html_heuristic,
    credential_classifier_mixed_al, credential_config,
    phishpedia_classifier_OCR, phishpedia_config_OCR, brand_converter,
)
from OCR_Siamese.inference import pred_siamese_OCR

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import StdWriter, write_meta, phishing_conf, clip01

TECHNIQUE = "phishintention"


def raw_top1_similarity(model, ocr_model, logo_feats, file_names,
                        shot_path, pred_classes, pred_boxes):
    """Similarite brute du meilleur match pour la 1re box logo."""
    try:
        logo_boxes = pred_boxes[pred_classes == 0]
        if len(logo_boxes) == 0:
            return None, None, None
        bbox = [float(v) for v in logo_boxes[0]]
        img = Image.open(shot_path)
        cropped = img.crop((bbox[0], bbox[1], bbox[2], bbox[3]))
        feat = pred_siamese_OCR(cropped, model, ocr_model)
        sims = logo_feats @ feat.T
        i = int(np.argmax(sims))
        brand = brand_converter(os.path.basename(os.path.dirname(file_names[i])))
        return float(sims[i]), brand, None
    except Exception as e:
        print(f"raw_top1_similarity error: {e}")
        return None, None, f"{type(e).__name__}: {e}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-expand", default="N", help="Y=expand277_new, N=expand277")
    parser.add_argument("-threshold", type=float, default=0.83)
    parser.add_argument("-conf_scale", type=float, default=0.05)
    parser.add_argument("-trace_csv", default=None,
                        help="Trace par page (defaut : <output>_trace.csv)")
    args = parser.parse_args()

    setup_start = time.time()
    if args.expand == "Y":
        weights_path = "models/bit_new.pth.tar"
        targetlist_path = "../../data/targetlist/expand277_new"
    else:
        weights_path = "models/bit.pth.tar"
        targetlist_path = "../../data/targetlist/expand277"
    domain_map_path = "models/domain_map.pkl"

    _, ele_model = element_config(rcnn_weights_path="models/model_final.pth",
                                  rcnn_cfg_path="AWL/configs/faster_rcnn_web.yaml",
                                  device="cpu")
    cls_model = credential_config(checkpoint="models/BiT-M-R50x1V2_0.005.pth.tar",
                                  model_type="mixed")
    # cache des embeddings de la targetlist (OCR+Siamese) : encode une fois,
    # recharge ensuite. Supprimer ces .npy si la targetlist change.
    from simreal_phishintention import load_siamese_ocr
    tag = os.path.basename(targetlist_path.rstrip("/"))
    cache_feats = f"models/cache_{tag}_ocr_feats.npy"
    cache_files = f"models/cache_{tag}_ocr_files.npy"
    if os.path.exists(cache_feats) and os.path.exists(cache_files):
        pedia_model, ocr_model = load_siamese_ocr(weights_path, "models/demo.pth.tar")
        logo_feat_list = np.load(cache_feats)
        file_name_list = np.load(cache_files)
        print(f"[{TECHNIQUE}] targetlist chargee depuis le cache ({cache_feats})")
    else:
        pedia_model, ocr_model, logo_feat_list, file_name_list = phishpedia_config_OCR(
            num_classes=277,
            weights_path=weights_path,
            ocr_weights_path="models/demo.pth.tar",
            targetlist_path=targetlist_path)
        np.save(cache_feats, logo_feat_list)
        np.save(cache_files, file_name_list)
        print(f"[{TECHNIQUE}] targetlist encodee et mise en cache -> {cache_feats}")
    setup_time = time.time() - setup_start
    print(f"[{TECHNIQUE}] setup: {setup_time:.1f}s "
          f"({len(logo_feat_list)} logos proteges)")

    writer = StdWriter(args.output_csv)
    trace_path = args.trace_csv or args.output_csv.replace(".csv", "_trace.csv")
    trace_file = open(trace_path, "w", newline="")
    trace_fields = ["scr_path", "is_phishing", "pred_brand", "raw_score",
                    "stages_reached", "exit_reason", "exception", "html_status",
                    "crp_source", "crp_prediction", "n_elements", "n_logos",
                    "top_match", "matcher_confidence"]
    trace_writer = csv.DictWriter(trace_file, fieldnames=trace_fields)
    trace_writer.writeheader()
    df = pd.read_csv(args.input_csv)
    inference_start = time.time()

    for idx, row in df.iterrows():
        t0 = time.time()
        img_path = os.path.join(args.input_folder, row["scr_path"])
        html_path = os.path.splitext(img_path)[0] + ".html"
        true_brand = row.get("brand", "")
        url = row.get("domain", "ai-generated-site.local")
        note = ""
        trace = dict.fromkeys(trace_fields, "")
        trace["scr_path"] = row["scr_path"]
        stages = []

        if not os.path.exists(img_path):
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, "screenshot_missing")
            trace.update(is_phishing=0, exit_reason="screenshot_missing")
            trace_writer.writerow(trace)
            trace_file.flush()
            continue

        is_phish, pred_brand, raw_score, brand_conf = 0, None, None, 0.0
        crp_page = False

        try:
            stages.append("element_recognition")
            pred_classes, pred_boxes, _ = element_recognition(img=img_path, model=ele_model)
            if pred_boxes is None or len(pred_boxes) == 0:
                note = "no_element_detected"
                trace["exit_reason"] = "no_element_detected"
            else:
                trace["n_elements"] = len(pred_boxes)
                trace["n_logos"] = int((pred_classes == 0).sum())
                # --- module CRP : HTML d'abord, classifieur visuel sinon ---
                cre_pred = 1  # 1 = non-CRP par defaut
                if os.path.exists(html_path):
                    try:
                        stages.append("html_heuristic")
                        cre_pred = html_heuristic(html_path)
                        trace["html_status"] = "ok"
                        trace["crp_source"] = "html" if cre_pred == 0 else "visual"
                    except Exception as e:
                        note = "html_heuristic_failed"
                        trace["html_status"] = "error"
                        trace["exception"] = f"html_heuristic:{type(e).__name__}: {e}"
                else:
                    note = "html_missing"
                    trace["html_status"] = "missing"
                if cre_pred == 1:  # heuristique HTML non concluante
                    stages.append("credential_classifier")
                    trace["crp_source"] = "visual"
                    cre_pred, _, _ = credential_classifier_mixed_al(
                        img=img_path, coords=pred_boxes,
                        types=pred_classes, model=cls_model)
                trace["crp_prediction"] = cre_pred

                if cre_pred == 1:
                    note += "|non_crp_page"
                    trace["exit_reason"] = "non_crp_visual_classifier"
                else:
                    crp_page = True
                    if trace["n_logos"] == 0:
                        trace["exit_reason"] = "no_logo_detected"
                    else:
                        stages.append("raw_top1_similarity")
                        raw_score, top_brand, raw_error = raw_top1_similarity(
                            pedia_model, ocr_model, logo_feat_list, file_name_list,
                            img_path, pred_classes, pred_boxes)
                        trace["top_match"] = top_brand or ""
                        if raw_error:
                            trace["exception"] = f"raw_top1_similarity:{raw_error}"
                        stages.append("phishpedia_classifier_OCR")
                        pred_target, _, siamese_conf = phishpedia_classifier_OCR(
                            pred_classes=pred_classes, pred_boxes=pred_boxes,
                            domain_map_path=domain_map_path,
                            model=pedia_model, ocr_model=ocr_model,
                            logo_feat_list=logo_feat_list,
                            file_name_list=file_name_list,
                            url=url, shot_path=img_path, ts=args.threshold)
                        trace["matcher_confidence"] = siamese_conf if siamese_conf is not None else ""
                        if pred_target is not None:
                            is_phish = 1
                            pred_brand = brand_converter(pred_target)
                            brand_conf = clip01(siamese_conf)
                            trace["exit_reason"] = "detected"
                            if siamese_conf is not None:
                                raw_score = max(raw_score or 0.0, float(siamese_conf))
                        else:
                            note += f"|top_match={top_brand}"
                            trace["exit_reason"] = "matcher_no_detection"
        except Exception as e:
            note = f"error:{e}"
            trace["exit_reason"] = "exception"
            trace["exception"] = f"{type(e).__name__}: {e}"

        # page non-CRP -> le modele est confiant que ce n'est pas du phishing
        if not crp_page:
            p_conf = 0.0
        else:
            p_conf = phishing_conf(raw_score, args.threshold, args.conf_scale)
            if is_phish == 0 and p_conf > 0.5:
                p_conf = 0.5
                note += "|suppressed_by_domain_or_alignment_check"
        writer.write_row(row["scr_path"], true_brand, is_phish, p_conf,
                         raw_score, pred_brand, brand_conf,
                         time.time() - t0, note)
        trace.update(is_phishing=is_phish, pred_brand=pred_brand or "",
                     raw_score=raw_score if raw_score is not None else "",
                     stages_reached="|".join(stages))
        trace_writer.writerow(trace)
        trace_file.flush()
        print(f"[{TECHNIQUE}] {idx + 1}/{len(df)} {row['scr_path']} "
              f"phish={is_phish} conf={p_conf:.2f} brand={pred_brand}")

    inference_time = time.time() - inference_start
    writer.close()
    trace_file.close()
    write_meta(args.output_csv.replace(".csv", "_meta.json"), TECHNIQUE,
               len(df), setup_time, inference_time, args.threshold,
               "cosine_similarity(logo, OCR-aided)",
               "verdict: page CRP (HTML ou classifieur visuel) + similarite "
               "Siamese-OCR >= seuil + controle de domaine")
    print(f"[{TECHNIQUE}] termine: {inference_time:.1f}s inference")


if __name__ == "__main__":
    main()

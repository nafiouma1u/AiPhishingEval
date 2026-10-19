"""
Worker persistant - PhishIntention (env_phishintention).

Charge RCNN + classifieur CRP + Siamese-OCR + cache targetlist UNE fois, puis
score les captures a la demande (protocole JSON stdin/stdout), sans recharger.
Meme protocole que worker_phishpedia.py.
"""
import os
import sys
import json
import time
import argparse
import numpy as np
from PIL import Image

from eval_phishintention import (element_config, element_recognition, html_heuristic,
                                 credential_classifier_mixed_al, credential_config,
                                 phishpedia_classifier_OCR, phishpedia_config_OCR,
                                 brand_converter)
from OCR_Siamese.inference import pred_siamese_OCR
from simreal_phishintention import load_siamese_ocr

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import normalize_similarity, norm_brand  # noqa: E402

TECH = "phishintention"
SCORE_TYPE = "cosine_similarity(logo, OCR-aided)"
DIRECTION = "higher=more_similar"


def load(expand):
    if expand == "Y":
        weights, tl = "models/bit_new.pth.tar", "../../data/targetlist/expand277_new"
    else:
        weights, tl = "models/bit.pth.tar", "../../data/targetlist/expand277"
    _, ele = element_config(rcnn_weights_path="models/model_final.pth",
                            rcnn_cfg_path="AWL/configs/faster_rcnn_web.yaml", device="cpu")
    cls = credential_config(checkpoint="models/BiT-M-R50x1V2_0.005.pth.tar", model_type="mixed")
    tag = os.path.basename(tl.rstrip("/"))
    cf, cff = f"models/cache_{tag}_ocr_feats.npy", f"models/cache_{tag}_ocr_files.npy"
    if os.path.exists(cf) and os.path.exists(cff):
        model, ocr = load_siamese_ocr(weights, "models/demo.pth.tar")
        feats, files = np.load(cf), np.load(cff)
    else:
        model, ocr, feats, files = phishpedia_config_OCR(
            num_classes=277, weights_path=weights, ocr_weights_path="models/demo.pth.tar",
            targetlist_path=tl)
        np.save(cf, feats)
        np.save(cff, files)
    brands = np.array([norm_brand(os.path.basename(os.path.dirname(str(p)))) for p in files])
    return ele, cls, model, ocr, feats, files, brands


def score_one(ele, cls, model, ocr, feats, files, brands, shot, brand, domain, ts):
    t0 = time.time()
    out = {"phishing": "no", "flagged": False, "pred_brand": None, "sim_real": "",
           "sim_max": "", "th": normalize_similarity(ts, SCORE_TYPE, DIRECTION),
           "max_brand": None, "time": 0.0}
    if not os.path.exists(shot):
        out["time"] = round(time.time() - t0, 4); out["note"] = "screenshot_missing"; return out

    pred_classes, pred_boxes, _ = element_recognition(img=shot, model=ele)
    if pred_boxes is None or len(pred_boxes) == 0:
        out["time"] = round(time.time() - t0, 4); return out

    # porte CRP : HTML (site.html du meme dossier) sinon classifieur visuel
    html_path = os.path.join(os.path.dirname(shot), "site.html")
    cre_pred = 1
    if os.path.exists(html_path):
        try:
            cre_pred = html_heuristic(html_path)
        except Exception:
            pass
    if cre_pred == 1:
        cre_pred, _, _ = credential_classifier_mixed_al(img=shot, coords=pred_boxes,
                                                        types=pred_classes, model=cls)
    if cre_pred == 1:
        out["time"] = round(time.time() - t0, 4); out["note"] = "non_crp"; return out

    # page CRP -> matching OCR-Siamese sur le 1er logo
    logo_boxes = pred_boxes[pred_classes == 0]
    if len(logo_boxes) > 0:
        b = [float(v) for v in logo_boxes[0]]
        cropped = Image.open(shot).crop((b[0], b[1], b[2], b[3]))
        feat = pred_siamese_OCR(cropped, model, ocr)
        sims = feats @ feat.T
        j = int(np.argmax(sims))
        out["sim_max"] = normalize_similarity(float(sims[j]), SCORE_TYPE, DIRECTION)
        out["max_brand"] = brand_converter(os.path.basename(os.path.dirname(str(files[j]))))
        mask = brands == norm_brand(brand)
        if mask.any():
            out["sim_real"] = normalize_similarity(float(sims[mask].max()), SCORE_TYPE, DIRECTION)

    pred_target, _, _ = phishpedia_classifier_OCR(
        pred_classes=pred_classes, pred_boxes=pred_boxes, domain_map_path="models/domain_map.pkl",
        model=model, ocr_model=ocr, logo_feat_list=feats, file_name_list=files,
        url=domain, shot_path=shot, ts=ts)
    if pred_target is not None:
        out["phishing"], out["flagged"] = "yes", True
        out["pred_brand"] = brand_converter(pred_target)
    out["time"] = round(time.time() - t0, 4)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-expand", default="N")
    p.add_argument("-threshold", type=float, default=0.83)
    args = p.parse_args()

    real_out = sys.stdout
    sys.stdout = sys.stderr
    ele, cls, model, ocr, feats, files, brands = load(args.expand)
    print(f"[{TECH}] READY ({len(feats)} logos)", file=sys.stderr, flush=True)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as e:
            print(json.dumps({"error": f"bad_request:{e}"}), file=real_out, flush=True); continue
        if req.get("cmd") == "quit":
            break
        try:
            res = score_one(ele, cls, model, ocr, feats, files, brands,
                            req["screenshot"], req.get("brand", ""),
                            req.get("domain", "ai-generated-site.local"), args.threshold)
        except Exception as e:
            res = {"error": f"score_error:{e}", "flagged": False}
        print(json.dumps(res), file=real_out, flush=True)


if __name__ == "__main__":
    main()

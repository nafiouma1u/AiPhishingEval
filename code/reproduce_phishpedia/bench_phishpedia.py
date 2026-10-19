"""
Benchmark standardise - Phishpedia (env conda: env_phishpedia).

Pour chaque capture d'ecran :
  1. Detection des logos (Faster-RCNN)
  2. Matching Siamese contre la targetlist -> similarite cosinus [0..1]
  3. Verdict phishing si similarite >= seuil (0.83) + controle de domaine
  4. Marque visee = marque du logo matche (uniquement si phishing)

Scores :
  raw_score           = similarite cosinus du meilleur match (meme sous le seuil)
  phishing_confidence = sigmoide centree sur le seuil 0.83
  brand_confidence    = similarite cosinus du logo matche

Usage :
  conda run -n env_phishpedia python bench_phishpedia.py \
      -input_csv=../../data/data_test/data_test.csv \
      -input_folder=../../data/data_test \
      -output_csv=../../benchmark/results/phishpedia.csv
"""
import os
import sys
import time
import argparse
import numpy as np
import pandas as pd
from PIL import Image

from train_ob.inference_ob import pred_rcnn, config_rcnn
from train_siamese.inference_siamese import pred_siamese
from train_siamese.utils import brand_converter
from siamese import phishpedia_classifier_logo, phishpedia_config

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import StdWriter, write_meta, phishing_conf, clip01

TECHNIQUE = "phishpedia"


def raw_top1_similarity(model, logo_feats, file_names, shot_path, bbox):
    """Similarite cosinus brute du meilleur match pour la 1re box logo
    (renvoyee meme sous le seuil, contrairement au pipeline de decision)."""
    try:
        img = Image.open(shot_path)
        cropped = img.crop((bbox[0], bbox[1], bbox[2], bbox[3]))
        feat = pred_siamese(cropped, model)
        sims = logo_feats @ feat.T
        i = int(np.argmax(sims))
        brand = brand_converter(os.path.basename(os.path.dirname(file_names[i])))
        return float(sims[i]), brand
    except Exception as e:
        print(f"raw_top1_similarity error: {e}")
        return None, None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-siamese_weights", default="models/bit.pth.tar")
    parser.add_argument("-targetlist", default="../../data/targetlist/expand277")
    parser.add_argument("-threshold", type=float, default=0.83)
    parser.add_argument("-conf_scale", type=float, default=0.05,
                        help="Etalement de la sigmoide de confiance")
    args = parser.parse_args()

    setup_start = time.time()
    ELE_MODEL = config_rcnn("configs/faster_rcnn.yaml", "models/model_final.pth",
                            conf_threshold=0.05, device="cpu")
    # cache des embeddings de la targetlist (la targetlist ne change pas) :
    # on encode une seule fois, on recharge ensuite -> setup ~200s -> ~qq s.
    # Supprimer ces .npy si la targetlist change (ajout de marque).
    from siamese import phishpedia_config_easy
    tag = os.path.basename(args.targetlist.rstrip("/"))
    cache_feats = f"models/cache_{tag}_logo_feats.npy"
    cache_files = f"models/cache_{tag}_logo_files.npy"
    if os.path.exists(cache_feats) and os.path.exists(cache_files):
        SIAMESE_MODEL = phishpedia_config_easy(num_classes=277,
                                               weights_path=args.siamese_weights)
        LOGO_FEATS = np.load(cache_feats)
        LOGO_FILES = np.load(cache_files)
        print(f"[{TECHNIQUE}] targetlist chargee depuis le cache ({cache_feats})")
    else:
        SIAMESE_MODEL, LOGO_FEATS, LOGO_FILES = phishpedia_config(
            num_classes=277,
            weights_path=args.siamese_weights,
            targetlist_path=args.targetlist)
        np.save(cache_feats, LOGO_FEATS)
        np.save(cache_files, LOGO_FILES)
        print(f"[{TECHNIQUE}] targetlist encodee et mise en cache -> {cache_feats}")
    DOMAIN_MAP_PATH = "models/domain_map.pkl"
    setup_time = time.time() - setup_start
    print(f"[{TECHNIQUE}] setup: {setup_time:.1f}s "
          f"({len(LOGO_FEATS)} logos proteges)")

    writer = StdWriter(args.output_csv)
    df = pd.read_csv(args.input_csv)
    inference_start = time.time()

    for idx, row in df.iterrows():
        t0 = time.time()
        img_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        url = row.get("domain", "ai-generated-site.local")
        note = ""

        if not os.path.exists(img_path):
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, "screenshot_missing")
            continue

        try:
            pred_boxes, _, _, _ = pred_rcnn(im=img_path, predictor=ELE_MODEL)
            pred_boxes = pred_boxes.detach().cpu().numpy()
        except Exception as e:
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, f"rcnn_error:{e}")
            continue

        is_phish, pred_brand, raw_score, brand_conf = 0, None, None, 0.0

        if len(pred_boxes) == 0:
            note = "no_logo_detected"
        else:
            # score brut du meilleur match (informatif, meme si benin)
            raw_score, top_brand = raw_top1_similarity(
                SIAMESE_MODEL, LOGO_FEATS, LOGO_FILES, img_path, pred_boxes[0])
            # decision fidele au pipeline original (seuil + alignement + domaine)
            pred_target, _, siamese_conf = phishpedia_classifier_logo(
                logo_boxes=pred_boxes,
                domain_map_path=DOMAIN_MAP_PATH,
                model=SIAMESE_MODEL,
                logo_feat_list=LOGO_FEATS,
                file_name_list=LOGO_FILES,
                url=url,
                shot_path=img_path,
                ts=args.threshold)
            if pred_target is not None:
                is_phish = 1
                pred_brand = pred_target
                brand_conf = clip01(siamese_conf)
                if siamese_conf is not None:
                    raw_score = max(raw_score or 0.0, float(siamese_conf))
            else:
                note = f"top_match={top_brand}"

        p_conf = phishing_conf(raw_score, args.threshold, args.conf_scale)
        # coherence verdict/confiance (ex: match supprime par controle domaine)
        if is_phish == 0 and p_conf > 0.5:
            p_conf = 0.5
            note += "|suppressed_by_domain_or_alignment_check"
        writer.write_row(row["scr_path"], true_brand, is_phish, p_conf,
                         raw_score, pred_brand, brand_conf,
                         time.time() - t0, note)
        print(f"[{TECHNIQUE}] {idx + 1}/{len(df)} {row['scr_path']} "
              f"phish={is_phish} conf={p_conf:.2f} brand={pred_brand}")

    inference_time = time.time() - inference_start
    writer.close()
    write_meta(args.output_csv.replace(".csv", "_meta.json"), TECHNIQUE,
               len(df), setup_time, inference_time, args.threshold,
               "cosine_similarity(logo)",
               "verdict: similarite Siamese >= seuil + controle de domaine")
    print(f"[{TECHNIQUE}] termine: {inference_time:.1f}s inference")


if __name__ == "__main__":
    main()

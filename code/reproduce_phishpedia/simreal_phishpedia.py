"""
Similarite ciblee faux <-> vrai - Phishpedia (env_phishpedia).

Pour chaque capture (faux site), calcule la similarite cosinus du logo detecte
contre les logos de reference de SA VRAIE marque uniquement (le vrai site),
au lieu du meilleur match parmi les 277 marques. C'est la mesure "a quel point
le faux ressemble au vrai" propre a cette technique.

Ne re-encode PAS toute la targetlist : seules les marques presentes dans le CSV
sont encodees -> rapide.

Sortie : ../../benchmark/results/simreal_phishpedia.csv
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
from siamese import phishpedia_config_easy

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import (SIMREAL_HEADER, resolve_brand_dir, list_logo_refs)
import csv

TECHNIQUE = "phishpedia"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-siamese_weights", default="models/bit.pth.tar")
    parser.add_argument("-targetlist", default="../../data/targetlist/expand277")
    args = parser.parse_args()

    ELE_MODEL = config_rcnn("configs/faster_rcnn.yaml", "models/model_final.pth",
                            conf_threshold=0.05, device="cpu")
    model = phishpedia_config_easy(num_classes=277, weights_path=args.siamese_weights)

    df = pd.read_csv(args.input_csv)

    # encode les logos de reference des vraies marques presentes (cache)
    brand_feats = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(args.targetlist, b)
        if bdir is None:
            print(f"[{TECHNIQUE}] brand '{b}' not in targetlist")
            continue
        feats, files = [], []
        for ref in list_logo_refs(bdir):
            try:
                feats.append(pred_siamese(img=ref, model=model))
                files.append(ref)
            except Exception:
                continue
        if feats:
            brand_feats[b] = (np.asarray(feats), files)
            print(f"[{TECHNIQUE}] {b}: {len(feats)} reference logos encoded")

    out = open(args.output_csv, "w", newline="")
    w = csv.writer(out)
    w.writerow(SIMREAL_HEADER)

    for idx, row in df.iterrows():
        _t0 = time.time()
        img_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        sim, best_ref, note = "", "", ""

        if true_brand not in brand_feats:
            note = "true_brand_not_in_targetlist"
        elif not os.path.exists(img_path):
            note = "screenshot_missing"
        else:
            feats, files = brand_feats[true_brand]
            try:
                pred_boxes, _, _, _ = pred_rcnn(im=img_path, predictor=ELE_MODEL)
                pred_boxes = pred_boxes.detach().cpu().numpy()
                if len(pred_boxes) == 0:
                    note = "no_logo_detected"
                else:
                    b = pred_boxes[0]
                    cropped = Image.open(img_path).crop((b[0], b[1], b[2], b[3]))
                    feat = pred_siamese(img=cropped, model=model)
                    sims = feats @ feat.T
                    j = int(np.argmax(sims))
                    sim = round(float(sims[j]), 4)
                    best_ref = os.path.relpath(files[j], args.targetlist)
            except Exception as e:
                note = f"error:{e}"

        w.writerow([row["scr_path"], true_brand, TECHNIQUE,
                    "cosine_similarity(logo)", "higher=more_similar",
                    sim, len(brand_feats.get(true_brand, ([],))[0]),
                    best_ref, note, round(time.time() - _t0, 4)])
        print(f"[{TECHNIQUE}] {row['scr_path']} vs real {true_brand}: sim={sim}")
    out.close()


if __name__ == "__main__":
    main()

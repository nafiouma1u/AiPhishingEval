"""
Similarite ciblee faux <-> vrai - PhishIntention (env_phishintention).

Similarite cosinus (Siamese enrichi OCR) du logo detecte contre les logos de
reference de SA VRAIE marque uniquement (expand277/<marque>).

Charge le modele Siamese+OCR sans encoder toute la targetlist (seules les
vraies marques du CSV sont encodees) -> rapide.

Sortie : ../../benchmark/results/simreal_phishintention.csv
"""
import os
import sys
import csv
import time
import argparse
import numpy as np
import pandas as pd
from PIL import Image
from collections import OrderedDict
import torch

from eval_phishintention import element_config, element_recognition
from OCR_Siamese.demo import ocr_model_config
from OCR_Siamese.inference import pred_siamese_OCR
from OCR_Siamese.models import KNOWN_MODELS

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import (SIMREAL_HEADER, resolve_brand_dir, list_logo_refs)

TECHNIQUE = "phishintention"


def load_siamese_ocr(weights_path, ocr_weights_path, num_classes=277):
    """Charge le modele Siamese + OCR (sans encoder la targetlist)."""
    ocr_model = ocr_model_config(checkpoint=ocr_weights_path)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = KNOWN_MODELS["BiT-M-R50x1"](head_size=num_classes, zero_head=True)
    # 1er chargement tolerant (sans la tete de classification)
    checkpoint = torch.load(weights_path, map_location=device)
    if "model" in checkpoint:
        partial = OrderedDict(checkpoint["model"])
        for k in ["additionalfc.conv_add.weight", "additionalfc.conv_add.bias"]:
            partial.pop(k, None)
        model.load_state_dict(partial, strict=False)
    # 2e chargement strict sur des poids frais (toutes les cles presentes)
    weights = torch.load(weights_path, map_location=device)
    weights = weights["model"] if "model" in weights else weights
    new_state = OrderedDict()
    for k, v in weights.items():
        new_state[k.split("module.")[1] if k.startswith("module") else k] = v
    model.load_state_dict(new_state)
    model.to(device)
    model.eval()
    return model, ocr_model


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-expand", default="N")
    args = parser.parse_args()

    if args.expand == "Y":
        weights_path = "models/bit_new.pth.tar"
        targetlist_path = "../../data/targetlist/expand277_new"
    else:
        weights_path = "models/bit.pth.tar"
        targetlist_path = "../../data/targetlist/expand277"

    _, ele_model = element_config(rcnn_weights_path="models/model_final.pth",
                                  rcnn_cfg_path="AWL/configs/faster_rcnn_web.yaml",
                                  device="cpu")
    model, ocr_model = load_siamese_ocr(weights_path, "models/demo.pth.tar")

    df = pd.read_csv(args.input_csv)

    brand_feats = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(targetlist_path, b)
        if bdir is None:
            print(f"[{TECHNIQUE}] brand '{b}' not in targetlist")
            continue
        feats, files = [], []
        for ref in list_logo_refs(bdir):
            try:
                feats.append(pred_siamese_OCR(ref, model, ocr_model))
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
                pred_classes, pred_boxes, _ = element_recognition(img=img_path, model=ele_model)
                logo_boxes = pred_boxes[pred_classes == 0] if pred_boxes is not None else []
                if len(logo_boxes) == 0:
                    note = "no_logo_detected"
                else:
                    b = [float(v) for v in logo_boxes[0]]
                    cropped = Image.open(img_path).crop((b[0], b[1], b[2], b[3]))
                    feat = pred_siamese_OCR(cropped, model, ocr_model)
                    sims = feats @ feat.T
                    j = int(np.argmax(sims))
                    sim = round(float(sims[j]), 4)
                    best_ref = os.path.relpath(files[j], targetlist_path)
            except Exception as e:
                note = f"error:{e}"

        w.writerow([row["scr_path"], true_brand, TECHNIQUE,
                    "cosine_similarity(logo, OCR-aided)", "higher=more_similar",
                    sim, len(brand_feats.get(true_brand, ([],))[0]),
                    best_ref, note, round(time.time() - _t0, 4)])
        print(f"[{TECHNIQUE}] {row['scr_path']} vs real {true_brand}: sim={sim}")
    out.close()


if __name__ == "__main__":
    main()

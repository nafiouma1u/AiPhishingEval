"""
Similarite ciblee faux <-> vrai - Involution (env_involution).

Similarite cosinus (embedding RedNet/involution) du logo croppe du faux site
contre les logos de reference de SA VRAIE marque (expand277/<marque>).

Reutilise les crops <capture>_crop_logo.png produits par object_detection ;
si absent, la ligne est marquee no_logo_crop (relancer crop_logo.py avant).

Sortie : ../../../benchmark/results/simreal_involution.csv
"""
import os
import sys
import csv
import time
import argparse
import numpy as np
import cv2
import pandas as pd
import paddle
import paddle.nn as nn
import paddle.vision.transforms as T
from sklearn.metrics.pairwise import cosine_similarity

from model import RedNet, BottleneckBlock

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "benchmark"))
from confidence import (SIMREAL_HEADER, resolve_brand_dir, list_logo_refs)

TECHNIQUE = "involution"

TRANSFORMS = T.Compose([
    T.Resize((224, 224)),
    T.Normalize(mean=[123.675, 116.28, 103.53], std=[58.395, 57.12, 57.375],
                to_rgb=True, data_format="HWC"),
    T.ToTensor(),
])


class FeatureExtractor(nn.Layer):
    def __init__(self, pretrained_model):
        super().__init__()
        self.pretrained_model = pretrained_model
        self.pretrained_model.fc = nn.Identity()

    def forward(self, x):
        return self.pretrained_model(x)


def embed(extractor, paths):
    imgs, ok = [], []
    for p in paths:
        img = cv2.imread(p)
        if img is None:
            continue
        imgs.append(TRANSFORMS(img.astype("float32")))
        ok.append(p)
    if not imgs:
        return np.empty((0, 1)), []
    batch = paddle.stack(imgs)
    with paddle.no_grad():
        feats = extractor(batch).numpy()
    return feats, ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-weights", default="finetune277_models/final.pdparams")
    parser.add_argument("-targetlist", default="../../../data/targetlist/expand277")
    args = parser.parse_args()

    model = RedNet(BottleneckBlock, 26)
    model.set_dict(paddle.load(args.weights))
    extractor = FeatureExtractor(model)
    extractor.eval()

    df = pd.read_csv(args.input_csv)

    brand_feats = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(args.targetlist, b)
        if bdir is None:
            print(f"[{TECHNIQUE}] brand '{b}' not in targetlist")
            continue
        feats, files = embed(extractor, list_logo_refs(bdir))
        if len(feats):
            brand_feats[b] = (feats, files)
            print(f"[{TECHNIQUE}] {b}: {len(files)} reference logos encoded")

    out = open(args.output_csv, "w", newline="")
    w = csv.writer(out)
    w.writerow(SIMREAL_HEADER)

    for idx, row in df.iterrows():
        _t0 = time.time()
        true_brand = row.get("brand", "")
        crop_path = os.path.join(args.input_folder,
                                 row["scr_path"].replace(".png", "_crop_logo.png"))
        sim, best_ref, note = "", "", ""

        if true_brand not in brand_feats:
            note = "true_brand_not_in_targetlist"
        elif not os.path.exists(crop_path):
            note = "no_logo_crop (relancer crop_logo.py)"
        else:
            try:
                feat, _ = embed(extractor, [crop_path])
                feats, files = brand_feats[true_brand]
                sims = cosine_similarity(feat, feats)[0]
                j = int(np.argmax(sims))
                sim = round(float(sims[j]), 4)
                best_ref = os.path.relpath(files[j], args.targetlist)
            except Exception as e:
                note = f"error:{e}"

        w.writerow([row["scr_path"], true_brand, TECHNIQUE,
                    "cosine_similarity(logo, RedNet)", "higher=more_similar",
                    sim, len(brand_feats.get(true_brand, ([],))[0]),
                    best_ref, note, round(time.time() - _t0, 4)])
        print(f"[{TECHNIQUE}] {row['scr_path']} vs real {true_brand}: sim={sim}")
    out.close()


if __name__ == "__main__":
    main()

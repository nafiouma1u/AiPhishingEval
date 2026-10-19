"""
Instrumentation - Involution (env_involution). NE MODIFIE PAS le coeur.

Expose les details du calcul de similarite contre le VRAI site :
  - reutilise le logo croppe <cap>_crop_logo.png (object_detection)
  - forward DIFFERENTIABLE de RedNet (involution) ; gradient wrt pixels
  - similarite = cosinus contre la meilleure reference de la vraie marque
  - saillance = |d(sim)/d(pixels)| ; grille des cellules a perturber

Sorties dans ../../../benchmark/results/explain/involution/ .
"""
import os
import sys
import argparse
import numpy as np
import cv2
import pandas as pd
import paddle
import paddle.nn as nn
import paddle.nn.functional as F
import paddle.vision.transforms as T
from PIL import Image

from model import RedNet, BottleneckBlock

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "benchmark"))
from confidence import resolve_brand_dir, list_logo_refs
from explain_utils import save_saliency_overlay, grid_top_cells, save_details

TECHNIQUE = "involution"
IMG_SIZE = 224
TRANSFORMS = T.Compose([
    T.Resize((IMG_SIZE, IMG_SIZE)),
    T.Normalize(mean=[123.675, 116.28, 103.53], std=[58.395, 57.12, 57.375],
                to_rgb=True, data_format="HWC"),
    T.ToTensor(),
])


class FeatureExtractor(nn.Layer):
    def __init__(self, m):
        super().__init__()
        self.pretrained_model = m
        self.pretrained_model.fc = nn.Identity()

    def forward(self, x):
        return self.pretrained_model(x)


def embed_nograd(extractor, paths):
    imgs, ok = [], []
    for p in paths:
        img = cv2.imread(p)
        if img is None:
            continue
        imgs.append(TRANSFORMS(img.astype("float32")))
        ok.append(p)
    if not imgs:
        return np.empty((0, 1)), []
    with paddle.no_grad():
        feats = extractor(paddle.stack(imgs)).numpy()
    return feats, ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-out_dir", default="../../../benchmark/results/explain/involution")
    parser.add_argument("-weights", default="finetune277_models/final.pdparams")
    parser.add_argument("-targetlist", default="../../../data/targetlist/expand277")
    args = parser.parse_args()

    model = RedNet(BottleneckBlock, 26)
    model.set_dict(paddle.load(args.weights))
    extractor = FeatureExtractor(model)
    extractor.eval()

    os.makedirs(args.out_dir, exist_ok=True)
    df = pd.read_csv(args.input_csv)

    brand_refs = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(args.targetlist, b)
        if bdir is None:
            continue
        feats, files = embed_nograd(extractor, list_logo_refs(bdir))
        if len(feats):
            brand_refs[b] = (feats, files)
            print(f"[{TECHNIQUE}] {b}: {len(files)} reference logos")

    for idx, row in df.iterrows():
        true_brand = row.get("brand", "")
        tag = row["scr_path"].replace("/", "__").rsplit(".", 1)[0]
        crop_path = os.path.join(args.input_folder,
                                 row["scr_path"].replace(".png", "_crop_logo.png"))
        if true_brand not in brand_refs or not os.path.exists(crop_path):
            print(f"[{TECHNIQUE}] skip {row['scr_path']}")
            continue

        img = cv2.imread(crop_path)
        if img is None:
            print(f"[{TECHNIQUE}] unreadable crop {crop_path}")
            continue
        x = TRANSFORMS(img.astype("float32"))
        x.stop_gradient = False
        feat = extractor(x.unsqueeze(0))
        fake_emb = F.normalize(feat, p=2, axis=1)

        ref_feats, ref_files = brand_refs[true_brand]
        with paddle.no_grad():
            ref_t = paddle.to_tensor(ref_feats, dtype=fake_emb.dtype)
            sims = paddle.matmul(F.normalize(ref_t, p=2, axis=1),
                                 fake_emb.squeeze(0), transpose_y=False).numpy()
        j = int(np.argmax(sims))
        ref_vec = F.normalize(paddle.to_tensor(ref_feats[j:j + 1], dtype=fake_emb.dtype), p=2, axis=1)
        sim = paddle.sum(fake_emb * ref_vec)
        sim.backward()

        grad = x.grad.numpy()  # C x H x W
        saliency = np.abs(grad).sum(axis=0)

        disp = np.asarray(Image.open(crop_path).convert("RGB").resize((IMG_SIZE, IMG_SIZE)), dtype=np.uint8)
        out_base = os.path.join(args.out_dir, tag)
        Image.fromarray(disp).save(out_base + "_input.png")
        save_saliency_overlay(disp, saliency, out_base + "_saliency.png")
        cells = grid_top_cells(saliency, grid=8, top_k=5)
        save_details(out_base + "_details.json", {
            "technique": TECHNIQUE,
            "scr_path": row["scr_path"],
            "true_brand": true_brand,
            "similarity_to_real": float(sims[j]),
            "matched_reference": os.path.relpath(ref_files[j], args.targetlist),
            "input_size": IMG_SIZE,
            "saliency_grid": 8,
            "top_saliency_cells": cells,
            "note": "saliency = |d(cosine_sim_to_real)/d(pixels)| (RedNet/involution) ; "
                    "cellules a fort score = zones a perturber",
        })
        print(f"[{TECHNIQUE}] {row['scr_path']}: sim={sims[j]:.4f} "
              f"top_cell=({cells[0]['row']},{cells[0]['col']})")


if __name__ == "__main__":
    main()

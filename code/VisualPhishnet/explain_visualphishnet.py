"""
Instrumentation - VisualPhishNet (env_visualphishnet). NE MODIFIE PAS le coeur.

Expose les details du calcul de similarite (distance L2) contre le VRAI site,
sur la CAPTURE ENTIERE (pas juste le logo) :
  - encode les captures de reference de la vraie marque (sans grad)
  - forward DIFFERENTIABLE (tf.GradientTape) sur la capture testee
  - distance = ||emb_fake - emb_ref_la_plus_proche||^2
  - saillance = |d(distance)/d(pixels)| : quels pixels augmentent la distance
    (= reduisent la similarite) -> zones a perturber, distribuees sur la page

Sorties dans ../../benchmark/results/explain/visualphishnet/ .
"""
import os
import sys
import argparse
import numpy as np
import pandas as pd
import tensorflow as tf
from PIL import Image

from visualphish_model import *  # noqa: F401,F403 (resize)
from eval_visualphishnet import load_weight_model

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import resolve_brand_dir, list_screenshot_refs
from explain_utils import save_saliency_overlay, grid_top_cells, save_details

TECHNIQUE = "visualphishnet"
RESHAPE = [224, 224, 3]


def load_img_float(path):
    img = Image.open(path)
    if img.mode in ("P", "L"):
        img = img.convert("RGB")
    img = np.array(img)[:, :, 0:3]
    return resize(img, (RESHAPE[0], RESHAPE[1]), anti_aliasing=True)  # float [0,1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-out_dir", default="../../benchmark/results/explain/visualphishnet")
    parser.add_argument("-targetlist", default="merge277")
    parser.add_argument("-model_path", default="models/model277_new_2.h5")
    args = parser.parse_args()

    targetlist_path = os.path.join("../../data/targetlist", args.targetlist)
    _, inside_model = load_weight_model(args.model_path)

    os.makedirs(args.out_dir, exist_ok=True)
    df = pd.read_csv(args.input_csv)

    brand_emb = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(targetlist_path, b)
        if bdir is None:
            continue
        imgs, files = [], []
        for ref in list_screenshot_refs(bdir):
            try:
                imgs.append(load_img_float(ref))
                files.append(ref)
            except Exception:
                continue
        if imgs:
            emb = inside_model.predict(np.asarray(imgs), batch_size=32)
            brand_emb[b] = (emb, files)
            print(f"[{TECHNIQUE}] {b}: {len(files)} reference screenshots")

    for idx, row in df.iterrows():
        img_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        tag = row["scr_path"].replace("/", "__").rsplit(".", 1)[0]
        if true_brand not in brand_emb or not os.path.exists(img_path):
            print(f"[{TECHNIQUE}] skip {row['scr_path']}")
            continue

        img = load_img_float(img_path)
        emb_ref_all, files = brand_emb[true_brand]
        # reference la plus proche (sans grad)
        test_emb = inside_model.predict(np.asarray([img]), batch_size=1)
        d_all = np.sum((test_emb - emb_ref_all) ** 2, axis=1)
        j = int(np.argmin(d_all))
        ref_vec = tf.constant(emb_ref_all[j:j + 1], dtype=tf.float32)

        x = tf.Variable(np.asarray([img], dtype=np.float32))
        with tf.GradientTape() as tape:
            emb = inside_model(x)
            dist = tf.reduce_sum(tf.square(emb - ref_vec))
        grad = tape.gradient(dist, x).numpy()[0]      # HxWx3
        saliency = np.abs(grad).sum(axis=2)           # HxW

        disp = (img * 255).astype(np.uint8)
        out_base = os.path.join(args.out_dir, tag)
        Image.fromarray(disp).save(out_base + "_input.png")
        save_saliency_overlay(disp, saliency, out_base + "_saliency.png")
        cells = grid_top_cells(saliency, grid=8, top_k=5)
        save_details(out_base + "_details.json", {
            "technique": TECHNIQUE,
            "scr_path": row["scr_path"],
            "true_brand": true_brand,
            "distance_to_real": float(d_all[j]),
            "matched_reference": os.path.relpath(files[j], targetlist_path),
            "input_size": RESHAPE[0],
            "saliency_grid": 8,
            "top_saliency_cells": cells,
            "note": "saliency = |d(L2_distance_to_real)/d(pixels)| sur la capture "
                    "entiere ; cellules a fort score = zones a perturber (distribuees)",
        })
        print(f"[{TECHNIQUE}] {row['scr_path']}: dist={d_all[j]:.4f} "
              f"top_cell=({cells[0]['row']},{cells[0]['col']})")


if __name__ == "__main__":
    main()

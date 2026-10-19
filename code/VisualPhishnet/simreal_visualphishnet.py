"""
Similarite ciblee faux <-> vrai - VisualPhishNet (env_visualphishnet).

Distance L2 (embedding de la capture entiere) entre le faux site et les
reference screenshots de SA VRAIE marque (merge277/<marque>/T*), au lieu du
plus proche voisin parmi toutes les marques.
ATTENTION : ici plus PETIT = plus similaire (c'est une distance).

Sortie : ../../benchmark/results/simreal_visualphishnet.csv
"""
import os
import sys
import csv
import time
import argparse
import numpy as np
import pandas as pd
from PIL import Image

from visualphish_model import *  # noqa: F401,F403 (resize, compute_all_distances)
from eval_visualphishnet import load_weight_model

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import (SIMREAL_HEADER, resolve_brand_dir, list_screenshot_refs)

TECHNIQUE = "visualphishnet"
RESHAPE = [224, 224, 3]


def load_img(path):
    img = Image.open(path)
    if img.mode in ("P", "L"):
        img = img.convert("RGB")
    img = np.array(img)[:, :, 0:3]
    return resize(img, (RESHAPE[0], RESHAPE[1]), anti_aliasing=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-targetlist", default="merge277")
    parser.add_argument("-model_path", default="models/model277_new_2.h5")
    args = parser.parse_args()

    targetlist_path = os.path.join("../../data/targetlist", args.targetlist)
    _, inside_model = load_weight_model(args.model_path)
    df = pd.read_csv(args.input_csv)

    # embeddings des references des vraies marques presentes
    brand_emb = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(targetlist_path, b)
        if bdir is None:
            print(f"[{TECHNIQUE}] brand '{b}' not in targetlist")
            continue
        imgs, files = [], []
        for ref in list_screenshot_refs(bdir):
            try:
                imgs.append(load_img(ref))
                files.append(ref)
            except Exception:
                continue
        if imgs:
            emb = inside_model.predict(np.asarray(imgs), batch_size=32)
            brand_emb[b] = (emb, files)
            print(f"[{TECHNIQUE}] {b}: {len(files)} reference screenshots")

    out = open(args.output_csv, "w", newline="")
    w = csv.writer(out)
    w.writerow(SIMREAL_HEADER)

    for idx, row in df.iterrows():
        _t0 = time.time()
        img_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        sim, best_ref, note = "", "", ""

        if true_brand not in brand_emb:
            note = "true_brand_not_in_targetlist"
        elif not os.path.exists(img_path):
            note = "screenshot_missing"
        else:
            try:
                emb, files = brand_emb[true_brand]
                test_emb = inside_model.predict(np.asarray([load_img(img_path)]),
                                                batch_size=1)
                dists = np.ravel(compute_all_distances(test_emb, emb))
                j = int(np.argmin(dists))
                sim = round(float(dists[j]), 4)
                best_ref = os.path.relpath(files[j], targetlist_path)
            except Exception as e:
                note = f"error:{e}"

        w.writerow([row["scr_path"], true_brand, TECHNIQUE,
                    "L2_distance(screenshot)", "lower=more_similar",
                    sim, len(brand_emb.get(true_brand, ([],))[0]),
                    best_ref, note, round(time.time() - _t0, 4)])
        print(f"[{TECHNIQUE}] {row['scr_path']} vs real {true_brand}: dist={sim}")
    out.close()


if __name__ == "__main__":
    main()

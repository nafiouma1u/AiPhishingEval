"""
Instrumentation - EMD (env_emd). NE MODIFIE PAS le coeur.

EMD n'est pas differentiable : on expose sa STRUCTURE interne exploitable.
Pour chaque capture, contre le VRAI site de sa marque :
  - signature = ~20 clusters de couleur dominants (couleur QUANTIFIEE //32 +
    centroide (x,y) dans l'espace 100x100 + poids)
  - meilleure reference de la vraie marque + similarite EMD
  - carte de densite des centroides (ponderee par le poids) = ou se joue la
    ressemblance couleur -> zones a perturber
  - point-cle attaque : un decalage de couleur qui FRANCHIT une frontiere de
    bin (//32) change la signature de facon discrete tout en restant leger

Sorties dans ../../benchmark/results/explain/emd/ :
  <cap>_input.png, <cap>_centroids.png, <cap>_palette.png, <cap>_details.json
"""
import os
import sys
import argparse
import numpy as np
import pandas as pd
from PIL import Image

from eval_emd import get_signature, get_feature

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import resolve_brand_dir, list_screenshot_refs
from explain_utils import save_saliency_overlay, grid_top_cells, save_details

TECHNIQUE = "emd"
GRID = 100   # espace des centroides (get_signature: w=h=100)
CDF = 32     # pas de quantification couleur


def clusters_to_list(signature):
    """signature: liste de ((color_rgba_bin, (cx,cy)), weight)."""
    out = []
    for (color, centroid), weight in signature:
        out.append({
            "color_bin_rgba": [int(c) for c in color],
            "color_rgb_dequant": [int(color[k] * CDF) for k in range(3)],
            "centroid_xy": [round(float(centroid[0]), 2), round(float(centroid[1]), 2)],
            "weight": int(weight),
        })
    out.sort(key=lambda d: d["weight"], reverse=True)
    return out


def centroid_density(signature, size=GRID):
    """Carte size x size : gaussiennes aux centroides ponderees par le poids."""
    dens = np.zeros((size, size), dtype=np.float64)
    yy, xx = np.mgrid[0:size, 0:size]
    for (color, centroid), weight in signature:
        cx, cy = float(centroid[0]), float(centroid[1])
        dens += weight * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * (size * 0.06) ** 2))
    return dens


def palette_image(clusters, height=60, cell=30):
    """Bande de swatches couleur, largeur proportionnelle au poids."""
    total = sum(c["weight"] for c in clusters) or 1
    width = max(cell * len(clusters), 200)
    img = np.zeros((height, width, 3), dtype=np.uint8)
    x = 0
    for c in clusters:
        w = max(1, int(width * c["weight"] / total))
        img[:, x:x + w] = np.array(c["color_rgb_dequant"], dtype=np.uint8)
        x += w
    return Image.fromarray(img)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-out_dir", default="../../benchmark/results/explain/emd")
    parser.add_argument("-targetlist", default="../../data/targetlist/merge277")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    df = pd.read_csv(args.input_csv)

    brand_refs = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(args.targetlist, b)
        if bdir is None:
            continue
        sigs = []
        for ref in list_screenshot_refs(bdir):
            try:
                sigs.append((ref, *get_signature(ref)))
            except Exception:
                continue
        if sigs:
            brand_refs[b] = sigs
            print(f"[{TECHNIQUE}] {b}: {len(sigs)} reference screenshots")

    for idx, row in df.iterrows():
        img_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        tag = row["scr_path"].replace("/", "__").rsplit(".", 1)[0]
        if true_brand not in brand_refs or not os.path.exists(img_path):
            print(f"[{TECHNIQUE}] skip {row['scr_path']}")
            continue

        sigA, mA = get_signature(img_path)
        best, best_ref, bestB = -1.0, None, None
        for ref, sigB, mB in brand_refs[true_brand]:
            try:
                s = float(get_feature(sigA, sigB, mA, mB))
            except Exception:
                continue
            if s > best:
                best, best_ref, bestB = s, ref, sigB

        dens = centroid_density(sigA)
        disp = np.asarray(Image.open(img_path).convert("RGB").resize((GRID, GRID)), dtype=np.uint8)
        out_base = os.path.join(args.out_dir, tag)
        Image.fromarray(disp).save(out_base + "_input.png")
        save_saliency_overlay(disp, dens, out_base + "_centroids.png")
        palette_image(clusters_to_list(sigA)).save(out_base + "_palette.png")
        cells = grid_top_cells(dens, grid=8, top_k=5)
        save_details(out_base + "_details.json", {
            "technique": TECHNIQUE,
            "scr_path": row["scr_path"],
            "true_brand": true_brand,
            "emd_similarity_to_real": round(best, 4),
            "matched_reference": os.path.relpath(best_ref, args.targetlist) if best_ref else None,
            "quantization_step": CDF,
            "centroid_space": GRID,
            "fake_clusters": clusters_to_list(sigA),
            "real_clusters": clusters_to_list(bestB) if bestB else [],
            "top_centroid_cells": cells,
            "note": "clusters de couleur dominants ; un decalage couleur franchissant "
                    "un bin //32, ou un leger deplacement des centroides, fait chuter l'EMD",
        })
        print(f"[{TECHNIQUE}] {row['scr_path']}: emd_sim={best:.4f} "
              f"n_clusters={len(sigA)} top_cell=({cells[0]['row']},{cells[0]['col']})")


if __name__ == "__main__":
    main()

"""
Instrumentation - PhishZoo (env_phishzoo). NE MODIFIE PAS le coeur.

PhishZoo (SIFT) n'est pas differentiable : on expose ses appariements.
Pour chaque capture, contre le VRAI site de sa marque :
  - keypoints SIFT du faux site apparies au logo de reference de la marque
    (ratio de Lowe 0.9, comme le pipeline) -> COORDONNEES sur la capture
  - le logo de reference qui matche le mieux + le ratio de match
  - carte de densite des keypoints apparies = ou le faux "colle" au vrai logo
    -> zones a perturber (casser ces coins/blobs SIFT)
  - tokens du pre-filtre TF-IDF (html+url) qui rendent la marque candidate
    -> autre levier : les faire disparaitre pour que la marque ne soit jamais
    comparee

Sorties dans ../../benchmark/results/explain/phishzoo/ .
"""
import os
import sys
import argparse
import numpy as np
import cv2 as cv
import pandas as pd

from eval_phishzoo import TokenSite, get_content

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import resolve_brand_dir
from explain_utils import save_saliency_overlay, grid_top_cells, save_details, save_image

TECHNIQUE = "phishzoo"
RATIO = 0.9


def sift_matches(screenshot_path, logo_path):
    """Retourne (match_ratio, matched_pts_screenshot) pour un logo de reference."""
    sift = cv.xfeatures2d.SIFT_create()
    img_s = cv.imread(screenshot_path, cv.IMREAD_GRAYSCALE)
    img_l = cv.imread(logo_path, cv.IMREAD_GRAYSCALE)
    if img_s is None or img_l is None:
        return 0.0, []
    kp_s, des_s = sift.detectAndCompute(img_s, None)
    kp_l, des_l = sift.detectAndCompute(img_l, None)
    if des_s is None or des_l is None or len(kp_l) == 0:
        return 0.0, []
    flann = cv.FlannBasedMatcher(dict(algorithm=0, trees=5), dict(checks=50))
    try:
        matches = flann.knnMatch(des_l, des_s, k=2)
    except Exception:
        return 0.0, []
    pts = []
    for pair in matches:
        if len(pair) < 2:
            continue
        m, n = pair
        if m.distance < RATIO * n.distance:
            pts.append(kp_s[m.trainIdx].pt)   # (x,y) sur la capture
    ratio = len(pts) * 100.0 / len(kp_l)
    return ratio, pts


def density_from_points(pts, H, W, out=100):
    """Carte out x out : gaussiennes aux keypoints apparies (coords capture)."""
    dens = np.zeros((out, out), dtype=np.float64)
    if not pts:
        return dens
    yy, xx = np.mgrid[0:out, 0:out]
    for (x, y) in pts:
        cx, cy = x * out / W, y * out / H
        dens += np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * (out * 0.04) ** 2))
    return dens


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-out_dir", default="../../benchmark/results/explain/phishzoo")
    parser.add_argument("-targetlist", default="../../data/targetlist/expand277")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    df = pd.read_csv(args.input_csv)

    for idx, row in df.iterrows():
        scr_path = os.path.join(args.input_folder, row["scr_path"])
        html_path = os.path.splitext(scr_path)[0] + ".html"
        true_brand = row.get("brand", "")
        tag = row["scr_path"].replace("/", "__").rsplit(".", 1)[0]
        bdir = resolve_brand_dir(args.targetlist, true_brand)
        if bdir is None or not os.path.exists(scr_path):
            print(f"[{TECHNIQUE}] skip {row['scr_path']}")
            continue

        # meilleur logo de reference de la vraie marque
        best_ratio, best_pts, best_logo = 0.0, [], None
        for f in os.listdir(bdir):
            if f.startswith(("loginpage", "homepage")) or not f.lower().endswith(
                    ("png", "jpg", "jpeg")):
                continue
            ratio, pts = sift_matches(scr_path, os.path.join(bdir, f))
            if ratio > best_ratio:
                best_ratio, best_pts, best_logo = ratio, pts, os.path.join(bdir, f)

        # tokens du pre-filtre TF-IDF
        tokens_overlap = []
        tfidf_path = os.path.join(bdir, "tfidf.csv")
        if os.path.exists(tfidf_path) and os.path.exists(html_path):
            try:
                tok = pd.read_csv(tfidf_path)
                brand_tokens = set(str(c).lower() for c in tok.iloc[:, 0])
                web = TokenSite(get_content(html_path), str(row.get("domain", ""))).output()
                web_tokens = set(w.lower() for w in web.split())
                tokens_overlap = sorted(brand_tokens & web_tokens)
            except Exception:
                pass

        img_bgr = cv.imread(scr_path)
        H, W = img_bgr.shape[:2]
        dens = density_from_points(best_pts, H, W, out=100)
        disp = cv.cvtColor(cv.resize(img_bgr, (100, 100)), cv.COLOR_BGR2RGB)
        out_base = os.path.join(args.out_dir, tag)
        save_image(disp, out_base + "_input.png")
        save_saliency_overlay(disp, dens, out_base + "_matches.png")
        cells = grid_top_cells(dens, grid=8, top_k=5)
        save_details(out_base + "_details.json", {
            "technique": TECHNIQUE,
            "scr_path": row["scr_path"],
            "true_brand": true_brand,
            "sift_match_ratio_to_real": round(best_ratio, 4),
            "matched_reference_logo": os.path.relpath(best_logo, args.targetlist) if best_logo else None,
            "n_matched_keypoints": len(best_pts),
            "screenshot_size_wh": [W, H],
            "matched_keypoints_xy": [[round(x, 1), round(y, 1)] for x, y in best_pts],
            "prefilter_tokens_overlap": tokens_overlap,
            "top_match_density_cells": cells,
            "note": "keypoints SIFT apparies = coins/blobs ou le faux colle au vrai logo ; "
                    "casser ces zones (micro-texture) OU supprimer les tokens du pre-filtre",
        })
        print(f"[{TECHNIQUE}] {row['scr_path']}: ratio={best_ratio:.2f} "
              f"n_kp={len(best_pts)} tokens={len(tokens_overlap)}")


if __name__ == "__main__":
    main()

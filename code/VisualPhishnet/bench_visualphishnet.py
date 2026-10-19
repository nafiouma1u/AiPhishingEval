"""
Benchmark standardise - VisualPhishNet (env conda: env_visualphishnet).

Approche : similarite globale de la capture d'ecran (reseau triplet).
Distance L2 entre l'embedding de la capture et ceux de la targetlist
(captures des marques protegees). Distance faible => site imitant la marque.

Scores :
  raw_score           = distance min vers la targetlist (plus petit = phishing)
  verdict phishing    si distance <= seuil (1.0 par defaut)
  phishing_confidence = sigmoide centree sur le seuil (inversee: distance)
  brand_confidence    = 1 - d / (2*seuil), bornee [0..1]

Usage :
  conda run -n env_visualphishnet python bench_visualphishnet.py \
      -input_csv=... -input_folder=... -output_csv=...
"""
import os
import sys
import time
import argparse
import numpy as np
import pandas as pd
from PIL import Image

from visualphish_model import *  # noqa: F401,F403 (resize, compute_all_distances)
from eval_visualphishnet import load_weight_model, load_targetemb, read_targetlist_screenshot

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import StdWriter, write_meta, phishing_conf, clip01

TECHNIQUE = "visualphishnet"
RESHAPE = [224, 224, 3]


def load_image(path):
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
    parser.add_argument("-threshold", type=float, default=1.0,
                        help="Seuil de distance (phishing si distance <= seuil)")
    parser.add_argument("-conf_scale", type=float, default=0.25)
    parser.add_argument("-recompute_targetlist", action="store_true")
    args = parser.parse_args()

    result_folder = "results"
    os.makedirs(result_folder, exist_ok=True)
    emb_path = os.path.join(result_folder, "targetlist_emb_model.npy")
    label_path = os.path.join(result_folder, "targetlist_label.npy")
    fname_path = os.path.join(result_folder, "targetlist_filename.npy")

    setup_start = time.time()
    cache_ready = all(os.path.exists(p) for p in [emb_path, label_path, fname_path])
    if cache_ready and not args.recompute_targetlist:
        print(f"[{TECHNIQUE}] targetlist en cache")
        _, inside_model = load_weight_model(args.model_path)
    else:
        read_targetlist_screenshot(args.targetlist, result_folder, RESHAPE)
        init = np.load(os.path.join(result_folder, "targetlist_emb_initial.npy"))
        _, inside_model = load_weight_model(args.model_path)
        np.save(emb_path, inside_model.predict(init, batch_size=32))
    targetlist_emb, all_labels, _ = load_targetemb(emb_path, label_path, fname_path)
    setup_time = time.time() - setup_start
    print(f"[{TECHNIQUE}] setup: {setup_time:.1f}s "
          f"({targetlist_emb.shape[0]} captures protegees)")

    writer = StdWriter(args.output_csv)
    df = pd.read_csv(args.input_csv)
    inference_start = time.time()

    # lecture + embedding en batch (en gardant l'alignement des lignes)
    imgs, ok_idx, errors = [], [], {}
    for i, row in df.iterrows():
        path = os.path.join(args.input_folder, row["scr_path"])
        try:
            imgs.append(load_image(path))
            ok_idx.append(i)
        except Exception as e:
            errors[i] = f"image_error:{e}"
    embed_time = 0.0
    if imgs:
        t0 = time.time()
        test_emb = inside_model.predict(np.asarray(imgs), batch_size=32)
        pairwise = compute_all_distances(test_emb, targetlist_emb)
        embed_time = time.time() - t0
    per_sample_embed = embed_time / max(len(imgs), 1)

    pos = {orig: k for k, orig in enumerate(ok_idx)}
    for i, row in df.iterrows():
        true_brand = row.get("brand", "")
        if i in errors:
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, 0.0, errors[i])
            continue
        t0 = time.time()
        dists = np.ravel(pairwise[pos[i], :])
        j = int(np.argmin(dists))
        d = float(dists[j])
        match_brand = str(all_labels[j])
        is_phish = 1 if d <= args.threshold else 0
        p_conf = phishing_conf(d, args.threshold, args.conf_scale,
                               higher_is_phishy=False)
        brand_conf = clip01(1.0 - d / (2.0 * args.threshold)) if is_phish else 0.0
        pred_brand = match_brand if is_phish else None
        note = "" if is_phish else f"top_match={match_brand}"
        elapsed = per_sample_embed + (time.time() - t0)
        writer.write_row(row["scr_path"], true_brand, is_phish, p_conf,
                         d, pred_brand, brand_conf, elapsed, note)
        print(f"[{TECHNIQUE}] {i + 1}/{len(df)} {row['scr_path']} "
              f"phish={is_phish} conf={p_conf:.2f} brand={pred_brand}")

    inference_time = time.time() - inference_start
    writer.close()
    write_meta(args.output_csv.replace(".csv", "_meta.json"), TECHNIQUE,
               len(df), setup_time, inference_time, args.threshold,
               "L2_distance(screenshot embedding, plus petit = phishing)",
               "verdict: distance min vers la targetlist <= seuil")
    print(f"[{TECHNIQUE}] termine: {inference_time:.1f}s inference")


if __name__ == "__main__":
    main()

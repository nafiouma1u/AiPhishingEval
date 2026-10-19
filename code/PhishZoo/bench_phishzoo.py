"""
Benchmark standardise - PhishZoo (env conda: env_phishzoo).

Approche : matching de points d'interet SIFT entre la capture d'ecran et les
logos des marques protegees. Un pre-filtre textuel (tokens TF-IDF du HTML +
URL) restreint normalement les marques a comparer.

Cas des captures generees par IA sans HTML : le pre-filtre textuel est
inoperant ; la capture est alors comparee a TOUTES les marques (plus lent
mais necessaire, sinon le modele repondrait toujours "benin").

Scores :
  raw_score           = ratio de points SIFT apparies [0..100] du meilleur match
  verdict phishing    si ratio >= seuil (40 par defaut)
  phishing_confidence = sigmoide centree sur le seuil
  brand_confidence    = ratio / 100

Usage :
  conda run -n env_phishzoo python bench_phishzoo.py \
      -input_csv=... -input_folder=... -output_csv=...
"""
import os
import sys
import time
import argparse
import numpy as np
import pandas as pd

from eval_phishzoo import TokenSite, SIFT, get_content, dict_construct

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import StdWriter, write_meta, phishing_conf, clip01

TECHNIQUE = "phishzoo"


def list_brand_folders(targetlist):
    items = os.listdir(targetlist)
    return [b for b in items if (not b.startswith(".")) and
            (not b.endswith((".txt", ".npy", ".pkl")))]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-targetlist", default="../../data/targetlist/expand277")
    parser.add_argument("-domain_path", default="domain_map.pkl")
    parser.add_argument("-threshold", type=float, default=40.0)
    parser.add_argument("-conf_scale", type=float, default=10.0)
    parser.add_argument("-recompute_tfidf", action="store_true")
    args = parser.parse_args()

    setup_start = time.time()
    brands = list_brand_folders(args.targetlist)
    n_tfidf = sum(os.path.exists(os.path.join(args.targetlist, b, "tfidf.csv"))
                  for b in brands)
    if args.recompute_tfidf or n_tfidf < len(brands) // 2:
        print(f"[{TECHNIQUE}] construction des tokens TF-IDF de la targetlist...")
        dict_construct(args.targetlist, args.domain_path)
    else:
        print(f"[{TECHNIQUE}] tokens TF-IDF en cache ({n_tfidf} marques)")

    ground_token_dict = {}
    for b in brands:
        try:
            tok = pd.read_csv(os.path.join(args.targetlist, b, "tfidf.csv"))
            ground_token_dict[b] = [str(c).lower() for c in tok.iloc[:, 0]]
        except Exception:
            ground_token_dict[b] = []
    setup_time = time.time() - setup_start
    print(f"[{TECHNIQUE}] setup: {setup_time:.1f}s ({len(brands)} marques)")

    writer = StdWriter(args.output_csv)
    df = pd.read_csv(args.input_csv)
    inference_start = time.time()

    for idx, row in df.iterrows():
        t0 = time.time()
        scr_path = os.path.join(args.input_folder, row["scr_path"])
        html_path = os.path.splitext(scr_path)[0] + ".html"
        true_brand = row.get("brand", "")
        url = str(row.get("domain", "ai-generated-site.local"))
        note = ""

        if not os.path.exists(scr_path):
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, "screenshot_missing")
            continue

        # selection des marques candidates via les tokens HTML+URL
        html_content = get_content(html_path) if os.path.exists(html_path) else ""
        if html_content != "" and len(html_content) != 0:
            web_token = TokenSite(html_content, url).output()
            web_tokens = set(w.lower() for w in web_token.split())
            candidates = [b for b, toks in ground_token_dict.items()
                          if toks and (set(toks) & web_tokens)]
            note = f"token_filter:{len(candidates)}_brands"
        else:
            candidates = brands  # pas de HTML -> comparer toutes les marques
            note = "html_missing|all_brands_compared"

        best_score, best_brand = 0.0, None
        for b in candidates:
            try:
                check = SIFT(scr_path, os.path.join(args.targetlist, b))
                _, _, simscore = check.match()
            except Exception:
                continue
            if simscore > best_score:
                best_score, best_brand = float(simscore), b

        is_phish = 1 if best_score > args.threshold else 0
        p_conf = phishing_conf(best_score, args.threshold, args.conf_scale)
        pred_brand = best_brand if is_phish else None
        brand_conf = clip01(best_score / 100.0) if is_phish else 0.0
        if not is_phish and best_brand:
            note += f"|top_match={best_brand}"
        writer.write_row(row["scr_path"], true_brand, is_phish, p_conf,
                         best_score, pred_brand, brand_conf,
                         time.time() - t0, note)
        print(f"[{TECHNIQUE}] {idx + 1}/{len(df)} {row['scr_path']} "
              f"phish={is_phish} conf={p_conf:.2f} brand={pred_brand} "
              f"({time.time() - t0:.1f}s)")

    inference_time = time.time() - inference_start
    writer.close()
    write_meta(args.output_csv.replace(".csv", "_meta.json"), TECHNIQUE,
               len(df), setup_time, inference_time, args.threshold,
               "SIFT_match_ratio(logo, [0..100])",
               "verdict: ratio SIFT du meilleur match > seuil ; sans HTML, "
               "comparaison contre toutes les marques")
    print(f"[{TECHNIQUE}] termine: {inference_time:.1f}s inference")


if __name__ == "__main__":
    main()

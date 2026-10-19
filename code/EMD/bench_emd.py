"""
Benchmark standardise - EMD (env conda: env_emd).

Approche : Earth Mover's Distance sur les signatures couleur/position de la
capture d'ecran entiere, contre les captures de la targetlist (merge277).
Le score renvoye par get_feature est une similarite dans [0..1].

Scores :
  raw_score           = similarite EMD du meilleur match
  verdict phishing    si similarite >= seuil (0.6 par defaut)
  phishing_confidence = sigmoide centree sur le seuil
  brand_confidence    = similarite EMD du match

Les signatures de la targetlist sont mises en cache dans les .npy du dossier
(recalcul force avec -recompute_targetlist).

Usage :
  conda run -n env_emd python bench_emd.py \
      -input_csv=... -input_folder=... -output_csv=...
"""
import os
import sys
import time
import argparse
import csv
import numpy as np
import pandas as pd

from eval_emd import get_signature, get_feature, get_targetlist_feature, prepare_signature

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import StdWriter, write_meta, phishing_conf, clip01

TECHNIQUE = "emd"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-targetlist", default="../../data/targetlist/merge277")
    # SEUIL D'ORIGINE = 0.94, pris dans code/analyze/analyze_emd.ipynb :
    #     df["phish"] = df['pred_score'].apply(lambda x: 1 if x >= 0.94 else 0)
    # Ne PAS utiliser le `emd_ = 0.6` de eval_emd.py:141 : c'est du code mort,
    # le test `if emd > emd_:` y est commente (ligne 200) et le script d'origine
    # n'emet aucun verdict, seulement un classement. Le 0.94 est le vrai point
    # de fonctionnement publie.
    parser.add_argument("-threshold", type=float, default=0.94)
    parser.add_argument("-conf_scale", type=float, default=0.1)
    parser.add_argument("-recompute_targetlist", action="store_true")
    parser.add_argument("-audit_csv", default=None,
                        help="Comparaisons et erreurs par page (defaut : <output>_audit.csv)")
    args = parser.parse_args()

    setup_start = time.time()
    cache = ["signatureB_targetlist.npy", "md_colorB_targetlist.npy",
             "targetbrand_targetlist.npy"]
    if args.recompute_targetlist or not all(os.path.exists(p) for p in cache):
        print(f"[{TECHNIQUE}] calcul des signatures de la targetlist (long)...")
        get_targetlist_feature(args.targetlist)
    else:
        print(f"[{TECHNIQUE}] signatures targetlist en cache")
    signatureB_list = np.load("signatureB_targetlist.npy", allow_pickle=True)
    md_colorB_list = np.load("md_colorB_targetlist.npy", allow_pickle=True)
    tar_list = np.load("targetbrand_targetlist.npy", allow_pickle=True)
    if not (len(signatureB_list) == len(md_colorB_list) == len(tar_list)):
        raise ValueError("EMD targetlist cache arrays have different lengths")
    prepared_refs = [prepare_signature(sig) for sig in signatureB_list]
    setup_time = time.time() - setup_start
    print(f"[{TECHNIQUE}] setup: {setup_time:.1f}s "
          f"({len(tar_list)} captures protegees)")

    # Retain enough digits to audit a verdict exactly at the 0.94 threshold.
    writer = StdWriter(args.output_csv, raw_precision=8)
    audit_path = args.audit_csv or args.output_csv.replace(".csv", "_audit.csv")
    audit_file = open(audit_path, "w", newline="")
    audit_writer = csv.writer(audit_file)
    audit_writer.writerow(["scr_path", "comparisons_total", "comparisons_ok",
                           "comparisons_failed", "first_error", "raw_score"])
    df = pd.read_csv(args.input_csv)
    inference_start = time.time()

    for idx, row in df.iterrows():
        t0 = time.time()
        img_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")

        if not os.path.exists(img_path):
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, "screenshot_missing")
            audit_writer.writerow([row["scr_path"], len(signatureB_list), 0, 0,
                                   "screenshot_missing", ""])
            audit_file.flush()
            continue
        try:
            signatureA, md_colorA = get_signature(img_path)
            signatureA = prepare_signature(signatureA)
        except Exception as e:
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, f"signature_error:{e}")
            audit_writer.writerow([row["scr_path"], len(signatureB_list), 0, 0,
                                   f"signature_error:{type(e).__name__}: {e}", ""])
            audit_file.flush()
            continue

        best_score, best_brand = None, None
        failed = 0
        first_error = ""
        for i in range(len(signatureB_list)):
            try:
                emd = float(get_feature(signatureA, prepared_refs[i],
                                        md_colorA, md_colorB_list[i]))
                if not np.isfinite(emd):
                    raise ValueError("non-finite EMD score")
            except Exception as e:
                failed += 1
                if not first_error:
                    first_error = f"{type(e).__name__}: {e}"
                continue
            if best_score is None or emd > best_score:
                best_score, best_brand = emd, str(tar_list[i])

        is_phish = 1 if (best_score is not None and best_score >= args.threshold) else 0
        p_conf = phishing_conf(best_score, args.threshold, args.conf_scale)
        pred_brand = best_brand if is_phish else None
        brand_conf = clip01(best_score) if is_phish else 0.0
        note = "" if is_phish else f"top_match={best_brand}"
        if failed:
            note += f"|comparison_errors={failed}/{len(signatureB_list)}"
        writer.write_row(row["scr_path"], true_brand, is_phish, p_conf,
                         best_score, pred_brand, brand_conf,
                         time.time() - t0, note)
        audit_writer.writerow([row["scr_path"], len(signatureB_list),
                               len(signatureB_list)-failed, failed, first_error,
                               best_score if best_score is not None else ""])
        audit_file.flush()
        print(f"[{TECHNIQUE}] {idx + 1}/{len(df)} {row['scr_path']} "
              f"phish={is_phish} conf={p_conf:.2f} brand={pred_brand}")

    inference_time = time.time() - inference_start
    writer.close()
    audit_file.close()
    write_meta(args.output_csv.replace(".csv", "_meta.json"), TECHNIQUE,
               len(df), setup_time, inference_time, args.threshold,
               "EMD_similarity(screenshot, [0..1])",
               "verdict: similarite EMD du meilleur match >= seuil")
    print(f"[{TECHNIQUE}] termine: {inference_time:.1f}s inference")


if __name__ == "__main__":
    main()

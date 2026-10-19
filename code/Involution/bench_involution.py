"""
Benchmark standardise - Involution (env conda: env_involution).

Pipeline en 3 etapes (fidele au depot original) :
  1. object_detection/crop_logo.py : detection + crop du logo (Faster-RCNN)
  2. construction du CSV des logos croppes
  3. involution_paddlepaddle/eval_involution.py : embedding RedNet du logo,
     similarite cosinus contre la targetlist

Scores :
  raw_score           = similarite cosinus du meilleur match
  verdict phishing    si similarite >= seuil (0.83 par defaut)
  phishing_confidence = sigmoide centree sur le seuil
  brand_confidence    = similarite cosinus (bornee [0..1])
  Une capture sans logo detecte est classee benigne (confiance 0).

NB : les temps par echantillon des etapes 1 et 3 sont des moyennes
(traitement par lots), le temps total est exact.

Usage :
  conda run -n env_involution python bench_involution.py \
      -input_csv=... -input_folder=... -output_csv=...
"""
import os
import sys
import time
import argparse
import subprocess
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "..", "benchmark"))
from confidence import StdWriter, write_meta, phishing_conf, clip01

TECHNIQUE = "involution"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-output_csv", required=True)
    parser.add_argument("-weights", default="finetune277_models/final.pdparams")
    parser.add_argument("-targetlist", default="../../../data/targetlist/expand277")
    # SEUIL D'ORIGINE = 0.7, pris dans code/analyze/analyze_involution.ipynb :
    #     df_phish = df[df["pred_value"] >= 0.7]
    # eval_involution.py n'emet aucun verdict (il ecrit seulement pred_value),
    # le seuil est donc entierement defini par le notebook d'analyse. Le 0.83
    # utilise auparavant etait celui de Phishpedia, pas celui d'Involution.
    parser.add_argument("-threshold", type=float, default=0.7)
    parser.add_argument("-conf_scale", type=float, default=0.05)
    args = parser.parse_args()

    input_csv = os.path.abspath(args.input_csv)
    input_folder = os.path.abspath(args.input_folder)
    output_csv = os.path.abspath(args.output_csv)
    df = pd.read_csv(input_csv)

    # ---- etape 1 : crop des logos ----
    t0 = time.time()
    ret = subprocess.run(
        [sys.executable, "crop_logo.py",
         f"-input_csv={input_csv}", f"-input_folder={input_folder}"],
        cwd=os.path.join(HERE, "object_detection"))
    crop_time = time.time() - t0
    if ret.returncode != 0:
        raise RuntimeError("crop_logo.py a echoue")
    print(f"[{TECHNIQUE}] crop des logos: {crop_time:.1f}s")

    # ---- etape 2 : CSV des logos croppes (base sur le filesystem) ----
    has_logo = {}
    for _, row in df.iterrows():
        crop_rel = row["scr_path"].replace(".png", "_crop_logo.png")
        has_logo[row["scr_path"]] = os.path.exists(
            os.path.join(input_folder, crop_rel))
    df_logo = df[df["scr_path"].map(has_logo)].copy()
    df_logo["logo_path"] = df_logo["scr_path"].str.replace(
        ".png", "_crop_logo.png", regex=False)
    logo_csv = input_csv.replace(".csv", "_logo.csv")
    df_logo.to_csv(logo_csv, index=False)
    print(f"[{TECHNIQUE}] {len(df_logo)}/{len(df)} captures avec logo detecte")

    # ---- etape 3 : embedding + similarite cosinus ----
    eval_dir = os.path.join(HERE, "involution_paddlepaddle")
    tag277 = args.targetlist.split("/")[-1]
    sim_csv = os.path.join(eval_dir, f"eval_{tag277}_box_logo_similarity.csv")
    if os.path.exists(sim_csv):
        os.remove(sim_csv)
    t0 = time.time()
    eval_time = 0.0
    if len(df_logo) > 0:
        ret = subprocess.run(
            [sys.executable, "eval_involution.py",
             f"-input_csv={logo_csv}", f"-input_folder={input_folder}",
             f"-weights={args.weights}", f"-targetlist={args.targetlist}"],
            cwd=eval_dir)
        eval_time = time.time() - t0
        if ret.returncode != 0:
            raise RuntimeError("eval_involution.py a echoue")
    print(f"[{TECHNIQUE}] eval similarite: {eval_time:.1f}s")

    # ---- fusion vers le schema standardise ----
    sim_by_scr = {}
    if os.path.exists(sim_csv):
        df_sim = pd.read_csv(sim_csv)
        for _, r in df_sim.iterrows():
            scr = os.path.relpath(str(r["logo_path"]), input_folder).replace(
                "_crop_logo.png", ".png")
            sim_by_scr[scr] = (float(r["pred_value"]), str(r["pred_brand"]))

    per_sample = (crop_time + eval_time) / max(len(df), 1)
    writer = StdWriter(output_csv)
    for _, row in df.iterrows():
        true_brand = row.get("brand", "")
        scr = row["scr_path"]
        if scr in sim_by_scr:
            score, match_brand = sim_by_scr[scr]
            is_phish = 1 if score >= args.threshold else 0
            p_conf = phishing_conf(score, args.threshold, args.conf_scale)
            pred_brand = match_brand if is_phish else None
            brand_conf = clip01(score) if is_phish else 0.0
            note = "" if is_phish else f"top_match={match_brand}"
        elif not has_logo.get(scr, False):
            score, is_phish, p_conf, pred_brand, brand_conf = None, 0, 0.0, None, 0.0
            note = "no_logo_detected"
        else:
            score, is_phish, p_conf, pred_brand, brand_conf = None, 0, 0.0, None, 0.0
            note = "eval_row_missing"
        writer.write_row(scr, true_brand, is_phish, p_conf, score,
                         pred_brand, brand_conf, per_sample, note)
    writer.close()
    write_meta(output_csv.replace(".csv", "_meta.json"), TECHNIQUE,
               len(df), 0.0, crop_time + eval_time, args.threshold,
               "cosine_similarity(logo croppe, RedNet/involution)",
               "verdict: similarite cosinus du meilleur match >= seuil ; "
               "temps par echantillon = moyenne (traitement par lots)")
    print(f"[{TECHNIQUE}] termine: {crop_time + eval_time:.1f}s au total")


if __name__ == "__main__":
    main()

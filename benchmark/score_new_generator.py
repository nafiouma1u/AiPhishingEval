"""
Score un jeu de clones fraichement genere (data/multigen/<gen>) avec les 10
detecteurs, puis l'integre a bench_full et regenere toutes les sorties.

Enchaine, dans l'ordre :
  1. input_ai.csv            les lignes kind=ai du labels.csv du generateur
  2. run_all.py              les 6 detecteurs de reference, dans leurs env conda
  3. bench_vlm.py x4         Claude / GPT / Gemini / Grok (facture a l'appel)
  4. build_bench_full.py     fusionne le nouveau groupe dans bench_full
  5. PhishZoo corrige        UNIQUEMENT sur les nouvelles lignes, puis append :
     phishzoo est en DIRECT_RUN (non fusionne), son CSV de bench_full ne serait
     sinon pas a jour. Relancer les 746 couterait 2h30 pour rien.
  6. eval_matrix / fpr_eval / final_summary / cost_eval

Usage :
  python score_new_generator.py -gen=qwen
  python score_new_generator.py -gen=qwen -skip_vlm     # sans appels API
"""
import os
import csv
import sys
import time
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PY = sys.executable

VLMS = [("vlm_claude", "anthropic/claude-sonnet-4.5"),
        ("vlm_gpt", "openai/gpt-4o"),
        ("vlm_gemini", "google/gemini-2.5-pro"),
        ("vlm_grok", "x-ai/grok-4.5")]


def run(cmd, cwd=None, label=""):
    t0 = time.time()
    print(f"\n=== {label or ' '.join(cmd[:3])}")
    r = subprocess.run(cmd, cwd=cwd)
    print(f"    -> code {r.returncode} en {time.time()-t0:.0f}s")
    if r.returncode != 0:
        raise SystemExit(f"echec: {label}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-gen", required=True, help="nom du dossier dans data/multigen")
    p.add_argument("-skip_vlm", action="store_true")
    p.add_argument("-skip_scoring", action="store_true",
                   help="repartir de resultats deja calcules")
    args = p.parse_args()

    gdir = os.path.join(REPO, "data", "multigen", args.gen)
    if not os.path.isdir(gdir):
        raise SystemExit(f"introuvable: {gdir}")
    res = os.path.join(gdir, "results")
    os.makedirs(res, exist_ok=True)

    # --- 1. input_ai.csv (les clones seuls, sans les pages reelles de reference)
    rows = [r for r in csv.DictReader(open(os.path.join(gdir, "labels.csv")))
            if r["kind"] == "ai"]
    ai_csv = os.path.join(gdir, "input_ai.csv")
    with open(ai_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["brand", "scr_path", "domain"])
        for r in rows:
            w.writerow([r["brand"], r["scr_path"], r["domain"]])
    print(f"{len(rows)} clones a scorer -> {ai_csv}")

    if not args.skip_scoring:
        # --- 2. les 6 detecteurs de reference
        run([PY, os.path.join(HERE, "run_all.py"),
             f"-input_csv={ai_csv}", f"-input_folder={gdir}",
             f"-results_dir={res}"], cwd=HERE, label="run_all (6 detecteurs)")

        # --- 3. les 4 VLM
        if not args.skip_vlm:
            for tag, model in VLMS:
                run([PY, os.path.join(HERE, "bench_vlm.py"),
                     f"-input_csv={ai_csv}", f"-input_folder={gdir}",
                     f"-output_csv={os.path.join(res, tag + '.csv')}",
                     f"-model={model}"], cwd=HERE, label=f"bench_vlm {tag}")

    # --- 4. consolidation
    run([PY, os.path.join(HERE, "build_bench_full.py")], cwd=HERE,
        label="build_bench_full")

    # --- 5. PhishZoo corrige sur les seules lignes manquantes
    bench = os.path.join(REPO, "data", "bench_full")
    labels = list(csv.DictReader(open(os.path.join(bench, "labels.csv"))))
    pz_path = os.path.join(bench, "results", "phishzoo.csv")
    have = {r["scr_path"] for r in csv.DictReader(open(pz_path))}
    missing = [r for r in labels if r["scr_path"] not in have]
    if missing:
        print(f"\nPhishZoo : {len(missing)} lignes manquantes -> run cible")
        tmp_in = os.path.join(bench, "_phishzoo_todo.csv")
        tmp_out = os.path.join(bench, "_phishzoo_new.csv")
        with open(tmp_in, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["brand", "scr_path", "domain"])
            for r in missing:
                w.writerow([r["brand"], r["scr_path"], r["domain"]])
        run(["conda", "run", "-n", "env_phishzoo", "--no-capture-output",
             "python", "bench_phishzoo_fast.py",
             f"-input_csv={tmp_in}", f"-input_folder={bench}",
             f"-output_csv={tmp_out}"],
            cwd=os.path.join(REPO, "code", "PhishZoo"), label="phishzoo (nouvelles lignes)")
        new = list(csv.DictReader(open(tmp_out)))
        old = list(csv.DictReader(open(pz_path)))
        cols = list(old[0].keys())
        with open(pz_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(old + [{c: r.get(c, "") for c in cols} for r in new])
        os.remove(tmp_in); os.remove(tmp_out)
        print(f"  phishzoo.csv : {len(old)} + {len(new)} = {len(old)+len(new)} lignes")

    # --- 6. evaluations
    for script, extra in [
        ("eval_matrix.py", [f"-labels={bench}/labels.csv",
                            f"-results={bench}/results", f"-out_dir={bench}"]),
        ("fpr_eval.py", [f"-labels={bench}/labels.csv",
                         f"-results_dir={bench}/results", f"-out_dir={bench}"]),
        ("final_summary.py", []),
        ("cost_eval.py", []),
    ]:
        run([PY, os.path.join(HERE, script)] + extra, cwd=HERE, label=script)

    print("\nTermine.")


if __name__ == "__main__":
    main()

"""
Orchestre l'experience d'attaque adverse sur plusieurs sites du seedset :
pour chaque site -> generation des versions attaquees -> scoring par les 11
detecteurs -> evaluation de resistance.

Resistance = le detecteur flague phishing ET predit la bonne marque
(critere de eval_resistance.py).

Robuste : si run_attack_matrix s'arrete avant d'avoir traite toutes les attaques
(crash Chrome), on le relance (skip_existing reprend). Idempotent : re-lancable.

Usage :
  python run_experiment_sites.py                 # les 4 sites hors PayPal
  python run_experiment_sites.py -sites="Vodafone,Netflix"
"""
import os
import sys
import csv
import json
import time
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BENCH = os.path.join(REPO, "benchmark")
PY = sys.executable  # python conda base

VLMS = [("anthropic/claude-sonnet-4.5", "vlm_claude"),
        ("x-ai/grok-4.5", "vlm_grok"),
        ("openai/gpt-4o", "vlm_gpt"),
        ("google/gemini-2.5-pro", "vlm_gemini")]
DEFAULT_SITES = ["ASB Bank Limited", "Alaska USA Federal Credit Union",
                 "Vodafone", "Netflix"]


def sh(cmd, cwd=None, label=""):
    t0 = time.time()
    print(f"    $ {label or ' '.join(str(c) for c in cmd[:3])}", flush=True)
    r = subprocess.run(cmd, cwd=cwd)
    print(f"      -> code {r.returncode} en {time.time()-t0:.0f}s", flush=True)
    return r.returncode


def n_expected(site):
    import json as _j
    taxo = _j.load(open(os.path.join(HERE, "adversarial_manipulation_visual.json")))
    sys.path.insert(0, HERE)
    from run_attack_matrix import html_css_attacks
    return len(html_css_attacks(taxo))


def n_done(site):
    d = os.path.join(HERE, "attack_runs_matrix", site)
    if not os.path.isdir(d):
        return 0
    return sum(1 for t in os.listdir(d)
               if t.startswith("T") and os.path.exists(os.path.join(d, t, "record.json")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-sites", default=",".join(DEFAULT_SITES))
    ap.add_argument("-max_gen_retries", type=int, default=4)
    args = ap.parse_args()
    sites = [s.strip() for s in args.sites.split(",") if s.strip()]

    for si, site in enumerate(sites, 1):
        print(f"\n########## SITE {si}/{len(sites)} : {site} ##########", flush=True)
        exp = n_expected(site)

        # 1. generation (avec reprise si un crash a interrompu)
        for attempt in range(1, args.max_gen_retries + 1):
            done = n_done(site)
            if done >= exp:
                print(f"  generation complete ({done}/{exp})", flush=True)
                break
            print(f"  generation, essai {attempt} ({done}/{exp} deja faits)", flush=True)
            sh([PY, os.path.join(HERE, "run_attack_matrix.py"), "-site", site],
               cwd=HERE, label=f"run_attack_matrix -site={site}")
        done = n_done(site)
        if done < exp:
            print(f"  !! generation incomplete ({done}/{exp}) apres "
                  f"{args.max_gen_retries} essais — on score quand meme", flush=True)

        # 2. scoring : 6 detecteurs de reference + 5 VLM
        D = os.path.join(HERE, "attack_runs_matrix", site)
        inp = os.path.join(D, "input.csv")
        res = os.path.join(D, "results")
        sh([PY, os.path.join(BENCH, "run_all.py"), f"-input_csv={inp}",
            f"-input_folder={D}", f"-results_dir={res}"], cwd=BENCH,
           label="run_all (6 detecteurs reference)")
        for model, tag in VLMS:
            sh([PY, os.path.join(BENCH, "bench_vlm.py"), f"-input_csv={inp}",
                f"-input_folder={D}", f"-output_csv={os.path.join(res, tag + '.csv')}",
                f"-model={model}"], cwd=BENCH, label=f"bench_vlm {tag}")
        sh([PY, os.path.join(BENCH, "bench_vlm.py"), f"-input_csv={inp}",
            f"-input_folder={D}", f"-output_csv={os.path.join(res, 'vlm_qwen.csv')}",
            "-provider=ollama"], cwd=BENCH, label="bench_vlm vlm_qwen (local)")

        # 3. evaluation
        sh([PY, os.path.join(HERE, "eval_resistance.py"), f"-run={D}"],
           cwd=HERE, label="eval_resistance")

    print("\nALL_SITES_DONE", flush=True)


if __name__ == "__main__":
    main()

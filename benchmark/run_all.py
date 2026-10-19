"""
Orchestrateur du benchmark : lance chaque technique dans son environnement
conda, mesure le temps total de chacune, puis genere le recapitulatif.

Usage (depuis PhishingEval/benchmark, avec n'importe quel python) :
  python run_all.py -input_csv=../data/data_test/data_test.csv \
                    -input_folder=../data/data_test
  python run_all.py -input_csv=... -input_folder=... -techniques=phishpedia,emd

Sorties dans benchmark/results/ :
  <technique>.csv        resultats standardises par capture
  <technique>_meta.json  temps de setup/inference, seuil, type de score
  logs/<technique>.log   sortie complete du script
  timings.json           temps murs mesures par l'orchestrateur
  summary.csv / summary.md   recapitulatif final
"""
import os
import sys
import json
import time
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

# definition des 7 techniques ; DynaPhish est declaree mais non executable
# (environnement non reinstallable, cf. README du depot original)
TECHNIQUES = {
    "phishpedia": {
        "env": "env_phishpedia",
        "cwd": os.path.join(REPO, "code", "reproduce_phishpedia"),
        "script": "bench_phishpedia.py",
        "extra": ["-siamese_weights=models/bit.pth.tar",
                  "-targetlist=../../data/targetlist/expand277"],
    },
    "phishintention": {
        "env": "env_phishintention",
        "cwd": os.path.join(REPO, "code", "reproduce_phishintention"),
        "script": "bench_phishintention.py",
        "extra": ["-expand=N"],
    },
    "visualphishnet": {
        "env": "env_visualphishnet",
        "cwd": os.path.join(REPO, "code", "VisualPhishnet"),
        "script": "bench_visualphishnet.py",
        "extra": ["-targetlist=merge277"],
    },
    "emd": {
        "env": "env_emd",
        "cwd": os.path.join(REPO, "code", "EMD"),
        "script": "bench_emd.py",
        "extra": ["-targetlist=../../data/targetlist/merge277"],
    },
    "phishzoo": {
        "env": "env_phishzoo",
        "cwd": os.path.join(REPO, "code", "PhishZoo"),
        # version optimisee : scores IDENTIQUES a bench_phishzoo.py (verifie),
        # ~95x plus rapide sur le cas sans HTML (logos + capture caches, plus de
        # recalcul SIFT redondant). 1er run : ~100s pour construire le cache logos.
        "script": "bench_phishzoo_fast.py",
        "extra": ["-targetlist=../../data/targetlist/expand277"],
    },
    "involution": {
        "env": "env_involution",
        "cwd": os.path.join(REPO, "code", "Involution"),
        "script": "bench_involution.py",
        "extra": ["-targetlist=../../../data/targetlist/expand277"],
    },
    # detecteur VLM : tourne dans le Python BASE (openai SDK + cle OpenRouter),
    # PAS dans un env conda -> marque "base": True (traite a part dans la boucle).
    "vlm": {
        "base": True,
        "cwd": HERE,
        "script": "bench_vlm.py",
        "extra": [],
    },
    "dynaphish": None,  # non executable pour le moment
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-results_dir", default=os.path.join(HERE, "results"))
    parser.add_argument("-techniques",
                        default="phishpedia,phishintention,visualphishnet,emd,phishzoo,involution",
                        help="Liste separee par des virgules")
    args = parser.parse_args()

    input_csv = os.path.abspath(args.input_csv)
    input_folder = os.path.abspath(args.input_folder)
    results_dir = os.path.abspath(args.results_dir)
    logs_dir = os.path.join(results_dir, "logs")
    os.makedirs(logs_dir, exist_ok=True)

    wanted = [t.strip() for t in args.techniques.split(",") if t.strip()]
    timings, statuses = {}, {}

    for name in wanted:
        spec = TECHNIQUES.get(name)
        if spec is None:
            print(f"== {name}: non executable (ignoree) ==")
            statuses[name] = "unavailable"
            continue
        output_csv = os.path.join(results_dir, f"{name}.csv")
        common = [f"-input_csv={input_csv}", f"-input_folder={input_folder}",
                  f"-output_csv={output_csv}"]
        if spec.get("base"):
            # detecteur sans env conda (VLM) : Python courant
            cmd = [sys.executable, spec["script"]] + common + spec["extra"]
            env_label = "base"
        else:
            cmd = ["conda", "run", "-n", spec["env"], "--no-capture-output",
                   "python", spec["script"]] + common + spec["extra"]
            env_label = spec["env"]
        log_path = os.path.join(logs_dir, f"{name}.log")
        print(f"\n== {name} (env {env_label}) ==\n   log: {log_path}")
        t0 = time.time()
        with open(log_path, "w") as log:
            ret = subprocess.run(cmd, cwd=spec["cwd"], stdout=log,
                                 stderr=subprocess.STDOUT)
        elapsed = time.time() - t0
        timings[name] = round(elapsed, 2)
        statuses[name] = "ok" if ret.returncode == 0 else f"failed({ret.returncode})"
        print(f"   -> {statuses[name]} en {elapsed:.1f}s")

    with open(os.path.join(results_dir, "timings.json"), "w") as f:
        json.dump({"wall_time_s": timings, "status": statuses}, f, indent=2)

    # recapitulatif final
    print("\n== Generation du recapitulatif ==")
    subprocess.run([sys.executable, os.path.join(HERE, "summarize.py"),
                    f"-results_dir={results_dir}"])


if __name__ == "__main__":
    main()

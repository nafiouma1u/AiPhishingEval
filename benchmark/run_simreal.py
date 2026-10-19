"""
Orchestrateur "similarite ciblee faux <-> vrai".

Pour chaque technique, mesure la similarite (propre a la technique) entre
chaque capture (faux site) et les references de SA VRAIE marque (le vrai site),
puis consolide le tout en une matrice capture x technique.

Usage :
  python run_simreal.py -input_csv=../data/data_test/ai_generated/input.csv \
                        -input_folder=../data/data_test/ai_generated
"""
import os
import csv
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

TECHNIQUES = {
    "phishpedia": {
        "env": "env_phishpedia",
        "cwd": os.path.join(REPO, "code", "reproduce_phishpedia"),
        "script": "simreal_phishpedia.py", "extra": [],
    },
    "phishintention": {
        "env": "env_phishintention",
        "cwd": os.path.join(REPO, "code", "reproduce_phishintention"),
        "script": "simreal_phishintention.py", "extra": ["-expand=N"],
    },
    "visualphishnet": {
        "env": "env_visualphishnet",
        "cwd": os.path.join(REPO, "code", "VisualPhishnet"),
        "script": "simreal_visualphishnet.py", "extra": ["-targetlist=merge277"],
    },
    "emd": {
        "env": "env_emd",
        "cwd": os.path.join(REPO, "code", "EMD"),
        "script": "simreal_emd.py",
        "extra": ["-targetlist=../../data/targetlist/merge277"],
    },
    "phishzoo": {
        "env": "env_phishzoo",
        "cwd": os.path.join(REPO, "code", "PhishZoo"),
        "script": "simreal_phishzoo.py",
        "extra": ["-targetlist=../../data/targetlist/expand277"],
    },
    "involution": {
        "env": "env_involution",
        "cwd": os.path.join(REPO, "code", "Involution", "involution_paddlepaddle"),
        "script": "simreal_involution.py",
        "extra": ["-targetlist=../../../data/targetlist/expand277"],
    },
}


def consolidate(results_dir):
    """Fusionne les simreal_<tech>.csv en une matrice + un format long."""
    rows, techs = {}, []
    for tech in TECHNIQUES:
        path = os.path.join(results_dir, f"simreal_{tech}.csv")
        if not os.path.exists(path):
            continue
        techs.append(tech)
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                rows.setdefault(r["scr_path"], {"true_brand": r["true_brand"]})
                rows[r["scr_path"]][tech] = (r["real_vs_fake_similarity"],
                                             r["score_type"], r["direction"])

    wide = os.path.join(results_dir, "real_vs_fake_similarity.csv")
    with open(wide, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "true_brand"] + techs)
        for cap in sorted(rows):
            w.writerow([cap, rows[cap]["true_brand"]] +
                       [rows[cap].get(t, ("",))[0] for t in techs])

    # affichage
    print("\n=== Similarite faux <-> vrai (par technique) ===")
    print("(echelles differentes ; voir score_type / direction)\n")
    for cap in sorted(rows):
        print(f"### {cap}  (vraie marque : {rows[cap]['true_brand']})")
        for t in techs:
            if t in rows[cap]:
                score, st, direction = rows[cap][t]
                print(f"    {t:>16} : {score:>8}   [{st}, {direction}]")
        print()
    print(f"Matrice ecrite : {wide}")
    return techs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-results_dir", default=os.path.join(HERE, "results"))
    parser.add_argument("-techniques",
                        default=",".join(TECHNIQUES.keys()))
    args = parser.parse_args()

    input_csv = os.path.abspath(args.input_csv)
    input_folder = os.path.abspath(args.input_folder)
    results_dir = os.path.abspath(args.results_dir)
    logs_dir = os.path.join(results_dir, "logs")
    os.makedirs(logs_dir, exist_ok=True)

    for name in [t.strip() for t in args.techniques.split(",") if t.strip()]:
        spec = TECHNIQUES.get(name)
        if spec is None:
            print(f"== {name}: inconnue, ignoree =="); continue
        output_csv = os.path.join(results_dir, f"simreal_{name}.csv")
        cmd = ["conda", "run", "-n", spec["env"], "--no-capture-output",
               "python", spec["script"],
               f"-input_csv={input_csv}", f"-input_folder={input_folder}",
               f"-output_csv={output_csv}"] + spec["extra"]
        log_path = os.path.join(logs_dir, f"simreal_{name}.log")
        print(f"\n== {name} (env {spec['env']}) ==  log: {log_path}")
        with open(log_path, "w") as log:
            ret = subprocess.run(cmd, cwd=spec["cwd"], stdout=log,
                                 stderr=subprocess.STDOUT)
        print(f"   -> {'ok' if ret.returncode == 0 else 'FAILED'}")

    consolidate(results_dir)

    # fusion avec les top-matches des bench_*.csv (si presents) -> similarity_full.csv
    print("\n== Fusion sim vrai site + sim max (combine_similarity.py) ==")
    subprocess.run(["python", os.path.join(HERE, "combine_similarity.py"),
                    f"-results_dir={results_dir}"])


if __name__ == "__main__":
    main()

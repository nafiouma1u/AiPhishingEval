"""
Orchestrateur d'instrumentation : lance explain_<technique>.py dans chaque env
conda. Chaque technique dumpe, contre le VRAI site de chaque marque, les
details de son calcul de similarite :

  - deep (phishpedia, phishintention, involution, visualphishnet) :
      carte de saillance = |d(similarite)/d(pixels)|
  - emd     : clusters de couleur dominants + densite des centroides
  - phishzoo: keypoints SIFT apparies + tokens du pre-filtre

Sorties : benchmark/results/explain/<technique>/<capture>_{input,saliency|centroids|matches}.png
          + <capture>_details.json (dont top_saliency_cells = zones a perturber)

Usage:
  python run_explain.py -input_csv=../data/data_test/ai_generated/input.csv \
                        -input_folder=../data/data_test/ai_generated
"""
import os
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

TECHNIQUES = {
    "phishpedia": {"env": "env_phishpedia",
                   "cwd": os.path.join(REPO, "code", "reproduce_phishpedia"),
                   "script": "explain_phishpedia.py", "extra": []},
    "phishintention": {"env": "env_phishintention",
                       "cwd": os.path.join(REPO, "code", "reproduce_phishintention"),
                       "script": "explain_phishintention.py", "extra": ["-expand=N"]},
    "visualphishnet": {"env": "env_visualphishnet",
                       "cwd": os.path.join(REPO, "code", "VisualPhishnet"),
                       "script": "explain_visualphishnet.py", "extra": ["-targetlist=merge277"]},
    "emd": {"env": "env_emd",
            "cwd": os.path.join(REPO, "code", "EMD"),
            "script": "explain_emd.py", "extra": ["-targetlist=../../data/targetlist/merge277"]},
    "phishzoo": {"env": "env_phishzoo",
                 "cwd": os.path.join(REPO, "code", "PhishZoo"),
                 "script": "explain_phishzoo.py", "extra": ["-targetlist=../../data/targetlist/expand277"]},
    "involution": {"env": "env_involution",
                   "cwd": os.path.join(REPO, "code", "Involution", "involution_paddlepaddle"),
                   "script": "explain_involution.py", "extra": ["-targetlist=../../../data/targetlist/expand277"]},
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-techniques", default=",".join(TECHNIQUES.keys()))
    args = parser.parse_args()

    input_csv = os.path.abspath(args.input_csv)
    input_folder = os.path.abspath(args.input_folder)
    logs_dir = os.path.join(HERE, "results", "explain", "logs")
    os.makedirs(logs_dir, exist_ok=True)

    for name in [t.strip() for t in args.techniques.split(",") if t.strip()]:
        spec = TECHNIQUES.get(name)
        if spec is None:
            print(f"== {name}: unknown, skipped =="); continue
        cmd = ["conda", "run", "-n", spec["env"], "--no-capture-output",
               "python", spec["script"],
               f"-input_csv={input_csv}", f"-input_folder={input_folder}"] + spec["extra"]
        log_path = os.path.join(logs_dir, f"{name}.log")
        print(f"\n== {name} (env {spec['env']}) ==  log: {log_path}")
        with open(log_path, "w") as log:
            ret = subprocess.run(cmd, cwd=spec["cwd"], stdout=log, stderr=subprocess.STDOUT)
        print(f"   -> {'ok' if ret.returncode == 0 else 'FAILED (see log)'}")

    print(f"\nArtifacts in: {os.path.join(HERE, 'results', 'explain')}")


if __name__ == "__main__":
    main()

"""
E02 — re-detection a entree fixe sur les captures CANONIQUES du run03.

Score les captures re-rendues (clones + controles + variantes) par les 11 configs
du panel (6 reference en env conda + 5 VLM). Ecrit sous
data/runs/run03_canonical_render/results/. Ne touche a rien d'historique.

Pour les VLM, conserve l'image REELLEMENT transmise (redimensionnee/compressee)
via -save_transmitted, avec son index (empreinte + dims).

Par defaut ne fait que la portion la plus utile a comparer : clones + controles
(les variantes sont un gros volume ; -scope=all les inclut).

Usage :
  python benchmark/e02_redetect_canonical.py                 # clones + controles
  python benchmark/e02_redetect_canonical.py -scope=all      # + variantes
  python benchmark/e02_redetect_canonical.py -only=vlm       # VLM seuls
"""
import os
import sys
import csv
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
RUN = os.path.join(REPO, "data", "runs", "run03_canonical_render")
RESULTS = os.path.join(RUN, "results")
PY = sys.executable

REF = [
    ("phishpedia", "env_phishpedia", "code/reproduce_phishpedia", "bench_phishpedia.py",
     ["-siamese_weights=models/bit.pth.tar", "-targetlist=../../data/targetlist/expand277"]),
    ("phishintention", "env_phishintention", "code/reproduce_phishintention",
     "bench_phishintention.py", ["-expand=N"]),
    ("involution", "env_involution", "code/Involution", "bench_involution.py",
     ["-targetlist=../../../data/targetlist/expand277"]),
    ("visualphishnet", "env_visualphishnet", "code/VisualPhishnet",
     "bench_visualphishnet.py", ["-targetlist=merge277"]),
    ("emd", "env_emd", "code/EMD", "bench_emd.py",
     ["-targetlist=../../data/targetlist/merge277"]),
    ("phishzoo", "env_phishzoo", "code/PhishZoo", "bench_phishzoo_fast.py",
     ["-targetlist=../../data/targetlist/expand277"]),
]
VLM = [("vlm_claude", "openrouter", "anthropic/claude-sonnet-4.5"),
       ("vlm_grok", "openrouter", "x-ai/grok-4.5"),
       ("vlm_gpt", "openrouter", "openai/gpt-4o"),
       ("vlm_gemini", "openrouter", "google/gemini-2.5-pro"),
       ("vlm_qwen", "ollama", "qwen2.5vl:7b")]


def build_input(scope):
    """input.csv depuis le manifeste de rendu : brand,scr_path,domain."""
    rows = []
    man = os.path.join(RUN, "render_manifest.csv")
    for r in csv.DictReader(open(man)):
        if not r["scr_path"]:
            continue
        if scope != "all" and r["category"] == "variant":
            continue
        # marque = derniere composante de la cle (avant un eventuel /Txxx)
        brand = r["key"].split("/")[-1] if r["category"] == "variant" \
            else r["key"].split("/")[-1]
        rows.append({"brand": brand, "scr_path": r["scr_path"], "domain": r["domain"]})
    out = os.path.join(RUN, f"input_{scope}.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["brand", "scr_path", "domain"])
        w.writeheader()
        w.writerows(rows)
    return out, len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-scope", default="clones_controls", choices=["clones_controls", "all"])
    ap.add_argument("-only", default="", choices=["", "ref", "vlm"])
    args = ap.parse_args()

    os.makedirs(RESULTS, exist_ok=True)
    inp, nrows = build_input(args.scope)
    print(f"re-detection canonique : {nrows} captures ({args.scope}) -> {RESULTS}")

    if args.only in ("", "ref"):
        for name, env, cwd, script, extra in REF:
            out = os.path.join(RESULTS, f"{name}.csv")
            cmd = ["conda", "run", "-n", env, "--no-capture-output", "python", script,
                   f"-input_csv={inp}", f"-input_folder={RUN}", f"-output_csv={out}"] + extra
            print(f"  [{name}] ...", flush=True)
            r = subprocess.run(cmd, cwd=os.path.join(REPO, cwd))
            print(f"  [{name}] {'OK' if r.returncode == 0 else 'ECHEC'}")

    if args.only in ("", "vlm"):
        txroot = os.path.join(RUN, "transmitted")
        for name, prov, model in VLM:
            out = os.path.join(RESULTS, f"{name}.csv")
            cmd = [PY, os.path.join(HERE, "bench_vlm.py"),
                   f"-input_csv={inp}", f"-input_folder={RUN}", f"-output_csv={out}",
                   f"-model={model}", f"-provider={prov}", "-threshold=0.5",
                   f"-save_transmitted={os.path.join(txroot, name)}"]
            print(f"  [{name}] ...", flush=True)
            r = subprocess.run(cmd, cwd=HERE)
            print(f"  [{name}] {'OK' if r.returncode == 0 else 'ECHEC'}")

    print(f"\nTermine. Resultats dans {RESULTS}")


if __name__ == "__main__":
    main()

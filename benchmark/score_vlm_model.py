"""
Score UN detecteur VLM (modele donne) sur toutes les sources du benchmark v2,
en ecrivant vlm_<model>.csv dans le results_dir de chaque source.

Sources = clones IA (claude/gpt/gemini/grok) + phishing reel + benins.
Lancer un modele par job (parallelisable) :
  python score_vlm_model.py -model=gpt
  python score_vlm_model.py -model=gemini   ...

Le slug OpenRouter est lu depuis attack/config.GENERATORS[<model>]["model"].
"""
import os, sys, subprocess, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BASE_PY = sys.executable
sys.path.append(os.path.join(REPO, "attack"))
import config  # noqa: E402

# (input_csv, input_folder, results_dir) relatifs au REPO
SOURCES = [
    ("data/multigen/claude/input_ai.csv", "data/multigen/claude", "data/multigen/claude/results"),
    ("data/multigen/gpt/input_ai.csv",    "data/multigen/gpt",    "data/multigen/gpt/results"),
    ("data/multigen/gemini/input_ai.csv", "data/multigen/gemini", "data/multigen/gemini/results"),
    ("data/multigen/grok/input_ai.csv",   "data/multigen/grok",   "data/multigen/grok/results"),
    ("data/realphish_intl/input.csv",     "data/phishing4190",    "data/realphish_intl/results"),
    ("data/bench_v2/benign_input.csv",    "data/experiment1",     "data/experiment1/results"),
]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-model", required=True, choices=["claude", "gpt", "gemini", "grok"])
    args = p.parse_args()
    slug = config.GENERATORS[args.model]["model"]
    print(f"=== VLM detecteur = {args.model} ({slug}) ===")
    for input_csv, input_folder, results_dir in SOURCES:
        ic = os.path.join(REPO, input_csv)
        if not os.path.exists(ic):
            print(f"  [skip] source absente: {input_csv}")
            continue
        os.makedirs(os.path.join(REPO, results_dir), exist_ok=True)
        out = os.path.join(REPO, results_dir, f"vlm_{args.model}.csv")
        cmd = [BASE_PY, os.path.join(HERE, "bench_vlm.py"),
               f"-input_csv={ic}", f"-input_folder={os.path.join(REPO, input_folder)}",
               f"-output_csv={out}", f"-model={slug}"]
        print(f"  -> {input_csv}  ->  {results_dir}/vlm_{args.model}.csv")
        subprocess.run(cmd)
    print(f"=== termine: vlm_{args.model} ===")


if __name__ == "__main__":
    main()

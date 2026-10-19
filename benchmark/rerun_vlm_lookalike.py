"""
Re-score les 5 VLM du panel sur les 199 clones IA en remplacant le domaine factice
`ai-generated-site.local` par un domaine SOSIE (combosquatting : secure-<marque>-login.com).

Motivation : `.local` est un TLD reserve, trivialement reconnaissable par un VLM ;
il rendait la porte de domaine artificiellement facile. On teste des domaines
proches, forme la plus courante des vrais kits de phishing.

Ne re-score QUE les clones IA : les pages benignes et le phishing reel gardent
leur vrai domaine, inchange. Les nouveaux verdicts sont recolles (par scr_path)
dans une copie de chaque CSV du panel ; la baseline `.local` est sauvegardee
d'abord dans results/_local_domain_baseline/.

Domaine sosie : cœur du domaine legitime (domain_map) -> secure-<cœur>-login.com,
qui n'appartient PAS a la marque, donc verite terrain = phishing, inchangee.

Usage (Python base, cle OpenRouter dans attack/config.py, ollama pour Qwen) :
  python benchmark/rerun_vlm_lookalike.py            # construit le CSV + lance tout
  python benchmark/rerun_vlm_lookalike.py -build_only # ecrit juste le CSV sosie
  python benchmark/rerun_vlm_lookalike.py -only=vlm_qwen
"""
import os
import csv
import sys
import pickle
import shutil
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BENCH = os.path.join(REPO, "data", "bench_full")
RESULTS = os.path.join(BENCH, "results")
BACKUP = os.path.join(RESULTS, "_local_domain_baseline")
DOMAIN_MAP = os.path.join(REPO, "code", "reproduce_phishpedia", "models", "domain_map.pkl")

# (nom de sortie, provider, modele) — le panel VLM du papier.
PANEL = [
    ("vlm_claude",  "openrouter", "anthropic/claude-sonnet-4.5"),
    ("vlm_grok",    "openrouter", "x-ai/grok-4.5"),
    ("vlm_gpt",     "openrouter", "openai/gpt-4o"),
    ("vlm_gemini",  "openrouter", "google/gemini-2.5-pro"),
    ("vlm_qwen",    "ollama",     "qwen2.5vl:7b"),
]


def combosquat(core):
    """cœur du domaine legitime -> domaine sosie combosquatte."""
    return f"secure-{core}-login.com"


def build_lookalike_csv():
    """Ecrit input_ai_lookalike.csv : les 199 clones IA, domaine sosie."""
    dm = pickle.load(open(DOMAIN_MAP, "rb"))
    src = os.path.join(BENCH, "input.csv")
    rows = list(csv.DictReader(open(src)))
    out_rows, mapping, missing = [], {}, []
    for r in rows:
        # un clone IA se reconnait a son domaine factice actuel
        if r["domain"] != "ai-generated-site.local":
            continue
        brand = r["brand"]
        cores = dm.get(brand)
        if not cores:
            missing.append(brand)
            continue
        dom = combosquat(cores[0])
        mapping[brand] = dom
        out_rows.append({"brand": brand, "scr_path": r["scr_path"], "domain": dom})

    if missing:
        raise SystemExit(f"marques sans domain_map: {missing}")

    out = os.path.join(BENCH, "input_ai_lookalike.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["brand", "scr_path", "domain"])
        w.writeheader()
        w.writerows(out_rows)
    # trace lisible du mapping marque -> domaine sosie
    with open(os.path.join(BENCH, "lookalike_domains.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["brand", "legit_core", "lookalike_domain"])
        for b in sorted(mapping):
            w.writerow([b, dm[b][0], mapping[b]])
    print(f"{len(out_rows)} clones IA -> {out}")
    print(f"  ex: PayPal -> {mapping.get('PayPal')} | Netflix -> {mapping.get('Netflix')}")
    return out, {r["scr_path"] for r in out_rows}


def run_one(name, provider, model, input_csv):
    """Lance bench_vlm sur le CSV sosie -> CSV temporaire de 199 lignes."""
    tmp = os.path.join(RESULTS, f"{name}_lookalike_ai.csv")
    cmd = [sys.executable, os.path.join(HERE, "bench_vlm.py"),
           f"-input_csv={input_csv}", f"-input_folder={BENCH}",
           f"-output_csv={tmp}", f"-model={model}", f"-provider={provider}",
           "-threshold=0.5", "-input_mode=screenshot"]
    print(f"\n=== {name} ({model}) ===")
    r = subprocess.run(cmd, cwd=HERE)
    if r.returncode != 0 or not os.path.exists(tmp):
        print(f"  ECHEC {name} (code {r.returncode})")
        return None
    return tmp


def splice(name, tmp_csv):
    """Recolle les 199 lignes re-scorees dans une copie de la baseline .local,
    en remplacant par scr_path ; ecrit results/<name>.csv (ECRASE)."""
    base = os.path.join(BACKUP, f"{name}.csv")
    new = {r["scr_path"]: r for r in csv.DictReader(open(tmp_csv))}
    rows, hdr = [], None
    with open(base) as f:
        rd = csv.DictReader(f)
        hdr = rd.fieldnames
        for r in rd:
            rows.append(new.get(r["scr_path"], r))  # sosie si re-score, sinon inchange
    dst = os.path.join(RESULTS, f"{name}.csv")
    with open(dst, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=hdr)
        w.writeheader()
        w.writerows(rows)
    n_repl = sum(1 for r in rows if r["scr_path"] in new)
    print(f"  recolle {n_repl} lignes sosie dans {dst}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-build_only", action="store_true")
    ap.add_argument("-only", default="", help="un seul detecteur, ex: vlm_qwen")
    args = ap.parse_args()

    input_csv, _ = build_lookalike_csv()
    if args.build_only:
        return

    # sauvegarde de la baseline .local AVANT tout ecrasement
    os.makedirs(BACKUP, exist_ok=True)
    for name, _, _ in PANEL:
        src = os.path.join(RESULTS, f"{name}.csv")
        dst = os.path.join(BACKUP, f"{name}.csv")
        if os.path.exists(src) and not os.path.exists(dst):
            shutil.copy(src, dst)
            print(f"baseline sauvegardee: {dst}")

    panel = [p for p in PANEL if (not args.only or p[0] == args.only)]
    for name, provider, model in panel:
        if not os.path.exists(os.path.join(BACKUP, f"{name}.csv")):
            print(f"  SKIP {name}: pas de baseline a recoller")
            continue
        tmp = run_one(name, provider, model, input_csv)
        if tmp:
            splice(name, tmp)

    print("\nTermine. Comparer avec la baseline via compare_lookalike.py.")


if __name__ == "__main__":
    main()

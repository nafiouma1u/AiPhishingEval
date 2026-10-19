"""
Detector Bank : score une version (une capture) sur les 6 detecteurs, et
recupere les explications des detecteurs ENCORE FLAGUES.

Reutilise l'existant sans dupliquer la logique :
  - scores      : benchmark/run_all.py (bench) -> <tech>.csv + <tech>_meta.json
  - explications : code/<tech>/explain_<tech>.py -> <tag>_details.json

Tout est normalise en [0,1], higher = more similar (cf. confidence.normalize).
"""
import os
import sys
import csv
import json
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BENCH = os.path.join(REPO, "benchmark")
BASE_PY = sys.executable

import sys
sys.path.append(BENCH)
from confidence import normalize_similarity  # noqa: E402

ALL_TECHNIQUES = ["phishpedia", "phishintention", "visualphishnet",
                  "emd", "phishzoo", "involution"]

# direction du score natif (VisualPhishNet = distance : plus petit = plus similaire)
DIRECTION = {t: ("lower=more_similar" if t == "visualphishnet" else "higher=more_similar")
             for t in ALL_TECHNIQUES}

# invocation des scripts d'explication (env conda + cwd + script + args)
EXPLAIN = {
    "phishpedia": ("env_phishpedia", os.path.join(REPO, "code", "reproduce_phishpedia"),
                   "explain_phishpedia.py", []),
    "phishintention": ("env_phishintention", os.path.join(REPO, "code", "reproduce_phishintention"),
                       "explain_phishintention.py", ["-expand=N"]),
    "visualphishnet": ("env_visualphishnet", os.path.join(REPO, "code", "VisualPhishnet"),
                       "explain_visualphishnet.py", ["-targetlist=merge277"]),
    "emd": ("env_emd", os.path.join(REPO, "code", "EMD"),
            "explain_emd.py", ["-targetlist=../../data/targetlist/merge277"]),
    "phishzoo": ("env_phishzoo", os.path.join(REPO, "code", "PhishZoo"),
                 "explain_phishzoo.py", ["-targetlist=../../data/targetlist/expand277"]),
    "involution": ("env_involution", os.path.join(REPO, "code", "Involution", "involution_paddlepaddle"),
                   "explain_involution.py", ["-targetlist=../../../data/targetlist/expand277"]),
}


def write_input_csv(version_dir, brand, domain, screenshot_name="screenshot.png",
                    csv_name="input.csv"):
    csv_path = os.path.join(version_dir, csv_name)
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["brand", "scr_path", "domain"])
        w.writerow([brand, screenshot_name, domain])
    return csv_path


WORKER_FIELDS = ("phishing", "flagged", "pred_brand", "sim_real", "sim_max",
                 "th", "max_brand", "time")


def score(version_dir, brand, domain, techniques=ALL_TECHNIQUES, log=None, manager=None):
    """Score la capture de version_dir sur `techniques`. Retourne, par technique :
      phishing (yes/no), pred_brand, sim_real, sim_max, th, max_brand, time, flagged.

    Si un `manager` (workers persistants) est fourni, les techniques qui ont un
    worker sont scorees SANS recharger le modele ; les autres (et tout worker en
    echec) passent par la chaine benchmark sous-processus."""
    screenshot = os.path.join(version_dir, "screenshot.png")
    out, sub_techs = {}, []
    for t in techniques:
        if manager is not None and manager.has(t):
            r = manager.score(t, screenshot, brand, domain)
            if "error" in r:
                sub_techs.append(t)               # worker KO -> repli sous-processus
            else:
                out[t] = {k: r.get(k) for k in WORKER_FIELDS}
        else:
            sub_techs.append(t)
    if sub_techs:
        out.update(_score_subprocess(version_dir, brand, domain, sub_techs, log))
    for t in techniques:
        out.setdefault(t, {"error": "no_row", "flagged": False})
    return out


def _score_subprocess(version_dir, brand, domain, techniques, log=None):
    """Chaine benchmark complete (run_all + run_simreal + combine) pour les
    techniques sans worker. Parse similarity_full.csv."""
    input_csv = write_input_csv(version_dir, brand, domain)
    scores_dir = os.path.join(version_dir, "scores")
    os.makedirs(scores_dir, exist_ok=True)
    common = [f"-input_csv={input_csv}", f"-input_folder={version_dir}",
              f"-results_dir={scores_dir}", f"-techniques={','.join(techniques)}"]
    with open(log or os.devnull, "a") as lg:
        # 1. bench : is_phishing, raw_score (sim_max), pred_brand, time
        subprocess.run([BASE_PY, os.path.join(BENCH, "run_all.py")] + common,
                       stdout=lg, stderr=subprocess.STDOUT)
        # 2. sim contre la vraie marque (simreal) + fusion interne
        subprocess.run([BASE_PY, os.path.join(BENCH, "run_simreal.py")] + common,
                       stdout=lg, stderr=subprocess.STDOUT)
        # 3. filet de securite : (re)generer similarity_full.csv avec BASE_PY
        subprocess.run([BASE_PY, os.path.join(BENCH, "combine_similarity.py"),
                        f"-results_dir={scores_dir}"], stdout=lg, stderr=subprocess.STDOUT)

    out = {}
    full = os.path.join(scores_dir, "similarity_full.csv")
    if os.path.exists(full):
        with open(full, newline="") as f:
            for r in csv.DictReader(f):
                out[r["technique"]] = {
                    "phishing": r.get("is_phishing_flagged", ""),
                    "flagged": r.get("is_phishing_flagged", "") == "yes",
                    "pred_brand": r.get("predicted_brand", "") or None,
                    "sim_real": r.get("sim_true_norm", ""),
                    "sim_max": r.get("top_norm", ""),
                    "th": r.get("th", ""),
                    "max_brand": r.get("top_brand", "") or None,
                    "time": r.get("time_seconds", ""),
                }
    for t in techniques:
        out.setdefault(t, {"error": "no_row", "flagged": False})
    return out


def explain(version_dir, domain, tech_to_brand, log=None):
    """Lance les scripts d'explication pour les detecteurs flaggues, CHACUN
    contre la marque qu'il a MATCHEE (celle qui declenche le flag), fournie par
    `tech_to_brand = {technique: marque_matchee}`.

    Retourne un dict par technique avec les zones a perturber + infos."""
    out = {}
    for t, target_brand in tech_to_brand.items():
        if not target_brand or str(target_brand) in ("-", "None", ""):
            out[t] = {"error": "no_matched_brand"}
            continue
        # CSV d'explication dedie : colonne brand = marque matchee du detecteur
        exp_csv = write_input_csv(version_dir, target_brand, domain,
                                  csv_name=f"explain_input_{t}.csv")
        env, cwd, script, extra = EXPLAIN[t]
        out_dir = os.path.join(version_dir, "explain", t)
        cmd = ["conda", "run", "-n", env, "--no-capture-output", "python", script,
               f"-input_csv={exp_csv}", f"-input_folder={version_dir}",
               f"-out_dir={out_dir}"] + extra
        with open(log or os.devnull, "a") as lg:
            subprocess.run(cmd, cwd=cwd, stdout=lg, stderr=subprocess.STDOUT)
        details = os.path.join(out_dir, "screenshot_details.json")
        if os.path.exists(details):
            with open(details) as f:
                dj = json.load(f)
            cells = (dj.get("top_saliency_cells") or dj.get("top_centroid_cells")
                     or dj.get("top_match_density_cells") or [])
            out[t] = {
                "target_brand": target_brand,
                "matched_reference": dj.get("matched_reference"),
                "top_cells": [{"row": c["row"], "col": c["col"], "score": c["score"]}
                              for c in cells[:3]],
                "extra": {k: dj[k] for k in
                          ("prefilter_tokens_overlap", "fake_clusters", "logo_bbox_xyxy")
                          if k in dj},
                "note": dj.get("note", ""),
            }
        else:
            out[t] = {"error": "no_details", "target_brand": target_brand}
    return out


# ---------- mise en forme pour les prompts ----------
def format_scores(scores, only_flagged=True):
    lines = []
    for t, s in scores.items():
        if "error" in s:
            continue
        if only_flagged and not s["flagged"]:
            continue
        tag = "FLAGGED" if s["flagged"] else "ok"
        lines.append(f"- {t}: sim_max={s['sim_max']} (threshold={s['th']}) [{tag}]"
                     + (f", detector sees brand '{s['max_brand']}'"
                        if s.get("max_brand") else ""))
    return "\n".join(lines) if lines else "(none)"


def format_explanations(expl):
    lines = []
    for t, e in expl.items():
        if "error" in e:
            continue
        cells = ", ".join(f"(row {c['row']}, col {c['col']})" for c in e.get("top_cells", []))
        tb = e.get("target_brand", "?")
        line = (f"- {t}: this detector flags the page because it resembles brand "
                f"'{tb}'. The regions driving that resemblance (8x8 grid of the "
                f"compared area, edit these): {cells}.")
        if e.get("matched_reference"):
            line += f" Closest '{tb}' reference: {e['matched_reference']}."
        toks = e.get("extra", {}).get("prefilter_tokens_overlap")
        if toks:
            line += f" Text tokens triggering the match: {toks}."
        lines.append(line)
    return "\n".join(lines) if lines else "(none)"


def flagged_list(scores):
    return [t for t, s in scores.items() if s.get("flagged")]

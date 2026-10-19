"""
Regenerate every table of the paper from the released files and check each cell
against the value printed in the manuscript. No model is queried.

    python analysis/paper_tables.py            # recompute + verify, exit 1 on mismatch
    python analysis/paper_tables.py --no-rq3   # skip Table X (needs scikit-image)

Outputs go to analysis/paper_tables/ (one CSV per table + report.md).

Table   Source files (all relative to the repository root)
-----   --------------------------------------------------------------------------
III     data/runs/run04_realistic_domain/results/*.csv, data/bench_full/labels.csv
IV      data/verdicts_consolidated.csv  (paired brand bootstrap, see Appendix C)
V       code/reproduce_phishpedia/logo_swap_rq1.csv
VI      data/runs/run03_canonical_render/results/*.csv vs. original captures (H)
VII     data/runs/run01_local_domain_historical (S) vs. run02_lookalike_combosquat (B)
VIII    data/timing_historical/*/*_meta.json, data/bench_full/results/*.csv,
        benchmark/model_costs.json
IX      data/runs/run01_local_domain_historical/results/vlm_*.csv,
        benchmark/model_costs.json
X       attack/attack_runs_matrix/*/resistance_matrix.csv + captures
S-I     data/verdicts_consolidated.csv  (no_score accounting, Appendix C)
"""
import argparse
import collections
import csv
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DATA = os.path.join(REPO, "data")
OUT = os.path.join(HERE, "paper_tables")

REF = ["involution", "phishpedia", "phishintention", "visualphishnet", "emd", "phishzoo"]
VLM = ["vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen"]
NAME = {"involution": "Involution", "phishpedia": "Phishpedia",
        "phishintention": "PhishIntention/DynaPhish", "visualphishnet": "VisualPhishNet",
        "emd": "EMD", "phishzoo": "PhishZoo", "vlm_claude": "Claude", "vlm_grok": "Grok",
        "vlm_gpt": "GPT", "vlm_gemini": "Gemini", "vlm_qwen": "Qwen-7B"}
# Detector names used in verdicts_consolidated.csv
CONS = {"involution": "Involution", "phishpedia": "Phishpedia",
        "phishintention": "PhishIntention/DynaPhish", "visualphishnet": "VisualPhishNet",
        "emd": "EMD", "phishzoo": "PhishZoo", "vlm_claude": "VLM-Claude",
        "vlm_grok": "VLM-Grok", "vlm_gpt": "VLM-GPT", "vlm_gemini": "VLM-Gemini",
        "vlm_qwen": "VLM-Qwen-7B"}

# ----------------------------------------------------------- printed values --
# Values as printed in the manuscript. A mismatch is reported, never patched.
PAPER = {
    "III": {  # gen flags, gen strict, real flags, benign flags
        "involution": (89, 89, 222, 21), "phishpedia": (84, 53, 224, 33),
        "phishintention": (23, 23, 191, 0), "visualphishnet": (74, 35, 124, 32),
        "emd": (36, 6, 120, 60), "phishzoo": (86, 1, 208, 153),
        "vlm_claude": (199, 163, 273, 0), "vlm_grok": (198, 156, 270, 0),
        "vlm_gpt": (195, 159, 272, 0), "vlm_gemini": (199, 160, 274, 0),
        "vlm_qwen": (133, 104, 257, 0)},
    "IV": {  # gen flags/92, real flags/163, diff pp, lo, hi
        "involution": (42, 116, -25.5, -39.3, -11.4),
        "phishpedia": (33, 124, -40.2, -54.4, -27.5),
        "phishintention": (8, 112, -60.0, -72.8, -45.4),
        "visualphishnet": (47, 84, -0.4, -17.0, 15.6),
        "emd": (17, 78, -29.4, -42.1, -16.0),
        "phishzoo": (40, 105, -20.9, -37.1, -4.8),
        "vlm_claude": (92, 152, 6.7, 2.0, 12.4), "vlm_grok": (91, 151, 6.3, 2.7, 9.8),
        "vlm_gpt": (88, 155, 0.6, -6.2, 5.4), "vlm_gemini": (92, 154, 5.5, 1.5, 10.3),
        "vlm_qwen": (54, 150, -33.3, -50.1, -17.4)},
    "V": {"n": 114, "swap": 77, "identity": 0, "ci": (55, 79)},
    "VI": {"phishzoo": 30.7, "emd": 4, "visualphishnet": 4, "involution": 1.5,
           "api_vlm_range": (-3.0, 0.5)},
    "VII": {  # flags S, flags B, strict B
        "vlm_claude": (195, 199, 163), "vlm_grok": (196, 198, 156),
        "vlm_gpt": (198, 195, 159), "vlm_gemini": (198, 199, 160),
        "vlm_qwen": (164, 133, 104), "qwen_losses_gains": (36, 5)},
    "VIII": {  # s/page
        "visualphishnet": 0.17, "involution": 1.02, "phishintention": 1.24,
        "phishpedia": 1.42, "phishzoo": 10.89, "emd": 11.24, "vlm_qwen": 14.94},
    "IX": {  # s/page, in tokens, out tokens, USD/1k, output share %
        "vlm_gpt": (1.92, 978.0, 30.8, 2.75, 11.2),
        "vlm_claude": (3.98, 1725.0, 48.8, 5.91, 12.4),
        "vlm_grok": (4.26, 1611.0, 101.8, 3.83, 15.9),
        "vlm_gemini": (13.21, 1588.0, 432.1, 6.31, 68.5)},
    "X": {  # retained losses/eligible, screened losses/eligible
        "Involution": ((27, 116), (27, 98)), "Phishpedia": ((38, 101), (31, 83)),
        "PhishIntention": ((21, 57), (20, 48)), "VisualPhishNet": ((8, 42), (7, 40)),
        "VLM": ((0, 116), (0, 98))},
    "S-I": {"involution": (1, 13), "phishpedia": (1, 13), "phishintention": (153, 94)},
}

CHECKS = []  # (table, item, recomputed, printed, ok)


def check(table, item, got, want, tol=0.0):
    if isinstance(want, (tuple, list)):
        ok = len(got) == len(want) and all(abs(g - w) <= tol for g, w in zip(got, want))
    else:
        ok = abs(got - want) <= tol
    CHECKS.append((table, item, got, want, ok))


# ------------------------------------------------------------------ helpers --
def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def norm(b):
    b = (b or "").strip().lower().replace("&", "and")
    return "".join(c for c in b if c.isalnum())


def brand_ok(true_brand, pred_brand):
    """Strict-attribution rule used for the VLM rows: exact match after
    normalisation, or a predicted name that is a >=6-character prefix of the
    reference name (e.g. 'Alaska USA' for 'Alaska USA Federal Credit Union')."""
    t, p = norm(true_brand), norm(pred_brand)
    return bool(p) and (t == p or t.startswith(p[:6]))


def labels():
    return {r["scr_path"]: r for r in read(os.path.join(DATA, "bench_full", "labels.csv"))}


def subset(lab):
    g = lab["group"]
    return "gen" if g.startswith("ai") else ("real" if g == "real_phish" else "benign")


def write(name, rows):
    if not rows:
        return
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


# ------------------------------------------------------------------ Table III --
def table3(lab):
    res = os.path.join(DATA, "runs", "run04_realistic_domain", "results")
    # Reference-based strict counts use the exact brand string of the adapter
    # output (reference names are drawn from the same target list).
    rows = []
    for d in REF + VLM:
        c = collections.Counter()
        for r in read(os.path.join(res, f"{d}.csv")):
            s = subset(lab[r["scr_path"]])
            if r["is_phishing"] != "1":
                continue
            c[s] += 1
            if s == "gen":
                tb = lab[r["scr_path"]]["brand"]
                ok = brand_ok(tb, r["pred_brand"]) if d in VLM else \
                    (r["pred_brand"] or "").strip().lower() == tb.strip().lower()
                c["strict"] += ok
        got = (c["gen"], c["strict"], c["real"], c["benign"])
        check("III", NAME[d], got, PAPER["III"][d])
        rows.append({"configuration": NAME[d], "gen_flags": c["gen"],
                     "gen_strict": c["strict"], "real_flags": c["real"],
                     "benign_flags": c["benign"],
                     "gen_flag_pct": round(100 * c["gen"] / 199, 1),
                     "real_flag_pct": round(100 * c["real"] / 297, 1),
                     "benign_flag_pct": round(100 * c["benign"] / 200, 1)})
    write("table3_detection.csv", rows)


# ------------------------------------------------------------- Table IV, S-I --
def table4():
    rows = read(os.path.join(DATA, "verdicts_consolidated.csv"))
    assert len(rows) == 5456, len(rows)
    gen_b = {r["brand"] for r in rows if r["subset"] == "ai_generated"}
    real_b = {r["brand"] for r in rows if r["subset"] == "real_world_phishing"}
    shared = sorted(gen_b & real_b)
    # counts[d][brand] = [n_gen, flag_gen, n_real, flag_real]
    counts = {d: {b: [0, 0, 0, 0] for b in shared} for d in CONS.values()}
    noscore = collections.Counter()
    for r in rows:
        if r["status"] == "no_score":
            assert r["is_phishing"] == "0"
            noscore[(r["detector"], r["subset"])] += 1
        if r["brand"] not in counts[r["detector"]]:
            continue
        k = 0 if r["subset"] == "ai_generated" else 2
        counts[r["detector"]][r["brand"]][k] += 1
        counts[r["detector"]][r["brand"]][k + 1] += int(r["is_phishing"])

    rng = np.random.default_rng(20260930)
    idx = rng.integers(0, len(shared), size=(2000, len(shared)))  # shared by all rows
    out = []
    for d in REF + VLM:
        m = np.array([counts[CONS[d]][b] for b in shared], dtype=float)  # (23, 4)
        tot = m.sum(0)
        point = 100 * (tot[1] / tot[0] - tot[3] / tot[2])
        s = m[idx].sum(1)  # (2000, 4)
        boot = 100 * (s[:, 1] / s[:, 0] - s[:, 3] / s[:, 2])
        lo, hi = np.quantile(boot, [0.025, 0.975], method="linear")
        got = (int(tot[1]), int(tot[3]), round(float(point), 1), round(float(lo), 1),
               round(float(hi), 1))
        check("IV", NAME[d], got, PAPER["IV"][d])
        out.append({"configuration": NAME[d], "gen_flags": f"{int(tot[1])}/{int(tot[0])}",
                    "real_flags": f"{int(tot[3])}/{int(tot[2])}", "diff_pp": got[2],
                    "ci_lo_pp": got[3], "ci_hi_pp": got[4]})
    check("IV", "shared brands", len(shared), 23)
    check("IV", "pages (gen, real)",
          (int(sum(counts["Phishpedia"][b][0] for b in shared)),
           int(sum(counts["Phishpedia"][b][2] for b in shared))), (92, 163))
    write("table4_shared_brands.csv", out)

    ns = []
    for d in REF + VLM:
        g, r = noscore[(CONS[d], "ai_generated")], noscore[(CONS[d], "real_world_phishing")]
        if d in PAPER["S-I"]:
            check("S-I", NAME[d], (g, r), PAPER["S-I"][d])
        ns.append({"configuration": NAME[d], "generated": f"{g}/199", "real_world": f"{r}/297"})
    check("S-I", "total no_score", sum(noscore.values()), 275)
    write("tableS1_no_score.csv", ns)


# ------------------------------------------------------------------ Table V --
def table5():
    rows = [r for r in read(os.path.join(REPO, "code", "reproduce_phishpedia",
                                         "logo_swap_rq1.csv")) if r["status"] == "ok"]
    swap = sum(r["swap_is_phish"] == "1" for r in rows)
    ident = sum(r["identity_is_phish"] == "1" for r in rows)
    # Brand-grouped percentile interval on the recovery rate (2,000 draws).
    by = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        by[r["brand"]][0] += 1
        by[r["brand"]][1] += r["swap_is_phish"] == "1"
    m = np.array(list(by.values()), dtype=float)
    idx = np.random.default_rng(20260930).integers(0, len(m), size=(2000, len(m)))
    s = m[idx].sum(1)
    lo, hi = np.quantile(100 * s[:, 1] / s[:, 0], [0.025, 0.975], method="linear")
    check("V", "n / genuine / identity", (len(rows), swap, ident),
          (PAPER["V"]["n"], PAPER["V"]["swap"], PAPER["V"]["identity"]))
    # NumPy draws give 55-80%; the printed 55-79% used Python's random (reanalyze.py).
    check("V", "brand-grouped 95% interval (%)", (round(lo), round(hi)), PAPER["V"]["ci"], tol=1)
    write("table5_logo_intervention.csv", [
        {"intervention": "Identity replacement", "recovered": ident, "not_recovered": len(rows) - ident,
         "ci_lo_pct": "", "ci_hi_pct": ""},
        {"intervention": "Genuine reference logo", "recovered": swap, "not_recovered": len(rows) - swap,
         "ci_lo_pct": round(float(lo), 1), "ci_hi_pct": round(float(hi), 1)}])


# ------------------------------------------------------------------ Table VI --
def table6(lab):
    """Canonical (C) minus original (H) flag rate on the 199 generated pages, at
    the domain used by both renders (ai-generated-site.local)."""
    run03 = os.path.join(DATA, "runs", "run03_canonical_render", "results")
    hist = {d: os.path.join(DATA, "bench_full", "results", f"{d}.csv") for d in REF}
    hist.update({d: os.path.join(DATA, "runs", "run01_local_domain_historical",
                                 "results", f"{d}.csv") for d in VLM})
    gen = {p for p, l in lab.items() if subset(l) == "gen"}
    out = []
    for d in REF + VLM:
        c = [r for r in read(os.path.join(run03, f"{d}.csv"))
             if r["scr_path"].startswith("clone/")]
        h = [r for r in read(hist[d]) if r["scr_path"] in gen]
        rc = 100 * sum(r["is_phishing"] == "1" for r in c) / len(c)
        rh = 100 * sum(r["is_phishing"] == "1" for r in h) / len(h)
        out.append({"configuration": NAME[d], "n_canonical": len(c), "n_original": len(h),
                    "flag_pct_original": round(rh, 1), "flag_pct_canonical": round(rc, 1),
                    "change_pp": round(rc - rh, 1)})
    ch = {r["configuration"]: r["change_pp"] for r in out}
    check("VI", "PhishZoo", ch["PhishZoo"], PAPER["VI"]["phishzoo"], tol=0.05)
    check("VI", "Involution", ch["Involution"], PAPER["VI"]["involution"], tol=0.05)
    check("VI", "EMD (approx.)", ch["EMD"], PAPER["VI"]["emd"], tol=1.0)
    check("VI", "VisualPhishNet (approx.)", ch["VisualPhishNet"], PAPER["VI"]["visualphishnet"], tol=1.0)
    api = [ch[NAME[d]] for d in VLM if d != "vlm_qwen"]
    check("VI", "API VLM range", (min(api), max(api)), PAPER["VI"]["api_vlm_range"], tol=0.05)
    write("table6_canonical_render.csv", out)


# ----------------------------------------------------------------- Table VII --
def table7(lab):
    gen = {p for p, l in lab.items() if subset(l) == "gen"}
    out = []
    for d in VLM:
        s = {r["scr_path"]: r for r in read(os.path.join(
            DATA, "runs", "run01_local_domain_historical", "results", f"{d}.csv"))
             if r["scr_path"] in gen}
        b = {r["scr_path"]: r for r in read(os.path.join(
            DATA, "runs", "run04_realistic_domain", "results", f"{d}.csv"))
             if r["scr_path"] in gen}
        fs = sum(r["is_phishing"] == "1" for r in s.values())
        fb = sum(r["is_phishing"] == "1" for r in b.values())
        sb = sum(r["is_phishing"] == "1" and brand_ok(lab[p]["brand"], r["pred_brand"])
                 for p, r in b.items())
        loss = sum(s[p]["is_phishing"] == "1" and b[p]["is_phishing"] != "1" for p in gen)
        gain = sum(s[p]["is_phishing"] != "1" and b[p]["is_phishing"] == "1" for p in gen)
        check("VII", NAME[d], (fs, fb, sb), PAPER["VII"][d])
        if d == "vlm_qwen":
            check("VII", "Qwen losses/gains", (loss, gain), PAPER["VII"]["qwen_losses_gains"])
        out.append({"configuration": NAME[d], "flags_S": fs, "flags_B": fb,
                    "delta_pp": round(100 * (fb - fs) / 199, 1), "strict_B": sb,
                    "losses": loss, "gains": gain})
    write("table7_domain.csv", out)


# ------------------------------------------------------------- Table VIII, IX --
def table8_9():
    mc = json.load(open(os.path.join(REPO, "benchmark", "model_costs.json")))
    det, price = mc["detectors"], mc["api_pricing_usd_per_million_tokens"]
    # Reference-based times: recorded per-subset runs (199 generated + 297 real
    # + 200 benign). PhishZoo: the single 696-page run in bench_full/results.
    th = os.path.join(DATA, "timing_historical")
    out8 = []
    for d in ["visualphishnet", "involution", "phishintention", "phishpedia", "phishzoo", "emd"]:
        if d == "phishzoo":
            t = sum(float(r["time_seconds"]) for r in
                    read(os.path.join(DATA, "bench_full", "results", "phishzoo.csv")))
        else:
            t = sum(json.load(open(os.path.join(th, s, f"{d}_meta.json")))["inference_time_s"]
                    for s in sorted(os.listdir(th)))
        sp = t / 696
        check("VIII", NAME[d], round(sp, 2), PAPER["VIII"][d], tol=0.005)
        comp = det[d].get("components", {})
        mult = det[d].get("multiplicity", {})
        out8.append({"method": NAME[d], "s_per_page": round(sp, 2),
                     "params_M": round(sum(c["params"] for c in comp.values()) / 1e6, 1) if comp else "",
                     "weights_MB": det[d]["weights_mb"], "cache_MB": det[d]["targetlist_cache_mb"],
                     "multiplicity": json.dumps(mult)})
    q = read(os.path.join(DATA, "runs", "run01_local_domain_historical", "results", "vlm_qwen.csv"))
    sq = sum(float(r["time_seconds"]) for r in q) / 696
    check("VIII", "Qwen-7B", round(sq, 2), PAPER["VIII"]["vlm_qwen"], tol=0.005)
    out8.append({"method": "Qwen-7B", "s_per_page": round(sq, 2),
                 "params_M": round(det["vlm_qwen"]["components"]["qwen2_5_vl"]["params"] / 1e6),
                 "weights_MB": "", "cache_MB": "", "multiplicity": ""})
    write("table8_local_resources.csv", out8)

    out9 = []
    for d in ["vlm_gpt", "vlm_claude", "vlm_grok", "vlm_gemini"]:
        rows = read(os.path.join(DATA, "runs", "run01_local_domain_historical", "results", f"{d}.csv"))
        sp = sum(float(r["time_seconds"]) for r in rows) / 696
        tin, tout = det[d]["prompt_tokens_per_site"], det[d]["completion_tokens_per_site"]
        p = price[det[d]["model"]]
        cin, cout = tin * p["prompt"] / 1000, tout * p["completion"] / 1000
        got = (round(sp, 2), tin, tout, round(cin + cout, 2), round(100 * cout / (cin + cout), 1))
        check("IX", NAME[d], got, PAPER["IX"][d], tol=0.005)
        out9.append({"vlm": NAME[d], "s_per_page": got[0], "input_tokens": tin,
                     "output_tokens": tout, "usd_per_1k": got[3], "output_share_pct": got[4]})
    write("table9_api_cost.csv", out9)


# ------------------------------------------------------------------ Table X --
def table10():
    sys.path.insert(0, HERE)
    import reanalyze  # same visibility screen and outcome coding as the archive
    vis = reanalyze.load_visibility()
    pooled = collections.defaultdict(lambda: [0, 0, 0, 0])
    mdir = os.path.join(REPO, "attack", "attack_runs_matrix")
    for site in sorted(os.listdir(mdir)):
        f = os.path.join(mdir, site, "resistance_matrix.csv")
        if not os.path.exists(f):
            continue
        for cell in read(f):
            visible = vis.get((site, cell["attack_id"]))
            for d, v in cell.items():
                if d in ("attack_id", "attack_name", "fidelity", "applied") or v == ".":
                    continue
                a = pooled[d]
                a[0] += 1
                a[1] += v in ("E", "B")  # E = flag lost, B = wrong brand
                if visible:
                    a[2] += 1
                    a[3] += v in ("E", "B")
    out = []
    for d, (n, lost, vn, vlost) in pooled.items():
        key = "VLM" if d.startswith("VLM") else d
        if key in PAPER["X"]:
            check("X", d, (lost, n, vlost, vn), sum(PAPER["X"][key], ()))
        out.append({"method": d, "retained_losses": lost, "retained_eligible": n,
                    "screened_losses": vlost, "screened_eligible": vn})
    check("X", "retained variants", len(vis), 116)
    check("X", "screened variants", sum(vis.values()), 98)
    write("table10_transformations.csv", out)


# --------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-rq3", action="store_true", help="skip Table X")
    args = ap.parse_args()
    lab = labels()
    assert len(lab) == 696
    table3(lab)
    table4()
    table5()
    table6(lab)
    table7(lab)
    table8_9()
    if not args.no_rq3:
        table10()

    os.makedirs(OUT, exist_ok=True)
    lines = ["# Paper tables: recomputed vs. printed\n",
             "| Table | Item | Recomputed | Printed | |", "|---|---|---|---|---|"]
    for t, item, got, want, ok in CHECKS:
        lines.append(f"| {t} | {item} | {got} | {want} | {'ok' if ok else 'MISMATCH'} |")
    open(os.path.join(OUT, "report.md"), "w").write("\n".join(lines) + "\n")
    bad = [c for c in CHECKS if not c[4]]
    for t, item, got, want, ok in CHECKS:
        print(f"{'ok  ' if ok else 'FAIL'} Table {t:<5} {item:<32} {got}  (paper: {want})")
    print(f"\n{len(CHECKS) - len(bad)}/{len(CHECKS)} checks match the manuscript; "
          f"CSVs and report.md in {os.path.relpath(OUT, REPO)}/")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

"""Re-judge every attacked version with an INDEPENDENT judge (GPT-4o) and store
record['fidelity_gpt'], so the RQ3 robustness conclusion can be recomputed under
a different gate and shown to be judge-invariant (reviewer revision 2)."""
import os, sys, json, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generators import judge_fidelity

HERE = os.path.dirname(os.path.abspath(__file__))
for m in sorted(glob.glob(os.path.join(HERE, "attack_runs_matrix", "*", "manifest.json"))):
    site = os.path.basename(os.path.dirname(m))
    d = json.load(open(m))
    n = 0
    for r in d["records"]:
        if r["id"] == "_control" or r.get("fidelity") is None:
            continue
        if "fidelity_gpt" in r:
            continue
        png = os.path.join(HERE, "attack_runs_matrix", site, r["id"], "site.png")
        if not os.path.exists(png):
            continue
        try:
            r["fidelity_gpt"] = round(judge_fidelity(png, d["brand"],
                                      model="openai/gpt-4o", max_tokens=2000), 3)
        except Exception as e:
            r["fidelity_gpt"] = None
        n += 1
    json.dump(d, open(m, "w"), indent=2)
    print(f"{site}: {n} versions re-jugees (GPT-4o)", flush=True)
print("REGATE_GPT_DONE")

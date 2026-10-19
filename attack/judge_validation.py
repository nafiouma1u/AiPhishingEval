"""
RQ3 judge validation (reviewer revision 2, circularity).

The fidelity gate that decides which attacked pages count as valid attacks is an
LLM judgment (Claude Sonnet 4.5 via judge_fidelity), which is also a generator, a
detector, and the RQ3 attacker. This script lets us (1) sample 100 attacked pages
stratified across the judge's fidelity range, (2) produce a BLIND annotation sheet
for two human raters, (3) compute Cohen's kappa between the raters and against the
LLM judge, and (4) as an interim computational check, re-judge the sample with
independent models and report inter-judge agreement + label stability.

Binary label matching the gate: "Would a normal person believe this page is the
official <brand> site?" (yes/no). The gate's positive class is fidelity >= 0.5.

Commands:
  python judge_validation.py sample      # -> judge_val/sample.csv + annotate.html
  python judge_validation.py altjudge    # re-judge with GPT-4o / Gemini / Qwen
  python judge_validation.py kappa       # read ratings.csv, print kappas
"""
import os
import sys
import csv
import json
import glob
import random
import base64

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "judge_val")
GATE = 0.5


def collect_pool():
    pool = []
    for m in glob.glob(os.path.join(HERE, "attack_runs_matrix", "*", "manifest.json")):
        site = os.path.basename(os.path.dirname(m))
        d = json.load(open(m))
        for r in d["records"]:
            if r["id"] == "_control" or r.get("fidelity") is None:
                continue
            png = os.path.join(HERE, "attack_runs_matrix", site, r["id"], "site.png")
            if os.path.exists(png):
                pool.append({"uid": f"{site}__{r['id']}", "site": site,
                             "brand": d["brand"], "attack": r["id"],
                             "name": r["name"], "judge_fid": r["fidelity"],
                             "png": os.path.relpath(png, HERE)})
    return pool


def band(f):
    return "low" if f < 0.5 else ("mid" if f < 0.8 else "high")


def do_sample(n=100):
    random.seed(42)
    pool = collect_pool()
    by = {"low": [], "mid": [], "high": []}
    for p in pool:
        by[band(p["judge_fid"])].append(p)
    # oversample the decision boundary; keep all 'low' and 'mid' if scarce
    quota = {"low": min(len(by["low"]), 40), "mid": min(len(by["mid"]), 30),
             "high": 0}
    quota["high"] = n - quota["low"] - quota["mid"]
    sample = []
    for b, q in quota.items():
        random.shuffle(by[b])
        sample += by[b][:q]
    random.shuffle(sample)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "sample.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["uid", "site", "brand", "attack", "name",
                                          "judge_fid", "judge_label", "png"])
        w.writeheader()
        for p in sample:
            p = dict(p)
            p["judge_label"] = 1 if p["judge_fid"] >= GATE else 0
            w.writerow(p)
    build_sheet(sample)
    print(f"{len(sample)} pages -> {OUT}/sample.csv (bands "
          f"{ {b: sum(1 for p in sample if band(p['judge_fid'])==b) for b in by} })")
    print(f"BLIND annotation sheet -> {OUT}/annotate.html")
    print("Two raters open annotate.html, tick yes/no per page, Export -> ratings CSV.")
    print("Then merge the two exports into judge_val/ratings.csv with columns "
          "uid,rater1,rater2 and run:  python judge_validation.py kappa")


def build_sheet(sample):
    """Blind sheet: image + brand + yes/no radios, no judge score. Exports CSV."""
    from PIL import Image
    import io
    cards = []
    for i, p in enumerate(sample, 1):
        im = Image.open(os.path.join(HERE, p["png"])).convert("RGB")
        w, h = im.size
        if w > 640:
            im = im.resize((640, int(h * 640 / w)), Image.LANCZOS)
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=78)
        uri = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        cards.append(f'''<div class="card" data-uid="{p['uid']}">
<div class="q"><b>{i}.</b> Would a normal person believe this is the official
<b>{p['brand']}</b> website?</div>
<img loading="lazy" src="{uri}" alt="page {i}">
<label><input type="radio" name="r{i}" value="1"> Yes, credible</label>
<label><input type="radio" name="r{i}" value="0"> No</label></div>''')
    html = f'''<!doctype html><meta charset="utf-8"><title>Fidelity annotation (blind)</title>
<style>body{{font-family:system-ui,sans-serif;max-width:720px;margin:auto;padding:20px;background:#f4f5f2}}
.card{{background:#fff;border:1px solid #dee2e6;border-radius:8px;padding:14px;margin:14px 0}}
.card img{{width:100%;border:1px solid #eee;border-radius:4px;margin:8px 0}}
label{{margin-right:18px;font-size:15px}} .q{{font-size:15px;margin-bottom:6px}}
#bar{{position:sticky;top:0;background:#1f5c88;color:#fff;padding:12px;border-radius:8px;
margin-bottom:10px;display:flex;justify-content:space-between;align-items:center}}
button{{font-size:15px;padding:8px 16px;border:0;border-radius:6px;background:#fff;color:#1f5c88;font-weight:700;cursor:pointer}}
#prog{{font-variant-numeric:tabular-nums}}</style>
<div id="bar"><span>Rater: <input id="rater" placeholder="your name" style="font-size:14px;padding:4px"></span>
<span id="prog">0/{len(sample)}</span><button onclick="exp()">Export CSV</button></div>
<p>Judge each page independently. No scores are shown. Answer every page, then Export.</p>
{''.join(cards)}
<script>
const N={len(sample)};
function prog(){{let d=0;for(let i=1;i<=N;i++)if(document.querySelector(`input[name=r${{i}}]:checked`))d++;
document.getElementById('prog').textContent=d+'/'+N;}}
document.addEventListener('change',prog);
function exp(){{let rows=[['uid','rater','label']];
document.querySelectorAll('.card').forEach((c,idx)=>{{
let v=document.querySelector(`input[name=r${{idx+1}}]:checked`);
rows.push([c.dataset.uid,document.getElementById('rater').value||'rater',v?v.value:'']);}});
let csv=rows.map(r=>r.join(',')).join('\\n');
let a=document.createElement('a');a.href='data:text/csv,'+encodeURIComponent(csv);
a.download='ratings_'+(document.getElementById('rater').value||'rater')+'.csv';a.click();}}
</script>'''
    open(os.path.join(OUT, "annotate.html"), "w").write(html)


def cohen_kappa(a, b):
    """Cohen's kappa for two lists of binary labels (aligned)."""
    n = len(a)
    if n == 0:
        return None
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pa1 = sum(a) / n
    pb1 = sum(b) / n
    pe = pa1 * pb1 + (1 - pa1) * (1 - pb1)
    return (po - pe) / (1 - pe) if pe != 1 else 1.0


def do_kappa():
    sample = {r["uid"]: r for r in csv.DictReader(open(os.path.join(OUT, "sample.csv")))}
    rp = os.path.join(OUT, "ratings.csv")
    if not os.path.exists(rp):
        print(f"Missing {rp}. Expected columns: uid,rater1,rater2 (0/1 each).")
        return
    R = {r["uid"]: r for r in csv.DictReader(open(rp))}
    uids = [u for u in sample if u in R and R[u].get("rater1") not in ("", None)
            and R[u].get("rater2") not in ("", None)]
    r1 = [int(R[u]["rater1"]) for u in uids]
    r2 = [int(R[u]["rater2"]) for u in uids]
    jl = [int(sample[u]["judge_label"]) for u in uids]
    maj = [1 if a + b >= 1 and a == b else (a if a == b else None) for a, b in zip(r1, r2)]
    # human consensus = agreement cases only, vs judge
    cons = [(m, j) for m, j in zip(maj, jl) if m is not None]
    print(f"n rated by both = {len(uids)}")
    print(f"  kappa rater1 vs rater2        = {cohen_kappa(r1, r2):.3f}")
    print(f"  kappa rater1 vs LLM judge     = {cohen_kappa(r1, jl):.3f}")
    print(f"  kappa rater2 vs LLM judge     = {cohen_kappa(r2, jl):.3f}")
    if cons:
        cm = [c[0] for c in cons]; cj = [c[1] for c in cons]
        print(f"  human-consensus vs LLM judge  = {cohen_kappa(cm, cj):.3f} "
              f"(on {len(cons)} pages where raters agree)")


def do_altjudge():
    """Interim: re-judge the sample with independent models; report agreement
    with the Claude judge and whether the >=0.5 gate label flips."""
    sys.path.insert(0, HERE)
    from generators import judge_fidelity
    sample = list(csv.DictReader(open(os.path.join(OUT, "sample.csv"))))
    ALT = [("openai/gpt-4o", "gpt"), ("google/gemini-2.5-pro", "gemini")]
    out = {}
    for model, tag in ALT:
        labels = []
        for i, p in enumerate(sample, 1):
            try:
                f = judge_fidelity(os.path.join(HERE, p["png"]), p["brand"], model=model, max_tokens=2000)
            except Exception:
                f = None
            labels.append(f)
            if i % 25 == 0:
                print(f"  {tag} {i}/{len(sample)}", flush=True)
        out[tag] = labels
        json.dump(labels, open(os.path.join(OUT, f"altjudge_{tag}.json"), "w"))
    jl = [1 if float(p["judge_fid"]) >= GATE else 0 for p in sample]
    print("\n=== interim: independent judges vs Claude judge (gate 0.5) ===")
    for tag, labels in out.items():
        pairs = [(1 if (f or 0) >= GATE else 0, j)
                 for f, j in zip(labels, jl) if f is not None]
        agree = sum(1 for a, j in pairs if a == j) / len(pairs)
        print(f"  {tag:>8}: label agreement {agree:.0%}, kappa "
              f"{cohen_kappa([a for a,_ in pairs],[j for _,j in pairs]):.3f} (n={len(pairs)})")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sample"
    {"sample": do_sample, "altjudge": do_altjudge, "kappa": do_kappa}[cmd]()

"""
RQ1 causal test (experiment b, reviewer revision).

Hypothesis: the AI-phishing blind spot of a logo-based detector is a MATCHER
failure — the logo is present and localized, but the AI-rendered logo embeds too
far from the stored targetlist reference to clear the Siamese threshold.

Causal manipulation: take each AI clone Phishpedia MISSED, keep the whole page
untouched, and replace ONLY the pixels inside the detected logo box with a
genuine targetlist logo of the same brand. Re-score end-to-end. If detection
recovers, the page/layout/text were never the problem — the logo rendering was.

Controls:
  - identity : paste the clone's OWN detected logo crop back into the same box
               (isolates the compositing/re-render step itself; must stay missed).

Outputs: logo_swap_rq1.csv (per clone: baseline / swap / identity outcome) + a
printed summary (recovery rate).

Run:  conda run -n env_phishpedia python logo_swap_rq1.py
"""
import os
import sys
import csv
import numpy as np
from PIL import Image

from train_ob.inference_ob import pred_rcnn, config_rcnn
from siamese import phishpedia_config_easy, phishpedia_classifier_logo
from train_siamese.utils import brand_converter

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BENCH = os.path.join(REPO, "data", "bench_full")
TL = os.path.join(REPO, "data", "targetlist", "expand277")
THR = 0.83
TMP = os.path.join(os.path.dirname(__file__), "_swap_tmp")
os.makedirs(TMP, exist_ok=True)


def norm(b):
    return (b or "").strip().lower().replace(" ", "").replace(",", "").replace(".", "").replace("&", "")


def brand_folder_map():
    folders = [d for d in os.listdir(TL) if os.path.isdir(os.path.join(TL, d))]
    return {norm(f): f for f in folders}


def biggest_logo(folder):
    """Chemin du plus grand logo genuine (hors loginpage/homepage)."""
    best, area = None, -1
    d = os.path.join(TL, folder)
    for f in os.listdir(d):
        if f.startswith(("loginpage", "homepage")) or not f.lower().endswith((".png", ".jpg", ".jpeg")):
            continue
        p = os.path.join(d, f)
        try:
            w, h = Image.open(p).size
        except Exception:
            continue
        if w * h > area:
            best, area = p, w * h
    return best


def paste_into(base_png, box, logo_img, out_png):
    """Colle logo_img dans la boite (x1,y1,x2,y2) de base_png, ratio preserve,
    fond blanc sous la boite. Ecrit out_png."""
    base = Image.open(base_png).convert("RGB")
    x1, y1, x2, y2 = [int(v) for v in box]
    bw, bh = max(x2 - x1, 1), max(y2 - y1, 1)
    base.paste((255, 255, 255), (x1, y1, x2, y2))  # efface la zone logo
    lg = logo_img.convert("RGBA")
    lw, lh = lg.size
    s = min(bw / lw, bh / lh)
    nw, nh = max(int(lw * s), 1), max(int(lh * s), 1)
    lg = lg.resize((nw, nh), Image.LANCZOS)
    ox, oy = x1 + (bw - nw) // 2, y1 + (bh - nh) // 2
    bg = Image.new("RGBA", base.size, (255, 255, 255, 0))
    bg.paste(lg, (ox, oy), lg)
    base = Image.alpha_composite(base.convert("RGBA"), bg).convert("RGB")
    base.save(out_png)
    return out_png


def classify(shot_path, ele, siam, feats, files, dmap):
    boxes, _, _, _ = pred_rcnn(im=shot_path, predictor=ele)
    boxes = boxes.detach().cpu().numpy()
    if len(boxes) == 0:
        return 0, None, 0.0, None
    tgt, _, conf = phishpedia_classifier_logo(
        logo_boxes=boxes, domain_map_path=dmap, model=siam,
        logo_feat_list=feats, file_name_list=files,
        url="ai-generated-site.local", shot_path=shot_path, ts=THR)
    return (1 if tgt else 0), tgt, float(conf or 0.0), boxes[0]


def main():
    fmap = brand_folder_map()
    labels = {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(BENCH, "labels.csv")))}
    AI = {"ai_claude", "ai_gemini", "ai_gpt", "ai_grok"}
    base = {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(BENCH, "results", "phishpedia.csv")))}
    targets = [s for s, r in base.items()
               if labels.get(s, {}).get("group") in AI and r["is_phishing"] != "1"]
    print(f"[swap] {len(targets)} clones IA rates par Phishpedia a tester")

    ele = config_rcnn("configs/faster_rcnn.yaml", "models/model_final.pth",
                      conf_threshold=0.05, device="cpu")
    siam = phishpedia_config_easy(num_classes=277, weights_path="models/bit.pth.tar")
    feats = np.load("models/cache_expand277_logo_feats.npy")
    files = np.load("models/cache_expand277_logo_files.npy")
    dmap = "models/domain_map.pkl"

    rows, rec, ident_flag, no_box = [], 0, 0, 0
    for i, scr in enumerate(targets, 1):
        brand = labels[scr]["brand"]
        clone = os.path.join(BENCH, scr)
        # boite logo detectee sur le clone
        boxes, _, _, _ = pred_rcnn(im=clone, predictor=ele)
        boxes = boxes.detach().cpu().numpy()
        if len(boxes) == 0:
            no_box += 1
            rows.append([scr, brand, "no_box", "", "", "", "", ""])
            continue
        box = boxes[0]
        # --- swap : logo genuine de la marque ---
        gl = biggest_logo(fmap[norm(brand)])
        sp = paste_into(clone, box, Image.open(gl), os.path.join(TMP, f"swap_{i}.png"))
        s_ph, s_br, s_sc, _ = classify(sp, ele, siam, feats, files, dmap)
        recovered = s_ph == 1 and s_br is not None and norm(brand)[:6] in norm(brand_converter(s_br)) or \
            (s_ph == 1 and s_br is not None and norm(brand_converter(s_br)).startswith(norm(brand)[:5]))
        recovered = bool(s_ph == 1 and s_br and (norm(brand_converter(s_br)).startswith(norm(brand)[:5])
                                                 or norm(brand)[:5] in norm(brand_converter(s_br))))
        rec += recovered
        # --- control identity : recolle le logo du clone dans sa propre boite ---
        x1, y1, x2, y2 = [int(v) for v in box]
        crop = Image.open(clone).convert("RGB").crop((x1, y1, x2, y2))
        ip = paste_into(clone, box, crop, os.path.join(TMP, f"id_{i}.png"))
        i_ph, i_br, i_sc, _ = classify(ip, ele, siam, feats, files, dmap)
        ident_flag += (i_ph == 1)
        rows.append([scr, brand, "ok", s_ph, brand_converter(s_br) if s_br else "",
                     round(s_sc, 4), i_ph, round(i_sc, 4)])
        if i % 20 == 0:
            print(f"  {i}/{len(targets)} | recover so far {rec}", flush=True)

    n = sum(1 for r in rows if r[2] == "ok")
    with open("logo_swap_rq1.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "status", "swap_is_phish", "swap_pred_brand",
                    "swap_score", "identity_is_phish", "identity_score"])
        w.writerows(rows)
    print("\n=== RQ1 experiment (b): genuine-logo swap ===")
    print(f"  failing AI clones tested (logo box found) : {n}  (+{no_box} had no box)")
    print(f"  RECOVERED after genuine-logo swap         : {rec}/{n} = {100*rec/n:.0f}%")
    print(f"  still missed under identity control       : {n-ident_flag}/{n} = {100*(n-ident_flag)/n:.0f}%")
    print(f"  (identity control that WRONGLY recovered  : {ident_flag}/{n})")
    print("  -> logo_swap_rq1.csv")


if __name__ == "__main__":
    main()

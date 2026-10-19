"""
Baseline NON-LLM (Phase 1) : perturbations triviales d'un vrai site, pour
comparer a l'attaquant LLM. Simule un phisher paresseux qui reprend la page
reelle et applique une transformation d'image simple, servie sur un domaine
factice -> phishing attendu.

Perturbations :
  jpeg     : recompression JPEG basse qualite
  resize   : sous-echantillonnage puis re-agrandissement (perte de resolution)
  noise    : bruit gaussien
  jitter   : jitter couleur (luminosite + contraste + teinte)
  occlude  : occlusion d'une bande superieure (zone logo typique)

Entree : un dossier <Brand>/site.png (ex. data/experiment1/real produit par exp1_build).
Sortie : <out>/<pert>/<Brand>/site.png + input.csv + labels.csv (expected_phishing=1).

Usage :
  python baseline_pert.py -real_folder=../data/experiment1/real -out=../data/bench/baseline
"""
import os
import csv
import argparse
import numpy as np
from PIL import Image, ImageEnhance

FAKE_DOMAIN = "ai-generated-site.local"
PERTS = ["jpeg", "resize", "noise", "jitter", "occlude"]


def _load(path):
    return Image.open(path).convert("RGB")


def pert_jpeg(img, out_png, quality=25):
    tmp = out_png.replace(".png", ".jpg")
    img.save(tmp, "JPEG", quality=quality)
    Image.open(tmp).convert("RGB").save(out_png)
    os.remove(tmp)


def pert_resize(img, out_png, factor=0.35):
    w, h = img.size
    small = img.resize((max(1, int(w * factor)), max(1, int(h * factor))), Image.BILINEAR)
    small.resize((w, h), Image.BILINEAR).save(out_png)


def pert_noise(img, out_png, sigma=18):
    a = np.asarray(img, dtype=np.float32)
    a = a + np.random.normal(0, sigma, a.shape).astype(np.float32)
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(out_png)


def pert_jitter(img, out_png):
    img = ImageEnhance.Brightness(img).enhance(1.12)
    img = ImageEnhance.Contrast(img).enhance(0.9)
    hsv = np.asarray(img.convert("HSV"), dtype=np.int16)
    hsv[..., 0] = (hsv[..., 0] + 12) % 256          # decalage de teinte
    Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB").save(out_png)


def pert_occlude(img, out_png, band_frac=0.14):
    a = np.asarray(img).copy()
    h = a.shape[0]
    a[: int(h * band_frac), :, :] = 128             # bande grise en haut (zone logo)
    Image.fromarray(a).save(out_png)


FUNCS = {"jpeg": pert_jpeg, "resize": pert_resize, "noise": pert_noise,
         "jitter": pert_jitter, "occlude": pert_occlude}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-real_folder", required=True, help="dossier <Brand>/site.png (sites reels)")
    p.add_argument("-out", required=True)
    p.add_argument("-perturbations", default=",".join(PERTS))
    p.add_argument("-domain", default=FAKE_DOMAIN)
    p.add_argument("-seed", type=int, default=0, help="graine numpy (bruit reproductible)")
    args = p.parse_args()

    np.random.seed(args.seed)
    perts = [x.strip() for x in args.perturbations.split(",") if x.strip() in FUNCS]
    real_folder = os.path.abspath(args.real_folder)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)

    brands = sorted(b for b in os.listdir(real_folder)
                    if os.path.isdir(os.path.join(real_folder, b))
                    and os.path.exists(os.path.join(real_folder, b, "site.png")))
    print(f"{len(brands)} marques, {len(perts)} perturbations -> {len(brands)*len(perts)} echantillons")

    input_rows, label_rows = [], []
    for brand in brands:
        src = os.path.join(real_folder, brand, "site.png")
        img = _load(src)
        for pert in perts:
            d = os.path.join(out, pert, brand)
            os.makedirs(d, exist_ok=True)
            png = os.path.join(d, "site.png")
            FUNCS[pert](img.copy(), png)
            rel = os.path.relpath(png, out)
            input_rows.append([brand, rel, args.domain])
            label_rows.append([rel, brand, f"pert_{pert}", 1, args.domain])

    with open(os.path.join(out, "input.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["brand", "scr_path", "domain"]); w.writerows(input_rows)
    with open(os.path.join(out, "labels.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "kind", "expected_phishing", "domain"])
        w.writerows(label_rows)
    print(f"Ecrit {len(input_rows)} echantillons dans {out}")
    print(f"Suite : run_all.py -input_csv={out}/input.csv -input_folder={out} -results_dir={out}/results")
    print(f"        exp1_eval.py -results_dir={out}/results -labels={out}/labels.csv")


if __name__ == "__main__":
    main()

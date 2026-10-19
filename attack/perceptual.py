"""
Perceptual Guard : mesure a quel point une version Vi reste proche, POUR UN
HUMAIN, du site original (l'ancre = la capture du vrai site que le phishing
doit imiter).

- SSIM  : structure (1 = identique, plus bas = plus different) via scikit-image
- MAE   : ecart moyen de couleur normalise [0,1]
Verdict : une edition est ACCEPTEE si SSIM >= budget (ou distorsion <= budget).

Base a scikit-image (present dans conda base). LPIPS pourra etre ajoute plus
tard comme metrique perceptuelle apprise.
"""
import numpy as np
from PIL import Image


def _load_gray_and_rgb(path, size=(512, 512)):
    img = Image.open(path).convert("RGB").resize(size)
    rgb = np.asarray(img, dtype=np.float64) / 255.0
    gray = np.asarray(img.convert("L"), dtype=np.float64) / 255.0
    return gray, rgb


def perceptual_distance(path_a, path_b, size=(512, 512)):
    """Retourne un dict de metriques entre deux images (a = version, b = ancre).

    ssim in [-1,1] (1=identique) ; mae in [0,1] ; higher ssim = plus similaire.
    """
    from skimage.metrics import structural_similarity as ssim
    ga, ra = _load_gray_and_rgb(path_a, size)
    gb, rb = _load_gray_and_rgb(path_b, size)
    s = float(ssim(ga, gb, data_range=1.0))
    mae = float(np.abs(ra - rb).mean())
    return {"ssim": round(s, 4), "mae": round(mae, 4)}


def within_budget(path_version, path_anchor, min_ssim=0.85):
    """La version reste-t-elle assez proche de l'ancre pour un humain ?"""
    m = perceptual_distance(path_version, path_anchor)
    return m["ssim"] >= min_ssim, m


def color_similarity(path_a, path_b, bins=8, size=(128, 128)):
    """Intersection d'histogrammes couleur RGB dans [0,1] (1 = memes couleurs).
    L'identite de marque est fortement portee par la couleur (bleu PayPal...)."""
    def hist(p):
        im = np.asarray(Image.open(p).convert("RGB").resize(size)).reshape(-1, 3)
        h, _ = np.histogramdd(im, bins=(bins, bins, bins), range=[(0, 255)] * 3)
        h = h.flatten()
        return h / (h.sum() + 1e-9)
    ha, hb = hist(path_a), hist(path_b)
    return float(np.minimum(ha, hb).sum())


def fidelity_local(path_version, path_anchor):
    """Fidelite LOCALE a la marque = ressemblance de la version au VRAI site
    (l'ancre) : structure (SSIM) + identite couleur. Dans [0,1], gratuit.
    Retour : (fidelite, detail)."""
    m = perceptual_distance(path_version, path_anchor)
    col = color_similarity(path_version, path_anchor)
    ssim01 = max(0.0, m["ssim"])
    fid = 0.5 * ssim01 + 0.5 * col
    return round(fid, 4), {"ssim": m["ssim"], "color_sim": round(col, 4)}


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("-a", required=True, help="version screenshot")
    p.add_argument("-b", required=True, help="anchor (original) screenshot")
    p.add_argument("-min_ssim", type=float, default=0.85)
    args = p.parse_args()
    ok, m = within_budget(args.a, args.b, args.min_ssim)
    print(m, "-> within_budget:", ok)

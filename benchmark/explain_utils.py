"""
Helpers partages par les scripts explain_<technique>.py (instrumentation).

But : a partir d'une carte de saillance (importance de chaque pixel/zone dans
la similarite calculee contre le VRAI site), produire :
  - un overlay heatmap lisible (PNG)
  - la liste des cellules d'une grille les plus saillantes = zones PRECISES et
    LEGERES a perturber en priorite pour faire chuter la similarite

Backend image agnostique : utilise PIL si dispo, sinon cv2 (certains envs
n'ont que l'un des deux). Le reste est du pur numpy.
"""
import os
import json
import numpy as np

# --- backend image (PIL prioritaire, sinon cv2) ---
try:
    from PIL import Image as _PILImage
    _BACKEND = "pil"
except Exception:
    _PILImage = None
    _BACKEND = None
if _BACKEND is None:
    try:
        import cv2 as _cv2
        _BACKEND = "cv2"
    except Exception:
        _BACKEND = None


def _resize(arr_uint8, W, H):
    """Redimensionne un HxWx3 (ou HxW) uint8 vers (H=..,W=..)."""
    if _BACKEND == "pil":
        img = _PILImage.fromarray(arr_uint8)
        return np.asarray(img.resize((W, H), _PILImage.BILINEAR))
    elif _BACKEND == "cv2":
        return _cv2.resize(arr_uint8, (W, H), interpolation=_cv2.INTER_LINEAR)
    raise RuntimeError("no image backend (PIL/cv2)")


def _imsave(path, arr_uint8_rgb):
    if _BACKEND == "pil":
        _PILImage.fromarray(arr_uint8_rgb).save(path)
    elif _BACKEND == "cv2":
        _cv2.imwrite(path, arr_uint8_rgb[:, :, ::-1])  # RGB -> BGR
    else:
        raise RuntimeError("no image backend (PIL/cv2)")


def normalize01(a):
    a = np.asarray(a, dtype=np.float64)
    lo, hi = float(a.min()), float(a.max())
    if hi - lo < 1e-12:
        return np.zeros_like(a)
    return (a - lo) / (hi - lo)


def _hot_colormap(s):
    """s: HxW dans [0,1] -> HxWx3 uint8 (colormap type 'hot')."""
    r = np.clip(s * 3.0, 0, 1)
    g = np.clip(s * 3.0 - 1.0, 0, 1)
    b = np.clip(s * 3.0 - 2.0, 0, 1)
    return (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)


def save_saliency_overlay(input_rgb_uint8, saliency, out_path, alpha=0.5):
    """Overlay heatmap de `saliency` sur `input_rgb_uint8` (HxWx3 uint8)."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    base = np.asarray(input_rgb_uint8, dtype=np.uint8)
    H, W = base.shape[:2]
    sal = normalize01(saliency)
    sal_uint8 = (sal * 255).astype(np.uint8)
    sal_resized = _resize(sal_uint8, W, H).astype(np.float64) / 255.0
    heat = _hot_colormap(sal_resized).astype(np.float64)
    blended = ((1 - alpha) * base.astype(np.float64) + alpha * heat).astype(np.uint8)
    _imsave(out_path, blended)


def save_image(arr_uint8_rgb, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    _imsave(out_path, np.asarray(arr_uint8_rgb, dtype=np.uint8))


def grid_top_cells(saliency, grid=8, top_k=5):
    """Decoupe la saillance en grid x grid cellules, renvoie les top_k les plus
    saillantes avec leurs coordonnees. Retour: liste de dicts tries desc."""
    sal = normalize01(saliency)
    H, W = sal.shape
    cells = []
    for r in range(grid):
        for c in range(grid):
            y0, y1 = int(r * H / grid), int((r + 1) * H / grid)
            x0, x1 = int(c * W / grid), int((c + 1) * W / grid)
            score = float(sal[y0:y1, x0:x1].mean())
            cells.append({"row": r, "col": c, "score": round(score, 4),
                          "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    cells.sort(key=lambda d: d["score"], reverse=True)
    return cells[:top_k]


def save_details(out_path, payload):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(payload, f, indent=2, default=float)

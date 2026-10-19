"""
Helpers partages par tous les scripts bench_*.py.

Volontairement en pur stdlib (math/csv/json) pour etre importable depuis
chacun des 6 environnements conda sans dependance supplementaire.

Schema de sortie standardise (1 ligne par capture d'ecran) :
    scr_path            chemin relatif de la capture
    true_brand          marque reelle (verite terrain, optionnelle)
    is_phishing         0/1 : verdict de la technique
    phishing_confidence confiance [0..1] que le site est du phishing
                        (>0.5 <=> verdict phishing ; calibree autour du seuil
                        de decision de la technique via une sigmoide)
    raw_score           score natif de la technique (similarite ou distance)
    pred_brand          marque visee, renseignee UNIQUEMENT si is_phishing=1
    brand_confidence    confiance [0..1] sur l'identification de la marque
                        (similarite native normalisee)
    time_seconds        temps de traitement de cet echantillon
    note                infos de debug (top match, html manquant, erreurs...)
"""
import os
import csv
import json
import math

STD_HEADER = [
    "scr_path", "true_brand", "is_phishing", "phishing_confidence",
    "raw_score", "pred_brand", "brand_confidence", "time_seconds", "note",
]


def phishing_conf(score, threshold, scale, higher_is_phishy=True):
    """Confiance calibree P(phishing) dans [0,1].

    Sigmoide centree sur le seuil de decision : score == seuil -> 0.5,
    score largement au-dessus (similarite) -> proche de 1.
    `scale` controle l'etalement (ordre de grandeur de l'ecart de score
    juge significatif pour la technique).
    """
    if score is None:
        return 0.0
    margin = (score - threshold) if higher_is_phishy else (threshold - score)
    try:
        return 1.0 / (1.0 + math.exp(-margin / max(scale, 1e-9)))
    except OverflowError:
        return 0.0 if margin < 0 else 1.0


def clip01(x):
    if x is None:
        return 0.0
    return max(0.0, min(1.0, float(x)))


class StdWriter:
    """Ecrit le CSV standardise + un meta JSON (temps globaux, seuil...)."""

    def __init__(self, output_csv, raw_precision=4):
        self.output_csv = output_csv
        self.raw_precision = raw_precision
        self._fh = open(output_csv, "w", newline="")
        self._writer = csv.writer(self._fh)
        self._writer.writerow(STD_HEADER)

    def write_row(self, scr_path, true_brand, is_phishing, phishing_confidence,
                  raw_score, pred_brand, brand_confidence, time_seconds, note=""):
        self._writer.writerow([
            scr_path,
            true_brand if true_brand is not None else "",
            int(is_phishing),
            round(float(phishing_confidence), 4),
            "" if raw_score is None else round(float(raw_score), self.raw_precision),
            pred_brand if pred_brand is not None else "",
            round(float(brand_confidence), 4),
            round(float(time_seconds), 4),
            note,
        ])
        self._fh.flush()

    def close(self):
        self._fh.close()


def norm_brand(s):
    """Normalisation pour relier la vraie marque au dossier de la targetlist
    (ex: 'Paypal' du CSV <-> dossier 'PayPal')."""
    return str(s).strip().lower().replace("_", " ")


def resolve_brand_dir(targetlist_path, true_brand):
    """Retourne le chemin du dossier de reference correspondant a la vraie
    marque (comparaison insensible a la casse), ou None si introuvable."""
    if not true_brand:
        return None
    target = norm_brand(true_brand)
    for item in os.listdir(targetlist_path):
        full = os.path.join(targetlist_path, item)
        if os.path.isdir(full) and norm_brand(item) == target:
            return full
    return None


def list_logo_refs(brand_dir):
    """Logos de reference d'une marque (expand277) : png/jpg, hors
    loginpage/homepage."""
    out = []
    for f in os.listdir(brand_dir):
        low = f.lower()
        if low.endswith((".png", ".jpg", ".jpeg")) and not low.startswith(
                ("loginpage", "homepage")):
            out.append(os.path.join(brand_dir, f))
    return out


def list_screenshot_refs(brand_dir):
    """Captures de reference d'une marque (merge277) : fichiers 'T*'."""
    return [os.path.join(brand_dir, f) for f in os.listdir(brand_dir)
            if f.startswith("T")]


# schema de la mesure ciblee faux <-> vrai (1 ligne par capture x technique)
SIMREAL_HEADER = [
    "scr_path", "true_brand", "technique", "score_type", "direction",
    "real_vs_fake_similarity", "n_references", "best_reference", "note",
    "time_seconds",
]


def normalize_similarity(raw, score_type, direction):
    """Ramene un score natif dans [0,1] avec la convention higher=more_similar.

    - distance (direction 'lower=more_similar', ex: VisualPhishNet L2) ->
      1/(1+d) : d=0 -> 1, d grand -> 0
    - ratio SIFT [0..100] (PhishZoo) -> v/100
    - cosinus / EMD deja dans [0..1] -> borne a [0,1]
    """
    if raw is None or raw == "":
        return ""
    v = float(raw)
    if direction == "lower=more_similar":
        return round(1.0 / (1.0 + max(v, 0.0)), 4)
    if "[0..100]" in score_type or "SIFT" in score_type:
        return round(max(0.0, min(1.0, v / 100.0)), 4)
    return round(max(0.0, min(1.0, v)), 4)


def write_meta(path, technique, n_samples, setup_time_s, inference_time_s,
               threshold, score_type, notes=""):
    with open(path, "w") as f:
        json.dump({
            "technique": technique,
            "n_samples": n_samples,
            "setup_time_s": round(setup_time_s, 2),
            "inference_time_s": round(inference_time_s, 2),
            "total_time_s": round(setup_time_s + inference_time_s, 2),
            "threshold": threshold,
            "score_type": score_type,
            "notes": notes,
        }, f, indent=2)

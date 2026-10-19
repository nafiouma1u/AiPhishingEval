"""
Recapitulatif final du benchmark : agrege les CSV standardises de chaque
technique en un tableau comparatif (summary.csv + summary.md).

Metriques par technique :
  - taux de detection (captures classees phishing / total)
  - confiance moyenne de phishing (sur tout / sur les detections)
  - identification de marque : exactitude parmi les detections
    (si la verite terrain `true_brand` est renseignee) + confiance moyenne
  - temps : total mur, setup (chargement modeles/targetlist), inference,
    et temps moyen par capture

Usage : python summarize.py [-results_dir=results]
"""
import os
import csv
import json
import argparse


def norm_brand(b):
    return str(b).strip().lower().replace("_", " ")


def summarize_one(csv_path):
    rows = []
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            rows.append(row)
    n = len(rows)
    if n == 0:
        return None
    detected = [r for r in rows if r["is_phishing"] == "1"]
    with_truth = [r for r in detected
                  if r["true_brand"] and r["true_brand"] != "Unknown"]
    correct = [r for r in with_truth
               if r["pred_brand"] and norm_brand(r["pred_brand"]) == norm_brand(r["true_brand"])]

    def mean(vals):
        vals = [v for v in vals if v != ""]
        return sum(float(v) for v in vals) / len(vals) if vals else 0.0

    return {
        "n_samples": n,
        "n_detected": len(detected),
        "detection_rate": len(detected) / n,
        "mean_phish_conf_all": mean([r["phishing_confidence"] for r in rows]),
        "mean_phish_conf_detected": mean([r["phishing_confidence"] for r in detected]),
        "n_brand_evaluable": len(with_truth),
        "n_brand_correct": len(correct),
        "brand_accuracy_detected": (len(correct) / len(with_truth)) if with_truth else None,
        "mean_brand_conf_detected": mean([r["brand_confidence"] for r in detected]),
        "mean_time_per_sample_s": mean([r["time_seconds"] for r in rows]),
    }


def fmt_pct(x):
    return "-" if x is None else f"{100 * x:.1f}%"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-results_dir", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "results"))
    args = parser.parse_args()
    rd = os.path.abspath(args.results_dir)

    timings, statuses = {}, {}
    tj = os.path.join(rd, "timings.json")
    if os.path.exists(tj):
        with open(tj) as f:
            data = json.load(f)
        timings = data.get("wall_time_s", {})
        statuses = data.get("status", {})

    techniques = sorted(
        os.path.splitext(f)[0] for f in os.listdir(rd)
        if f.endswith(".csv") and not f.startswith("summary"))

    summary = []
    for tech in techniques:
        stats = summarize_one(os.path.join(rd, f"{tech}.csv"))
        if stats is None:
            continue
        meta = {}
        meta_path = os.path.join(rd, f"{tech}_meta.json")
        if os.path.exists(meta_path):
            with open(meta_path) as f:
                meta = json.load(f)
        summary.append({
            "technique": tech,
            "status": statuses.get(tech, "ok"),
            **stats,
            "setup_time_s": meta.get("setup_time_s", ""),
            "inference_time_s": meta.get("inference_time_s", ""),
            "wall_time_s": timings.get(tech, meta.get("total_time_s", "")),
            "threshold": meta.get("threshold", ""),
            "score_type": meta.get("score_type", ""),
        })

    if not summary:
        print(f"Aucun resultat dans {rd}")
        return

    # --- summary.csv ---
    out_csv = os.path.join(rd, "summary.csv")
    with open(out_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        writer.writeheader()
        for s in summary:
            row = dict(s)
            for k, v in row.items():
                if isinstance(v, float):
                    row[k] = round(v, 4)
            writer.writerow(row)

    # --- summary.md ---
    out_md = os.path.join(rd, "summary.md")
    with open(out_md, "w") as f:
        f.write("# Recapitulatif du benchmark - sites de phishing generes par IA\n\n")
        f.write("| Technique | Detection | Conf. phishing (moy.) | Marque correcte "
                "(parmi detectes) | Conf. marque (moy.) | Temps/capture | "
                "Setup | Inference | Total |\n")
        f.write("|---|---|---|---|---|---|---|---|---|\n")
        for s in summary:
            brand_acc = fmt_pct(s["brand_accuracy_detected"])
            if s["n_brand_evaluable"]:
                brand_acc += f" ({s['n_brand_correct']}/{s['n_brand_evaluable']})"
            f.write(
                f"| {s['technique']} "
                f"| {s['n_detected']}/{s['n_samples']} ({fmt_pct(s['detection_rate'])}) "
                f"| {fmt_pct(s['mean_phish_conf_detected'])} "
                f"| {brand_acc} "
                f"| {fmt_pct(s['mean_brand_conf_detected'])} "
                f"| {s['mean_time_per_sample_s']:.2f}s "
                f"| {s['setup_time_s']}s | {s['inference_time_s']}s "
                f"| {s['wall_time_s']}s |\n")
        f.write("\n- *Detection* : part des captures classees phishing.\n")
        f.write("- *Conf. phishing* : confiance calibree moyenne sur les "
                "captures detectees (sigmoide centree sur le seuil de chaque "
                "technique ; >50% = phishing).\n")
        f.write("- *Marque correcte* : exactitude de l'identification de la "
                "marque visee, evaluee parmi les detections dont la verite "
                "terrain est connue.\n")
        f.write("- *Setup* : chargement des modeles et de la targetlist "
                "(paye une fois) ; *Inference* : traitement des captures ; "
                "*Total* : temps mur mesure par l'orchestrateur.\n")

    print(f"Recapitulatif ecrit :\n  {out_csv}\n  {out_md}\n")
    # affichage console
    for s in summary:
        print(f"{s['technique']:>16}: detection {s['n_detected']}/{s['n_samples']} "
              f"({fmt_pct(s['detection_rate'])}), "
              f"marque {fmt_pct(s['brand_accuracy_detected'])}, "
              f"{s['mean_time_per_sample_s']:.2f}s/capture, "
              f"total {s['wall_time_s']}s")


if __name__ == "__main__":
    main()

"""
E-Export : assemble l'EXPORT MINIMAL pour terminer le benchmark canonique.
COPIE les fichiers deja cites par le rapport (pas un nouveau resume). Aucune
nouvelle campagne. Exclut les images (identifiees par empreinte) et les captures
APWG / ressources sous restriction.

Sortie : export_canonical_benchmark/
  canonical_predictions.csv   long format : page, config, family, domain_consumed,
                              capture_sha256, width, height, flag, pred_brand, score,
                              status, api_requested_model, api_returned_model,
                              api_request_id, run_datetime_utc, source_csv
  common_brands_annotated.csv table des marques communes + identifiant de condition
  raw/                        copie des CSV/MD/JSON sources (run03 results+manifest+
                              config, run04, run02 results, compare_report, google,
                              logo_swap, bootstrap_ci)
  EXPORT_README.md            contenu, exclusions, schema

Usage : python analysis/build_export.py
"""
import os
import csv
import json
import glob
import shutil
import hashlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(REPO, "export_canonical_benchmark")
RAW = os.path.join(EXP, "raw")
R03 = os.path.join(REPO, "data", "runs", "run03_canonical_render")
R04 = os.path.join(REPO, "data", "runs", "run04_realistic_domain")
R02 = os.path.join(REPO, "data", "runs", "run02_lookalike_combosquat")

DETS = ["phishpedia", "phishintention", "involution", "visualphishnet", "emd",
        "phishzoo", "vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen"]
VLM = {"vlm_claude", "vlm_grok", "vlm_gpt", "vlm_gemini", "vlm_qwen"}


def status_of(r):
    note = (r.get("note") or "")
    if any(x in note for x in ("vlm_failed", "api_error", "screenshot_missing")):
        return "error"
    if not (r.get("raw_score") or "").strip():
        return "no_score"
    return "ok"


def vlm_provenance(det_dir, name):
    """(requested, returned, request_id_premier, date_utc_premiere) depuis le jsonl."""
    p = os.path.join(det_dir, f"{name}_provenance.jsonl")
    if not os.path.exists(p):
        return ("", "", "", "")
    recs = [json.loads(l) for l in open(p) if l.strip()]
    if not recs:
        return ("", "", "", "")
    r0 = recs[0]
    return (r0.get("requested_model", ""), r0.get("returned_model", ""),
            r0.get("request_id", ""), r0.get("received_utc", ""))


def build_canonical_predictions():
    """run03 (rendu canonique) : predictions enrichies, long format."""
    man = {r["scr_path"]: r for r in csv.DictReader(open(os.path.join(R03, "render_manifest.csv")))}
    dom = {r["scr_path"]: r["domain"] for r in
           csv.DictReader(open(os.path.join(R03, "input_clones_controls.csv")))}
    resdir = os.path.join(R03, "results")
    out = []
    for d in DETS:
        p = os.path.join(resdir, f"{d}.csv")
        if not os.path.exists(p):
            continue
        prov = vlm_provenance(resdir, d) if d in VLM else ("", "", "", "")
        for r in csv.DictReader(open(p)):
            sp = r["scr_path"]
            m = man.get(sp, {})
            out.append({
                "page": sp,
                "config": d,
                "family": "vlm" if d in VLM else "reference",
                "domain_consumed": dom.get(sp, ""),
                "capture_sha256": m.get("sha256", ""),
                "width": m.get("width", ""),
                "height": m.get("height", ""),
                "flag": r.get("is_phishing", ""),
                "pred_brand": r.get("pred_brand", ""),
                "score": r.get("raw_score", ""),
                "status": status_of(r),
                "api_requested_model": prov[0],
                "api_returned_model": prov[1],
                "api_request_id_first": prov[2],
                "run_datetime_utc": prov[3],
                "source_csv": f"raw/run03_canonical_render/results/{d}.csv",
            })
    fields = ["page", "config", "family", "domain_consumed", "capture_sha256",
              "width", "height", "flag", "pred_brand", "score", "status",
              "api_requested_model", "api_returned_model", "api_request_id_first",
              "run_datetime_utc", "source_csv"]
    with open(os.path.join(EXP, "canonical_predictions.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out)
    return len(out)


def annotate_common_brands():
    """common_brands.csv + colonne condition (source du resultat par detecteur)."""
    src = os.path.join(REPO, "analysis", "common_brands.csv")
    rows = list(csv.DictReader(open(src)))
    for r in rows:
        d = r["detector"]
        if d in VLM:
            r["condition_id"] = "realistic_domain (combosquat) — run02/run04 VLM"
            r["vlm_domain"] = "secure-<brand>-login.com"
        else:
            r["condition_id"] = "reference on .local (bench_full) — invariant au domaine (0/199)"
            r["vlm_domain"] = "n/a"
        r["real_phish_domain"] = "domaine reel APWG (inchange)"
    fields = list(rows[0])
    with open(os.path.join(EXP, "common_brands_annotated.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def copy_tree(src, dst, exts=None, skip_dirs=()):
    """copie recursive en filtrant par extension et en sautant des sous-dossiers."""
    n = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if x not in skip_dirs]
        for fn in files:
            if exts and not fn.lower().endswith(exts):
                continue
            s = os.path.join(root, fn)
            rel = os.path.relpath(s, src)
            t = os.path.join(dst, rel)
            os.makedirs(os.path.dirname(t), exist_ok=True)
            shutil.copy2(s, t)
            n += 1
    return n


def main():
    if os.path.exists(EXP):
        shutil.rmtree(EXP)
    os.makedirs(RAW)

    LIGHT = (".csv", ".json", ".jsonl", ".md")
    copied = {}
    # run03 : resultats + manifeste + config + input (PAS les PNG clone/control/
    # variant/transmitted — identifies par empreinte dans le manifeste)
    copied["run03 (results+manifest+config)"] = copy_tree(
        R03, os.path.join(RAW, "run03_canonical_render"), exts=LIGHT,
        skip_dirs={"clone", "control", "variant", "transmitted"})
    # run04 : tout (leger, CSV)
    copied["run04_realistic_domain"] = copy_tree(
        R04, os.path.join(RAW, "run04_realistic_domain"), exts=LIGHT)
    # run02 results
    copied["run02 results"] = copy_tree(
        os.path.join(R02, "results"), os.path.join(RAW, "run02_lookalike_combosquat_results"),
        exts=LIGHT)
    # fichiers isoles
    for src, dst in [
        (os.path.join(REPO, "audit", "e02_render", "compare_report.md"),
         os.path.join(RAW, "compare_report.md")),
        (os.path.join(REPO, "audit", "google_before_after.csv"),
         os.path.join(RAW, "google_before_after.csv")),
        (os.path.join(REPO, "code", "reproduce_phishpedia", "logo_swap_rq1.csv"),
         os.path.join(RAW, "logo_swap_rq1.csv")),
        (os.path.join(REPO, "analysis", "bootstrap_ci.csv"),
         os.path.join(RAW, "bootstrap_ci.csv")),
        (os.path.join(REPO, "analysis", "common_brands.csv"),
         os.path.join(RAW, "common_brands.csv")),
    ]:
        if os.path.exists(src):
            shutil.copy2(src, dst)

    npred = build_canonical_predictions()
    ncb = annotate_common_brands()

    readme = f"""# Export — benchmark canonique (fichiers, pas resume)

Copie des fichiers cites par le rapport experimental final. Aucune nouvelle
campagne. Genere par `analysis/build_export.py`.

## Fichiers principaux
- `canonical_predictions.csv` — {npred} lignes. Predictions du rendu CANONIQUE
  (run03), une ligne par (page x configuration), avec : page, config, family,
  domain_consumed, capture_sha256, width, height, flag, pred_brand, score, status
  (ok/no_score/error), api_requested_model, api_returned_model,
  api_request_id_first, run_datetime_utc, source_csv. Les champs API + date
  evitent de confondre les campagnes.
- `common_brands_annotated.csv` — {ncb} lignes, marques communes + `condition_id`
  (VLM = domaine realiste combosquat ; reference = .local, invariant prouve).

## raw/ — copie des sources
- `run03_canonical_render/` : results/ (11 CSV + meta + provenance jsonl),
  render_manifest.csv (empreintes+dims), render_config.json, input. PNG NON inclus
  (identifies par `capture_sha256` du manifeste).
- `run04_realistic_domain/` : jeu final domaine realiste (input, results, PROVENANCE,
  final_summary, invariance_proof).
- `run02_lookalike_combosquat_results/` : predictions VLM domaine sosie.
- `compare_report.md`, `google_before_after.csv`, `logo_swap_rq1.csv`,
  `bootstrap_ci.csv`, `common_brands.csv`.

## Statut par ligne (canonical_predictions.csv)
- `ok` : score present ; `no_score` : sortie sans score (NON traite comme benin) ;
  `error` : appel echoue (vlm_failed/api_error/screenshot_missing).

## Exclus (volontairement)
- Images de rendu (PNG clone/control/variant, images transmises) : identifiees par
  empreinte, non necessaires a la verification des tableaux.
- Captures APWG et ressources tierces sous restriction : NON partagees sans
  autorisation (non necessaires a cet export de resultats).
"""
    open(os.path.join(EXP, "EXPORT_README.md"), "w").write(readme)

    print(f"export -> {EXP}")
    for k, v in copied.items():
        print(f"  {k}: {v} fichiers")
    print(f"  canonical_predictions.csv: {npred} lignes")
    print(f"  common_brands_annotated.csv: {ncb} lignes")
    total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(EXP) for f in fs)
    print(f"  taille totale export: {total/1e6:.1f} Mo (sans images)")


if __name__ == "__main__":
    main()

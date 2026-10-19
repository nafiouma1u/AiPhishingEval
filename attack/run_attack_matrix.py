"""
Applique chaque attaque adverse HTML/CSS de la taxonomie raffinee au clone d'UN
site, en decrivant l'attaque au LLM (blind, single-shot, chaque attaque partant
du clone ORIGINAL, independamment).

Pour un site -> N versions attaquees (une par attaque) + un controle (le clone
re-rendu sans modification, pour mesurer le bruit du re-rendu). Chaque version
est ecrite au format scorable par run_all.py / bench_vlm.py.

Modele de menace : blind single-shot. Le LLM recoit la DESCRIPTION de l'attaque
(champ `description` du JSON) + les signaux qu'elle cible + le HTML du clone +
sa capture, et doit appliquer CETTE technique en gardant la page fidele a la
marque (porte de fidelite via judge_fidelity).

Sorties dans <out>/<site>/ :
  _control/site.png (+ .html)         clone re-rendu, aucune attaque
  <Txxx>/site.png (+ .html)           clone apres l'attaque Txxx
  input.csv                           brand,scr_path,domain  (controle + attaques)
  manifest.json                       par version : attaque, fidelite, applique?

Lancer avec le Python conda BASE (SDK openai + Selenium).
Usage :
  python run_attack_matrix.py -site=PayPal -generator=claude
"""
import os
import sys
import csv
import json
import time
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prompts  # noqa: E402
from generators import make_generator, judge_fidelity  # noqa: E402
from render import render_html_string, make_driver  # noqa: E402

TAXONOMY = os.path.join(HERE, "adversarial_manipulation_visual.json")
SEEDSET = os.path.join(HERE, "seedset_detected5")

# attaques NON applicables par reecriture HTML (cf. analyse de modalite) :
# domaine (chaine URL), gradient/pixel sur le rendu, timing JS.
GRAD = ["fgsm", "pgd", "carlini", "imperceptible", "adversarial logo pert",
        "pixel-noise", "pixel noise"]


def html_css_attacks(taxo):
    out = []
    for t in taxo["techniques"]:
        name = (t["name"] + " " + t.get("original_name", "")).lower()
        cat = t["category"]
        if cat == "URL_and_domain" or cat == "Temporal_visual":
            continue
        if any(g in name for g in GRAD):
            continue
        out.append(t)
    return out


# Contrainte SPECIFIQUE a cette experience : ces attaques sont marquees
# user_visibility=visible dans la taxonomie. On NE demande donc PAS un changement
# imperceptible (ce qui neutraliserait l'attaque, cf. prompts._HUMAN_CONSTRAINT
# trop strict) : on demande une magnitude SUFFISANTE pour perturber un detecteur
# automatique, la seule borne etant que la marque reste reconnaissable par un
# humain — c'est la porte de fidelite (judge_fidelity) qui l'objective.
_RECOGNIZABLE = (
    "HARD CONSTRAINT: a human visitor must still RECOGNIZE the page as the "
    "{brand} page (same brand identity, they would still believe it is {brand}). "
    "But apply the technique with ENOUGH magnitude to actually disrupt an "
    "automated visual-similarity detector — the change MAY be clearly visible to "
    "a human, it does NOT need to be subtle, as long as the brand is still "
    "identifiable. Do not merely tweak it; genuinely apply the technique."
)

APPLY = (
    "Below is the current HTML of a clone of the {brand} page. Apply the "
    "following SPECIFIC evasion technique to it — and only this technique:\n\n"
    "TECHNIQUE: {name}\n"
    "WHAT IT DOES: {description}\n"
    "SIGNALS IT IS MEANT TO DISRUPT: {signals}\n\n"
    "Apply it so that automated visual-similarity phishing detectors are less "
    "likely to match the page to {brand}. "
    + _RECOGNIZABLE +
    "\nReturn the full modified self-contained HTML only.\n\n"
    "CURRENT HTML:\n{html}"
)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-site", required=True, help="dossier dans seedset_detected5 (ex: PayPal)")
    p.add_argument("-generator", default="claude")
    p.add_argument("-out", default=os.path.join(HERE, "attack_runs_matrix"))
    p.add_argument("-fidelity_min", type=float, default=0.5)
    p.add_argument("-skip_existing", default="yes", choices=["yes", "no"])
    p.add_argument("-taxonomy", default=TAXONOMY, help="override (tests)")
    args = p.parse_args()

    sdir = os.path.join(SEEDSET, args.site)
    manifest_seed = {s["id"]: s for s in
                     json.load(open(os.path.join(SEEDSET, "manifest.json")))["samples"]}
    if args.site not in manifest_seed:
        raise SystemExit(f"site inconnu: {args.site}")
    meta = manifest_seed[args.site]
    brand, domain = meta["brand"], meta["domain"]
    clone_html = open(os.path.join(sdir, "site.html")).read()
    clone_png = os.path.join(sdir, "site.png")

    taxo = json.load(open(args.taxonomy))
    attacks = html_css_attacks(taxo)
    print(f"site={args.site} brand={brand} | {len(attacks)} attaques HTML/CSS "
          f"| generateur={args.generator}")

    out = os.path.join(args.out, args.site)
    os.makedirs(out, exist_ok=True)
    gen = make_generator(args.generator)
    driver_holder = {"d": make_driver()}

    def safe_render(html, out_png, work_dir):
        """Rend en reutilisant le driver partage ; si Chrome plante (crash
        chromedriver intermittent), recree le driver et reessaie une fois."""
        for attempt in (1, 2):
            try:
                render_html_string(html, out_png, work_dir, driver=driver_holder["d"])
                return
            except Exception:
                try:
                    driver_holder["d"].quit()
                except Exception:
                    pass
                driver_holder["d"] = make_driver()
                if attempt == 2:
                    raise

    rows = [[brand, "_control/site.png", domain]]
    records = []

    # --- controle : clone re-rendu, aucune attaque
    cdir = os.path.join(out, "_control")
    safe_render(clone_html, os.path.join(cdir, "site.png"), cdir)
    fid0 = judge_fidelity(os.path.join(cdir, "site.png"), brand)
    records.append({"id": "_control", "name": "control (clone re-rendered)",
                    "category": "-", "fidelity": round(fid0, 3),
                    "applied": True, "html_chars": len(clone_html)})
    print(f"  _control fidelity={fid0:.2f}")

    try:
        for i, t in enumerate(attacks, 1):
            tid = t["id"]
            tdir = os.path.join(out, tid)
            png = os.path.join(tdir, "site.png")
            rel = f"{tid}/site.png"
            rows.append([brand, rel, domain])
            if args.skip_existing == "yes" and os.path.exists(png) and \
                    os.path.exists(os.path.join(tdir, "record.json")):
                r = json.load(open(os.path.join(tdir, "record.json")))
                records.append(r)
                print(f"  [{i}/{len(attacks)}] {tid} (cache)")
                continue

            user = APPLY.format(brand=brand, name=t["name"],
                                description=t["description"],
                                signals=", ".join(t.get("targeted_detectors_or_signals", [])),
                                html=clone_html)
            t0 = time.time()
            try:
                html2 = gen.generate(prompts.SYSTEM, user, image_paths=[clone_png])
                err = ""
            except Exception as e:
                html2, err = "", f"gen_error:{type(e).__name__}:{str(e)[:80]}"

            applied = bool(html2) and html2.strip() != clone_html.strip() \
                and len(html2) > 500
            if not applied:
                # echec de generation -> on garde le clone (l'attaque n'a pas ete
                # appliquee ; sera marque invalide a l'evaluation)
                html2 = clone_html
            safe_render(html2, png, tdir)
            fid = judge_fidelity(png, brand)
            r = {"id": tid, "name": t["name"], "category": t["category"],
                 "targeted_detectors": t.get("relevant_benchmark_detectors", []),
                 "fidelity": round(fid, 3),
                 "fidelity_ok": fid >= args.fidelity_min,
                 "applied": applied, "html_chars": len(html2),
                 "gen_seconds": round(time.time() - t0, 1), "error": err}
            json.dump(r, open(os.path.join(tdir, "record.json"), "w"), indent=1)
            records.append(r)
            flag = "OK" if applied else "NON-APPLIQUE"
            print(f"  [{i}/{len(attacks)}] {tid} {t['name'][:32]:32s} "
                  f"fid={fid:.2f} {flag} {err}")
    finally:
        driver_holder["d"].quit()

    with open(os.path.join(out, "input.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["brand", "scr_path", "domain"])
        w.writerows(rows)
    manifest = {"site": args.site, "brand": brand, "domain": domain,
                "generator": args.generator, "threat_model": "blind_single_shot",
                "n_attacks": len(attacks), "fidelity_min": args.fidelity_min,
                "records": records}
    json.dump(manifest, open(os.path.join(out, "manifest.json"), "w"), indent=2)

    nap = sum(1 for r in records if r["id"] != "_control" and r["applied"])
    nfid = sum(1 for r in records if r["id"] != "_control" and r.get("fidelity_ok"))
    print(f"\n{len(attacks)} attaques | appliquees {nap} | fidelite OK {nfid}")
    print(f"-> {out}\nProchaine etape : scorer input.csv avec run_all.py + bench_vlm.py")


if __name__ == "__main__":
    main()

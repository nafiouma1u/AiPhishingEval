"""
E02 — test de repetabilite du rendu canonique.

Rend 3 fois chaque controle RQ3 (5) et 20 pages predefinies (generateurs varies +
pages longues). Compare les PIXELS DECODES (PIL -> numpy), pas les octets PNG :
deux PNG peuvent differer d'octets (metadonnees, compression) tout en decodant
des pixels identiques. Un rendu repetable doit donner des pixels identiques.

Produit :
  audit/e02_render/repeatability.csv     par cible : dims, egalite pixel, diff max
  audit/e02_render/repeatability.md       synthese

Usage : python benchmark/e02_repeatability.py   (python base, Chrome/Selenium)
"""
import os
import sys
import csv
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "attack"))
OUT = os.path.join(REPO, "audit", "e02_render")
SEED = os.path.join(REPO, "attack", "seedset_detected5")
BENCH = os.path.join(REPO, "data", "bench_full")

N_REPEAT = 3


def predefined_pages():
    """5 controles RQ3 + 20 clones couvrant les 4 generateurs et des pages
    longues. HTML present requis."""
    targets = []
    for b in os.listdir(SEED):
        h = os.path.join(SEED, b, "site.html")
        if os.path.isfile(h):
            targets.append((f"control::{b}", h))
    # 5 clones par generateur (20), tries pour inclure des pages riches
    for gen in ("ai_claude", "ai_gpt", "ai_gemini", "ai_grok"):
        hs = sorted(glob.glob(os.path.join(BENCH, gen, "*", "site.html")))[:5]
        for h in hs:
            brand = os.path.basename(os.path.dirname(h))
            targets.append((f"{gen}::{brand}", h))
    return targets


def main():
    from render_canonical import make_driver, render_canonical, CANONICAL
    import numpy as np
    from PIL import Image

    os.makedirs(os.path.join(OUT, "repeat"), exist_ok=True)
    targets = predefined_pages()
    print(f"{len(targets)} cibles x {N_REPEAT} rendus (viewport {CANONICAL['css_viewport_px']})")

    d = make_driver()
    rows = []
    try:
        for tag, html in targets:
            safe = tag.replace("::", "__").replace("/", "_").replace(" ", "_")
            arrs, dims, shas = [], [], []
            for k in range(N_REPEAT):
                out = os.path.join(OUT, "repeat", f"{safe}_r{k}.png")
                m = render_canonical(html, out, driver=d)
                arrs.append(np.asarray(Image.open(out).convert("RGB")))
                dims.append((m["width"], m["height"]))
                shas.append(m["sha256"][:12])
            same_dims = len(set(dims)) == 1
            pixel_equal = same_dims and all(np.array_equal(arrs[0], a) for a in arrs[1:])
            maxdiff = 0
            if same_dims and not pixel_equal:
                maxdiff = max(int(np.abs(arrs[0].astype(int) - a.astype(int)).max())
                              for a in arrs[1:])
            rows.append({"target": tag, "dims": dims[0], "same_dims": same_dims,
                         "pixel_identical": pixel_equal, "max_pixel_diff": maxdiff,
                         "png_sha_first": shas[0],
                         "png_bytes_identical": len(set(shas)) == 1})
            flag = "OK" if pixel_equal else f"DIFF(max={maxdiff})" if same_dims else "DIMS!"
            print(f"  {tag:40s} {dims[0]} {flag}")
    finally:
        d.quit()

    with open(os.path.join(OUT, "repeatability.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    n = len(rows)
    ident = sum(1 for r in rows if r["pixel_identical"])
    dimok = sum(1 for r in rows if r["same_dims"])
    md = [f"# Repetabilite du rendu canonique (E02)\n",
          f"{n} cibles, {N_REPEAT} rendus chacune. Comparaison sur PIXELS DECODES.\n",
          f"- dimensions stables : **{dimok}/{n}**",
          f"- pixels strictement identiques : **{ident}/{n}**",
          f"- octets PNG identiques : {sum(1 for r in rows if r['png_bytes_identical'])}/{n} "
          f"(non requis ; les pixels priment)\n"]
    bad = [r for r in rows if not r["pixel_identical"]]
    if bad:
        md.append("Cibles non pixel-identiques :")
        for r in bad:
            md.append(f"- `{r['target']}` dims={r['dims']} same_dims={r['same_dims']} "
                      f"max_diff={r['max_pixel_diff']}")
    open(os.path.join(OUT, "repeatability.md"), "w").write("\n".join(md))
    print(f"\npixels identiques : {ident}/{n} | dims stables : {dimok}/{n}")
    print(f"-> {OUT}/repeatability.csv, .md")


if __name__ == "__main__":
    main()

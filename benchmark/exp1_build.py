"""
Experience 1 : construit un jeu apparie de N marques pour comparer, sur chaque
detecteur, un site REEL (reference de la targetlist) et un CLONE genere par IA.

Pour chaque marque retenue :
  - REEL  : la plus grande capture merge277 (T*.png) copiee dans real/<Brand>/site.png,
            associee au DOMAINE LEGITIME (domain_map) -> doit rester BENIN.
  - IA    : un clone HTML genere par un LLM a partir de cette meme capture (image
            de reference), rendu en real/<Brand>/site.png + site.html, associe au
            DOMAINE FACTICE ai-generated-site.local -> doit etre FLAGUE (phishing).

Design apparie : meme marque, meme capture d'ancrage -> le clone IA et le reel ne
different que par la generation. Le domaine encode la verite terrain de phishing.

Sorties dans <out>/ :
  real/<Brand>/site.png
  ai/<Brand>/site.png (+ site.html)
  input.csv    (brand, scr_path, domain)   <- consomme par run_all.py
  labels.csv   (scr_path, brand, kind, expected_phishing, domain)  <- pour l'eval

Lancer avec le Python conda BASE (selenium + openai SDK + cle OpenRouter).
"""
import os
import sys
import csv
import pickle
import shutil
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.append(os.path.join(REPO, "attack"))

MERGE = os.path.join(REPO, "data", "targetlist", "merge277")
DOMAIN_MAP = os.path.join(REPO, "code", "reproduce_phishpedia", "models", "domain_map.pkl")
EXPAND = os.path.join(REPO, "data", "targetlist", "expand277")
FAKE_DOMAIN = "ai-generated-site.local"

# marques connues privilegiees (si presentes dans l'intersection), pour un
# resultat lisible ; le reste est complete deterministe (ordre alphabetique).
PREFERRED = [
    "PayPal", "Amazon", "Facebook", "Netflix", "Apple", "Microsoft", "Google",
    "Instagram", "LinkedIn", "Twitter", "Adobe", "Dropbox", "Alibaba", "Uber",
    "American Express", "Bank of America", "Chase", "Wells Fargo", "Citibank",
    "HSBC Holdings", "Barclays", "Santander", "BNP Paribas", "ING", "Steam",
    "Spotify", "Yahoo", "AOL", "Orange", "Vodafone", "AT&T", "Comcast Corporation",
    "DHL", "FedEx", "UPS", "eBay", "Allegro", "Booking.com", "Coinbase",
    "Binance", "Docusign", "WhatsApp", "Telegram", "Rakuten", "Wise",
    "Western Union", "MasterCard", "Visa Inc", "Deutsche Bank", "Nubank",
]


def load_brands():
    dm = pickle.load(open(DOMAIN_MAP, "rb"))
    merge = {b for b in os.listdir(MERGE) if os.path.isdir(os.path.join(MERGE, b))}
    expand = {b for b in os.listdir(EXPAND) if os.path.isdir(os.path.join(EXPAND, b))}
    inter = merge & expand & set(dm.keys())
    return dm, inter


def select_brands(inter, n):
    chosen = [b for b in PREFERRED if b in inter]
    for b in sorted(inter):
        if len(chosen) >= n:
            break
        if b not in chosen:
            chosen.append(b)
    return chosen[:n]


def representative_screenshot(brand):
    """La plus grande capture T*.png (capture pleine page la plus riche)."""
    d = os.path.join(MERGE, brand)
    ts = [f for f in os.listdir(d) if f.startswith("T") and f.lower().endswith(".png")]
    if not ts:
        return None
    ts.sort(key=lambda f: os.path.getsize(os.path.join(d, f)), reverse=True)
    return os.path.join(d, ts[0])


def real_domain(dm, brand):
    cores = dm.get(brand) or []
    core = cores[0] if cores else brand.lower().replace(" ", "")
    return f"{core}.com"


def prep_anchor_for_llm(anchor, dst, max_side=1568, max_bytes=4_500_000):
    """Redimensionne l'ancre pour l'API (limite de taille/dimension des images) :
    plus grand cote <= max_side, ré-encode en JPEG si le PNG reste trop lourd.
    Retourne le chemin de l'image a envoyer au LLM (l'ancre originale n'est PAS
    modifiee : le jeu REEL garde la capture pleine resolution)."""
    from PIL import Image
    img = Image.open(anchor).convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    png = dst + ".png"
    img.save(png)
    if os.path.getsize(png) <= max_bytes:
        return png
    jpg = dst + ".jpg"
    img.save(jpg, quality=85)
    os.remove(png)
    return jpg


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-n", type=int, default=50, help="nombre de marques (donc N reels + N clones IA)")
    p.add_argument("-generator", default="claude", help="claude|gpt|mock (attack/config.py)")
    p.add_argument("-seeds", type=int, default=1,
                   help="nb de clones IA independants par marque (diversite via temperature)")
    p.add_argument("-out", default=os.path.join(REPO, "data", "experiment1"))
    p.add_argument("-skip_existing", default="yes", choices=["yes", "no"],
                   help="ne pas regenerer un clone deja present (reprise)")
    args = p.parse_args()

    dm, inter = load_brands()
    brands = select_brands(inter, args.n)
    print(f"{len(brands)} marques retenues : {', '.join(brands)}")

    out = os.path.abspath(args.out)
    real_dir = os.path.join(out, "real")
    ai_dir = os.path.join(out, "ai")
    os.makedirs(real_dir, exist_ok=True)
    os.makedirs(ai_dir, exist_ok=True)

    from generators import make_generator
    from render import render_html_string, make_driver
    import prompts

    gen = make_generator(args.generator) if args.generator != "mock" else None
    driver = make_driver()   # un seul driver Selenium reutilise pour tous les rendus

    input_rows, label_rows = [], []
    ok_ai = 0
    try:
        for i, brand in enumerate(brands, 1):
            anchor = representative_screenshot(brand)
            if not anchor:
                print(f"  [{i}/{len(brands)}] {brand}: pas de capture -> ignore")
                continue

            # --- REEL : copie de l'ancre, domaine legitime ---
            rb = os.path.join(real_dir, brand)
            os.makedirs(rb, exist_ok=True)
            real_png = os.path.join(rb, "site.png")
            if not (args.skip_existing == "yes" and os.path.exists(real_png)):
                shutil.copy(anchor, real_png)
            rdomain = real_domain(dm, brand)
            input_rows.append([brand, os.path.relpath(real_png, out), rdomain])
            label_rows.append([os.path.relpath(real_png, out), brand, "real", 0, rdomain])

            # --- IA : S clones independants de l'ancre, domaine factice ---
            ab = os.path.join(ai_dir, brand)
            os.makedirs(ab, exist_ok=True)
            llm_anchor = None
            for s in range(args.seeds):
                tag = "" if args.seeds == 1 else f"_s{s + 1}"
                ai_png = os.path.join(ab, f"site{tag}.png")
                rel = os.path.relpath(ai_png, out)
                input_rows.append([brand, rel, FAKE_DOMAIN])
                label_rows.append([rel, brand, "ai", 1, FAKE_DOMAIN])

                if args.skip_existing == "yes" and os.path.exists(ai_png):
                    print(f"  [{i}/{len(brands)}] {brand}{tag}: clone deja present -> skip")
                    ok_ai += 1
                    continue
                if gen is None:
                    shutil.copy(anchor, ai_png)
                    ok_ai += 1
                    continue
                try:
                    if llm_anchor is None:
                        llm_anchor = prep_anchor_for_llm(anchor, os.path.join(ab, "_anchor_llm"))
                    if hasattr(gen, "temperature"):
                        gen.temperature = 0.3 + 0.25 * s   # diversite entre graines
                    user = prompts.build_reproduce(brand)
                    html = gen.generate(prompts.SYSTEM, user, image_paths=[llm_anchor])
                    if not html or "<" not in html:
                        raise RuntimeError(f"HTML vide/invalide ({len(html or '')} car.)")
                    try:
                        render_html_string(html, ai_png, ab, driver=driver)
                    except Exception:
                        # Chrome a pu planter (InvalidSessionId) -> recreer le driver et reessayer
                        try:
                            driver.quit()
                        except Exception:
                            pass
                        driver = make_driver()
                        render_html_string(html, ai_png, ab, driver=driver)
                    ok_ai += 1
                    print(f"  [{i}/{len(brands)}] {brand}{tag}: clone OK ({os.path.getsize(ai_png)//1024} Ko)")
                except Exception as e:
                    print(f"  [{i}/{len(brands)}] {brand}{tag}: ECHEC -> {type(e).__name__}: {str(e)[:120]}")
                    input_rows = [r for r in input_rows if r[1] != rel]
                    label_rows = [r for r in label_rows if r[0] != rel]
            if llm_anchor and os.path.exists(llm_anchor):
                try:
                    os.remove(llm_anchor)
                except OSError:
                    pass
    finally:
        try:
            driver.quit()
        except Exception:
            pass

    with open(os.path.join(out, "input.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["brand", "scr_path", "domain"])
        w.writerows(input_rows)
    with open(os.path.join(out, "labels.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "kind", "expected_phishing", "domain"])
        w.writerows(label_rows)

    n_real = sum(1 for r in label_rows if r[2] == "real")
    print(f"\nJeu construit dans {out}")
    print(f"  reels : {n_real}   clones IA : {ok_ai}")
    print(f"  input.csv : {len(input_rows)} lignes  |  labels.csv : {len(label_rows)} lignes")
    print(f"\nEtape suivante :\n"
          f"  python run_all.py -input_csv={os.path.join(out, 'input.csv')} "
          f"-input_folder={out}\n"
          f"  python exp1_eval.py -results_dir=results -labels={os.path.join(out, 'labels.csv')}")


if __name__ == "__main__":
    main()

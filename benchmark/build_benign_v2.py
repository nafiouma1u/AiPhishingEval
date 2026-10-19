"""
Construit un jeu BÉNIN v2 depuis data/archive100 (sites légitimes, snapshots
web.archive), SANS overlap avec la targetlist.

- ne garde que les captures VALIDES (pleine taille, non corrompues) ;
- composition contrôlée : n_in échantillons de domaines DANS la targetlist
  (~13%), n_out hors targetlist ;
- sélection en ROUND-ROBIN sur les domaines (diversité maximale) ;
- chaque échantillon = capture + HTML + domaine légitime -> expected_phishing=0.

Sortie : <out>/<domaine>__<snap>/site.png (+ site.html), input.csv, labels.csv

Usage : python build_benign_v2.py -n_in=26 -n_out=174 -out=../data/benign_v2
"""
import os, sys, csv, shutil, pickle, argparse
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.append(HERE)
from confidence import norm_brand  # noqa: E402

ARCHIVE = os.path.join(REPO, "data", "archive100")
MIN_W, MIN_H = 800, 400


def core2brand():
    M = {norm_brand(b) for b in os.listdir(os.path.join(REPO, "data/targetlist/merge277"))
         if os.path.isdir(os.path.join(REPO, "data/targetlist/merge277", b))}
    E = {norm_brand(b) for b in os.listdir(os.path.join(REPO, "data/targetlist/expand277"))
         if os.path.isdir(os.path.join(REPO, "data/targetlist/expand277", b))}
    TL = M & E
    dm = pickle.load(open(os.path.join(REPO, "code/reproduce_phishpedia/models/domain_map.pkl"), "rb"))
    return {c.lower(): b for b, cs in dm.items() if norm_brand(b) in TL for c in cs}


def core(domain):
    return domain.rsplit(".", 1)[0].split(".")[-1].lower()


def valid_assets(snap_dir):
    """(png, html) si une capture pleine taille valide existe, sinon (None, None)."""
    png = html = None
    for f in os.listdir(snap_dir):
        low = f.lower()
        if low.endswith((".png", ".jpg", ".jpeg")) and png is None:
            try:
                w, h = Image.open(os.path.join(snap_dir, f)).size
                if w >= MIN_W and h >= MIN_H:
                    png = f
            except Exception:
                pass
        elif low.endswith(".html") and html is None:
            html = f
    return png, html


def valid_snapshots(domain_dir):
    """Liste (snap, png, html) valides, triée."""
    out = []
    for snap in sorted(os.listdir(domain_dir)):
        sd = os.path.join(domain_dir, snap)
        if not os.path.isdir(sd):
            continue
        png, html = valid_assets(sd)
        if png:
            out.append((snap, png, html))
    return out


def round_robin(pool, target):
    """pool = {domain: [(snap,png,html),...]} ; prend en round-robin jusqu'à target."""
    picked = []
    domains = list(pool.keys())
    idx = {d: 0 for d in domains}
    while len(picked) < target and any(idx[d] < len(pool[d]) for d in domains):
        for d in domains:
            if len(picked) >= target:
                break
            if idx[d] < len(pool[d]):
                picked.append((d, *pool[d][idx[d]]))
                idx[d] += 1
    return picked


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-n_in", type=int, default=26, help="échantillons in-targetlist (~13%)")
    p.add_argument("-n_out", type=int, default=174, help="échantillons hors targetlist")
    p.add_argument("-out", default=os.path.join(REPO, "data", "benign_v2"))
    args = p.parse_args()

    c2b = core2brand()
    in_pool, out_pool = {}, {}
    for d in sorted(os.listdir(ARCHIVE)):
        dd = os.path.join(ARCHIVE, d)
        if not os.path.isdir(dd):
            continue
        snaps = valid_snapshots(dd)
        if not snaps:
            continue
        (in_pool if core(d) in c2b else out_pool)[d] = snaps

    picked = ([(d, s, p_, h, c2b[core(d)]) for d, s, p_, h in round_robin(in_pool, args.n_in)]
              + [(d, s, p_, h, "Unknown") for d, s, p_, h in round_robin(out_pool, args.n_out)])

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    input_rows, label_rows = [], []
    n_in = 0
    for domain, snap, png, html, brand in picked:
        sd = os.path.join(ARCHIVE, domain, snap)
        dst = os.path.join(out, f"{domain}__{snap}")
        os.makedirs(dst, exist_ok=True)
        shutil.copy(os.path.join(sd, png), os.path.join(dst, "site.png"))
        if html:
            shutil.copy(os.path.join(sd, html), os.path.join(dst, "site.html"))
        rel = os.path.join(f"{domain}__{snap}", "site.png")
        input_rows.append([brand, rel, domain])
        label_rows.append([rel, brand, "benign", 0, domain])
        if brand != "Unknown":
            n_in += 1

    with open(os.path.join(out, "input.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["brand", "scr_path", "domain"]); w.writerows(input_rows)
    with open(os.path.join(out, "labels.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scr_path", "brand", "group", "expected_phishing", "domain"]); w.writerows(label_rows)

    total = len(label_rows)
    pct = 100 * n_in / total if total else 0
    print(f"Jeu bénin v2 : {total} échantillons | IN-targetlist {n_in} ({pct:.1f}%) | HORS {total-n_in}")
    from collections import Counter
    print("  marques in-TL:", dict(Counter(r[0] for r in input_rows if r[0] != "Unknown")))
    print(f"  domaines out-TL utilisés: {len({r[2] for r in input_rows if r[0]=='Unknown'})}")
    print(f"  -> {out}")


if __name__ == "__main__":
    main()

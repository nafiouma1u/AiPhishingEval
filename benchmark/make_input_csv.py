"""
Construit le CSV d'entree du benchmark a partir d'un dossier de captures
d'ecran de sites de phishing generes par IA.

Deux organisations de dossier supportees :

1. Un sous-dossier par marque visee (verite terrain) :
       data/ai_generated/
       |-- PayPal/site1.png
       |-- PayPal/site2.png
       |-- Facebook/site3.png
   -> python make_input_csv.py -input_folder=../data/ai_generated -brand_from_folder

2. Dossier plat (marque inconnue / a annoter plus tard) :
       data/ai_generated/site1.png ...
   -> python make_input_csv.py -input_folder=../data/ai_generated

Le CSV produit a les colonnes attendues par tous les scripts bench_* :
    brand, scr_path, domain
- scr_path est relatif a input_folder.
- domain : les sites generes par IA n'ont en general pas de vrai domaine ;
  un domaine factice est utilise par defaut (aucune marque protegee ne le
  possede, donc le controle domaine/marque des modeles reste neutre).
- Si un fichier .html du meme nom existe a cote du .png, il sera utilise
  automatiquement par PhishIntention et PhishZoo.
"""
import os
import csv
import argparse

IMG_EXTS = (".png", ".jpg", ".jpeg")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_folder", required=True,
                        help="Dossier contenant les captures d'ecran")
    parser.add_argument("-output_csv", default=None,
                        help="CSV de sortie (defaut: <input_folder>/input.csv)")
    parser.add_argument("-brand_from_folder", action="store_true",
                        help="Le nom du sous-dossier parent = marque reelle")
    parser.add_argument("-domain", default="ai-generated-site.local",
                        help="Domaine factice associe aux captures")
    args = parser.parse_args()

    input_folder = os.path.abspath(args.input_folder)
    output_csv = args.output_csv or os.path.join(input_folder, "input.csv")

    rows = []
    n_html = 0
    for root, _, files in os.walk(input_folder):
        for fname in sorted(files):
            if not fname.lower().endswith(IMG_EXTS):
                continue
            if fname.endswith("_crop_logo.png"):  # artefact d'Involution
                continue
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, input_folder)
            if args.brand_from_folder and os.path.dirname(rel):
                brand = os.path.basename(os.path.dirname(full))
            else:
                brand = "Unknown"
            if os.path.exists(os.path.splitext(full)[0] + ".html"):
                n_html += 1
            rows.append([brand, rel, args.domain])

    with open(output_csv, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["brand", "scr_path", "domain"])
        writer.writerows(rows)

    print(f"{len(rows)} captures trouvees -> {output_csv}")
    print(f"{n_html}/{len(rows)} captures ont un .html associe "
          "(utilise par PhishIntention et PhishZoo)")
    if n_html < len(rows):
        print("NB: sans HTML, PhishIntention s'appuie sur son classifieur CRP "
              "visuel et PhishZoo compare contre toutes les marques (plus lent).")


if __name__ == "__main__":
    main()

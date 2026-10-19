"""
Genere attack/rq2_cost.pdf : TOUTES les donnees de cout RQ2 (running time,
parametres, GMACs, tokens, $/1k) avec leurs bases de mesure. Aucune nouvelle
mesure ; lit benchmark/model_costs.json, _provenance.json, *_meta.json et
analysis/rq2_cost_full.csv.

Usage : python analysis/build_rq2_cost_pdf.py
"""
import os
import csv
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "attack", "rq2_cost.pdf")
CSVP = os.path.join(REPO, "analysis", "rq2_cost_full.csv")

BLUE = colors.HexColor("#0B5C8A"); INK = colors.HexColor("#1A1A1A")
MUT = colors.HexColor("#5A6B77"); LIGHT = colors.HexColor("#EEF2F5")
BORD = colors.HexColor("#C8CFD5"); GREEN = colors.HexColor("#1A7A4A")
ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=12.5,
                    textColor=BLUE, spaceBefore=9, spaceAfter=4)
BODY = ParagraphStyle("B", parent=ss["Normal"], fontName="Helvetica", fontSize=8.8,
                      leading=12.4, textColor=INK, spaceAfter=4)
SM = ParagraphStyle("SM", parent=ss["Normal"], fontName="Helvetica", fontSize=7.8, leading=10)
SMB = ParagraphStyle("SMB", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=7.8, leading=10)
F = []


def P(t, st=BODY): F.append(Paragraph(t, st))
def H(t): F.append(Paragraph(t, H1))
def gap(x=3): F.append(Spacer(1, x))


def tbl(rows, widths, align_right=()):
    data = [[Paragraph(str(c), SMB if i == 0 else SM) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, hAlign="LEFT")
    style = [("GRID", (0, 0), (-1, -1), 0.4, BORD), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    for c in align_right:
        style.append(("ALIGN", (c, 1), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style)); F.append(t); gap()


rows = list(csv.DictReader(open(CSVP)))
DISP = {"phishpedia":"Phishpedia","phishintention":"PhishIntention","involution":"Involution",
        "visualphishnet":"VisualPhishNet","emd":"EMD","phishzoo":"PhishZoo",
        "vlm_gpt":"VLM-GPT","vlm_grok":"VLM-Grok","vlm_claude":"VLM-Claude",
        "vlm_gemini":"VLM-Gemini","vlm_qwen":"VLM-Qwen (local)"}
MODEL = {"vlm_gpt":"openai/gpt-4o","vlm_grok":"x-ai/grok-4.5",
         "vlm_claude":"anthropic/claude-sonnet-4.5","vlm_gemini":"google/gemini-2.5-pro",
         "vlm_qwen":"qwen2.5vl:7b (Ollama, Q4_K_M)"}

# ---- titre
P("<b>RQ2 — Cout de detection : donnees completes</b>",
  ParagraphStyle("T", parent=ss["Title"], fontSize=15, textColor=BLUE, spaceAfter=2))
P("Toutes les dimensions de cout (running time, parametres, GMACs, tokens, $/1k) "
  "et leurs bases de mesure. Aucune nouvelle mesure : valeurs lues de "
  "<font face='Courier'>benchmark/model_costs.json</font>, "
  "<font face='Courier'>data/bench_full/results/_provenance.json</font> et "
  "<font face='Courier'>*_meta.json</font>. Donnees brutes : "
  "<font face='Courier'>analysis/rq2_cost_full.csv</font>.", MUT and BODY)

# ---- Table 1 : reference-based
H("1. Detecteurs a reference (compute + latence ; pas de tokens)")
ref = [r for r in rows if r["family"] == "reference"]
ref = sorted(ref, key=lambda r: float(r["s_per_site"]))
t = [["Config", "s/site", "Params (M)", "GMACs/site", "Poids (Mo)", "Cache (Mo)", "$/1k"]]
for r in ref:
    params = r["params_M"] if r["params_M"] not in ("", "0") else "— (non-neuronal)"
    g = r["gmacs_per_site"] or "—"
    t.append([DISP[r["config"]], r["s_per_site"], params, g, r["weights_MB"], r["cache_MB"], "0"])
tbl(t, [30*mm, 16*mm, 26*mm, 24*mm, 22*mm, 22*mm, 14*mm], align_right=(1,2,3,4,5,6))
P("<b>GMACs</b> : convention GMACs (1 MAC = 1 multiplication-accumulation), mesures "
  "historiques du 2026-08-05 (fvcore / paddle.flops / profileur TF divise par 2), "
  "SANS nouvelle passe de profilage. Le Faster-RCNN partage represente ~96% des "
  "GMACs de Phishpedia, PhishIntention et Involution (d'ou ~286-296 quasi identiques). "
  "<b>PhishIntention 292,3 = MINORANT</b> (GMACs du modele OCR non comptes). "
  "<b>EMD</b> ~0,15 (9530 comparaisons de signatures 20x20, non-neuronal, 0 parametre). "
  "<b>PhishZoo</b> : GMACs non exprimables de facon comparable (SIFT + FLANN sur "
  "~1300 logos candidats, data-dependent).")

# ---- Table 2 : VLM
H("2. Vision-language models (tokens + latence ; pas de GMACs)")
vlm = [r for r in rows if r["family"] == "vlm"]
vlm = sorted(vlm, key=lambda r: float(r["usd_per_1k"]))
t = [["Config", "Modele", "s/site", "Params", "Tok in", "Tok out", "$/1k"]]
for r in vlm:
    params = "8,29 G (8292 M, vision incluse)" if r["config"] == "vlm_qwen" else "API (n/a)"
    cost = "<font color='#1A7A4A'><b>0 (local)</b></font>" if r["config"] == "vlm_qwen" else f"<b>{r['usd_per_1k']}</b>"
    t.append([DISP[r["config"]], MODEL[r["config"]], r["s_per_site"], params,
              r["tok_in"], r["tok_out"], cost])
tbl(t, [26*mm, 42*mm, 15*mm, 30*mm, 16*mm, 16*mm, 16*mm], align_right=(2,4,5,6))
P("<b>Tokens</b> : les 4 VLM d'API = <b>estimation sur echantillon de 12 pages</b> "
  "(accumulateur d'usage de bench_vlm.py) ; Qwen = mesure sur le <b>corpus entier "
  "(696 pages)</b>. <b>$/1k</b> = (tok_in x prompt + tok_out x completion) / 1e6 x 1000. "
  "Gemini est le plus cher par ses <b>432 tokens de raisonnement en sortie</b>, pas "
  "par son tarif. Qwen local (Ollama) = <b>0 $</b>, aucune donnee ne quitte la machine.")

# ---- Table 3 : tarifs
H("3. Tarifs API (base du calcul $/1k)")
tbl([["Modele", "$/M prompt", "$/M completion"],
     ["anthropic/claude-sonnet-4.5", "3.00", "15.00"],
     ["openai/gpt-4o", "2.50", "10.00"],
     ["google/gemini-2.5-pro", "1.25", "10.00"],
     ["x-ai/grok-4.5", "2.00", "6.00"]],
    [60*mm, 30*mm, 32*mm], align_right=(1,2))
P("Releve OpenRouter du <b>2026-08-05</b> "
  "(<font face='Courier'>model_costs.json / api_pricing_usd_per_million_tokens</font>). "
  "Ce sont des <b>estimations experimentales a une date, pas des prix courants</b>.")

# ---- Table 4 : latence detail + caveat
H("4. Latence (running time) — base de mesure")
tbl([["Bloc", "Source", "n"],
     ["Reference (5) + 4 VLM d'API", "somme des blocs de _provenance.json / n", "696"],
     ["PhishZoo, Qwen", "*_meta.json (inference_time_s / n_samples)", "696"]],
    [55*mm, 80*mm, 16*mm])
P("<b>Valeurs actuelles qui REMPLACENT le manuscrit</b> : PhishZoo <b>10,89</b> "
  "s/site (etait 5,22), Qwen <b>14,94</b> (etait 8,86), EMD <b>11,24</b> (etait 8,48). "
  "Latence locale = <b>CPU seul</b> (Apple M3 Max, 14 coeurs, 96 Go) ; latence API = "
  "<b>aller-retour reseau</b>. Les deux ne sont PAS comparables entre familles — "
  "n'utiliser la latence qu'a l'interieur d'un meme bloc (local vs local, API vs API). "
  "Une seule execution, <b>aucune repetition</b> -> pas de variance.")

# ---- Points structurels
H("5. Faits structurels (pour la redaction RQ2)")
P("1. <b>Le detecteur d'objets, pas le matcher, domine le compute reference</b> : "
  "le Faster-RCNN partage = ~96% des GMACs ; l'etage de matching qui distingue "
  "Phishpedia / PhishIntention / Involution est comparativement gratuit. "
  "VisualPhishNet (sans detecteur d'objets, un seul passage) coute ~19x moins de "
  "compute (15,4 GMACs).")
P("2. <b>Ce sont les tokens de SORTIE, pas le tarif, qui fixent la facture VLM</b> : "
  "Gemini 6,31 $/1k a cause de 432 tokens de raisonnement, contre 30-102 pour les "
  "autres. Levier direct = reduire les tokens de sortie.")
P("3. <b>Trois dimensions qui divergent</b> : le moins cher en GMACs n'est pas le "
  "moins cher en latence (EMD 0,15 GMACs mais 11,24 s/site, boucles Python non "
  "vectorisees) ; le tarif le plus eleve (Claude) n'est pas le plus cher par page "
  "(Gemini). Reporter les trois separement.")

# ---- limites
H("6. Limites et champs non disponibles")
P("- <b>Tokens API = 12 pages seulement</b> : Grok surtout expose (mesure "
  "independante sur 168 pages : 154 tokens de sortie contre 102 estimes, soit +51%). "
  "Recomputer sur le corpus entier ou reporter comme estimation d'echantillon (n=12).")
P("- <b>GMACs = mesures historiques</b> (2026-08-05), sans nouvelle passe. "
  "PhishIntention est un minorant (OCR non compte). PhishZoo n'a pas de GMACs.")
P("- <b>Threshold sweep / cascade</b> : NON recalcules ici (les valeurs de cascade "
  "du manuscrit ne sont pas re-executees ; la cascade PhishIntention-abstain n'est "
  "pas reportee car fondee sur des sorties sans score inexpliquees).")
P("- <b>AUC de cout</b> : sans objet. Aucune AUC n'est reconstruite dans ce document.")


def foot(cv, doc):
    cv.saveState(); cv.setFont("Helvetica", 7); cv.setFillColor(MUT)
    cv.drawString(18*mm, 10*mm, "RQ2 — donnees de cout (mesures existantes, aucune nouvelle passe)")
    cv.drawRightString(A4[0]-18*mm, 10*mm, f"p. {doc.page}"); cv.restoreState()


SimpleDocTemplate(OUT, pagesize=A4, leftMargin=16*mm, rightMargin=16*mm,
                  topMargin=14*mm, bottomMargin=14*mm, title="RQ2 cost data").build(
    F, onFirstPage=foot, onLaterPages=foot)
print(f"{OUT}  ({os.path.getsize(OUT)//1024} Ko)")

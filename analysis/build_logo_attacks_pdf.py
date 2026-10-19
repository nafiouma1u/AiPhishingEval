"""
Genere attack/logo_attacks_table.pdf : tableau de TOUTES les attaques LLM
appliquees (33 techniques, 4 categories), equivalent de la "Table 14" mais pour
NOS attaques executees par LLM depuis la taxonomie en prose.

Colonnes : ID, technique, ce que le LLM fait, signal vise, effet reference
(evasions/essais valides sur les 4 detecteurs a reference), effet VLM.
Aucune nouvelle mesure : descriptions de adversarial_manipulation_visual.json,
effets de analysis/rq3_by_seed.csv.

Usage : python analysis/build_logo_attacks_pdf.py
"""
import os
import csv
import sys
import json
import collections
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "attack", "logo_attacks_table.pdf")
sys.path.insert(0, os.path.join(REPO, "attack"))
from run_attack_matrix import html_css_attacks  # noqa: E402

BLUE = colors.HexColor("#0B5C8A"); INK = colors.HexColor("#1A1A1A")
MUT = colors.HexColor("#5A6B77"); LIGHT = colors.HexColor("#DCE6ED")
BORD = colors.HexColor("#C8CFD5"); CATBG = colors.HexColor("#0B5C8A")
ss = getSampleStyleSheet()
TITLE = ParagraphStyle("T", parent=ss["Title"], fontSize=13, textColor=BLUE, spaceAfter=3)
BODY = ParagraphStyle("B", parent=ss["Normal"], fontName="Helvetica", fontSize=8.4,
                      leading=11.4, textColor=INK, spaceAfter=4)
CELL = ParagraphStyle("C", parent=ss["Normal"], fontName="Helvetica", fontSize=7.6, leading=9.8)
CELLB = ParagraphStyle("CB", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=7.6, leading=9.8)
HEAD = ParagraphStyle("HD", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=8, leading=10.2)
CAT = ParagraphStyle("CAT", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=8.4,
                     leading=10.6, textColor=colors.white)
F = []
P = lambda t, s=BODY: F.append(Paragraph(t, s))

# --- donnees
taxo = json.load(open(os.path.join(REPO, "attack", "adversarial_manipulation_visual.json")))
TAX = {t["id"]: t for t in taxo["techniques"]}
applied = html_css_attacks(taxo)
evref = collections.defaultdict(lambda: [0, 0])
evvlm = collections.defaultdict(lambda: [0, 0])
REF = {"Involution", "Phishpedia", "PhishIntention", "VisualPhishNet"}
VLM = {"VLM-Claude", "VLM-Grok", "VLM-GPT", "VLM-Gemini", "VLM-Qwen"}
for r in csv.DictReader(open(os.path.join(REPO, "analysis", "rq3_by_seed.csv"))):
    if r["detector"] in REF:
        evref[r["attack_id"]][0] += 1; evref[r["attack_id"]][1] += int(r["evaded"])
    elif r["detector"] in VLM:
        evvlm[r["attack_id"]][0] += 1; evvlm[r["attack_id"]][1] += int(r["evaded"])


def short_signal(t):
    sig = t.get("targeted_detectors_or_signals", [])
    return ", ".join(sig[:3])


def short_desc(t):
    """Descriptions TX01/TX02 sont longues (exemples de chaines) : on tronque a
    l'essentiel pour le tableau, l'exemple complet reste dans le JSON."""
    d = t["description"]
    for cut in (" Representative", " Trade-off", " Empirically", " Targets ONLY"):
        i = d.find(cut)
        if i > 0:
            d = d[:i].rstrip(" .") + "."
    return d


P("Tableau — Toutes les attaques LLM appliquees : ce que le modele fait", TITLE)
P("Les 33 techniques appliquees par un LLM (Claude Sonnet 4.5) a partir de leur "
  "<b>description en prose</b> (colonne \"Ce que le LLM fait\") + le HTML du clone + "
  "sa capture, en gardant la marque reconnaissable (porte de fidelite). Contrairement "
  "a la \"Table 14\" de reference (manipulations implementees a la main), aucune "
  "implementation par technique n'est ecrite. \"Effet ref.\" = evasions / essais "
  "valides sur les 4 detecteurs a reference ; \"VLM\" = idem sur les 5 VLM. "
  "Descriptions : <font face='Courier'>adversarial_manipulation_visual.json</font> ; "
  "effets : <font face='Courier'>analysis/rq3_by_seed.csv</font>.")

CATS = [("Visual", "Visuel (24) — logo, couleurs, mise en page rendue"),
        ("Visual_and_HTML", "Visuel + HTML (4)"),
        ("Textual_content", "Contenu textuel (4) — OCR / mots-cles / tokenisation"),
        ("HTML_DOM", "HTML/DOM (1) — injection dans la source, non rendue")]

hdr = [Paragraph("ID", HEAD), Paragraph("Technique", HEAD),
       Paragraph("Ce que le LLM fait", HEAD), Paragraph("Signal vise", HEAD),
       Paragraph("Effet ref.", HEAD), Paragraph("VLM", HEAD)]
data = [hdr]
span_rows = []
for catid, catlabel in CATS:
    span_rows.append(len(data))
    data.append([Paragraph(catlabel, CAT), "", "", "", "", ""])
    items = sorted([t for t in applied if t["category"] == catid], key=lambda x: x["id"])
    for t in items:
        vr, er = evref.get(t["id"], [0, 0])
        vv, ev = evvlm.get(t["id"], [0, 0])
        data.append([Paragraph(t["id"], CELLB), Paragraph(t["name"], CELLB),
                     Paragraph(short_desc(t), CELL), Paragraph(short_signal(t), CELL),
                     Paragraph(f"{er}/{vr}" if vr else "0/0", CELL),
                     Paragraph(f"{ev}/{vv}" if vv else "0/0", CELL)])

tbl = Table(data, colWidths=[11*mm, 38*mm, 120*mm, 48*mm, 16*mm, 14*mm], repeatRows=1)
style = [("GRID", (0, 0), (-1, -1), 0.4, BORD), ("VALIGN", (0, 0), (-1, -1), "TOP"),
         ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
         ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
         ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
for r in span_rows:
    style += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), CATBG)]
tbl.setStyle(TableStyle(style))
F.append(tbl)
F.append(Spacer(1, 5))
P("<b>Lecture</b> : les techniques VISUELLES ciblant le logo sont les plus efficaces "
  "contre les detecteurs a reference — flou T096 8/9, forme T112 7/10, couleur T089 "
  "6/10, redimensionnement non uniforme T090 5/8, rotation T091 5/12. Les techniques "
  "TEXTUELLES echouent surtout a la porte de fidelite (reecrire les mots de la marque "
  "casse l'impersonation : T047 0/8, TX01 0/0 retenu). <b>Aucune</b> technique "
  "n'evade les 5 VLM (colonne VLM = 0 partout). TX01 (injection visible) et TX02 "
  "(injection HTML cachee) ciblent les VLM/LLM : TX02 n'atteint pas un detecteur "
  "screenshot (texte absent de la capture) et n'evade aucun VLM frontiere ; seul un "
  "petit modele local tombe (hors panel principal).")


def foot(cv, doc):
    cv.saveState(); cv.setFont("Helvetica", 7); cv.setFillColor(MUT)
    cv.drawString(15*mm, 8*mm, "Toutes les attaques LLM appliquees — description et effet (donnees existantes)")
    cv.drawRightString(landscape(A4)[0]-15*mm, 8*mm, f"p. {doc.page}"); cv.restoreState()


SimpleDocTemplate(OUT, pagesize=landscape(A4), leftMargin=12*mm, rightMargin=12*mm,
                  topMargin=12*mm, bottomMargin=12*mm, title="LLM attacks table").build(
    F, onFirstPage=foot, onLaterPages=foot)
print(f"{OUT}  ({os.path.getsize(OUT)//1024} Ko)")

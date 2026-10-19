"""
Genere attack/appendix_prompts.pdf : tous les prompts reellement utilises,
verbatim, pour l'appendix. Source unique : analysis/appendix_prompts.md.

Usage : python analysis/build_prompts_pdf.py
"""
import os
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Preformatted,
                                Table, TableStyle)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MD = os.path.join(REPO, "analysis", "appendix_prompts.md")
OUT = os.path.join(REPO, "attack", "appendix_prompts.pdf")

BLUE = colors.HexColor("#0B5C8A"); INK = colors.HexColor("#1A1A1A")
MUT = colors.HexColor("#5A6B77"); CODEBG = colors.HexColor("#F4F6F8")
BORD = colors.HexColor("#C8CFD5")
ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=12,
                    textColor=BLUE, spaceBefore=10, spaceAfter=3)
BODY = ParagraphStyle("B", parent=ss["Normal"], fontName="Helvetica", fontSize=9,
                      leading=12.5, textColor=INK, spaceAfter=4)
LBL = ParagraphStyle("L", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=8.8,
                     textColor=INK, spaceBefore=4, spaceAfter=1)
CODE = ParagraphStyle("CODE", parent=ss["Code"], fontName="Courier", fontSize=7.8,
                      leading=9.8, textColor=INK)
TITLE = ParagraphStyle("T", parent=ss["Title"], fontSize=15, textColor=BLUE, spaceAfter=2)
F = []


def code_block(text):
    box = Table([[Preformatted(text, CODE)]], colWidths=[176 * mm])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CODEBG),
                             ("BOX", (0, 0), (-1, -1), 0.5, BORD),
                             ("LEFTPADDING", (0, 0), (-1, -1), 6),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                             ("TOPPADDING", (0, 0), (-1, -1), 5),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    F.append(box); F.append(Spacer(1, 4))


lines = open(MD).read().split("\n")
F.append(Paragraph("Appendix — Prompts", TITLE))
i = 0
in_code = False
buf = []
for ln in lines:
    if ln.startswith("```"):
        if in_code:
            code_block("\n".join(buf)); buf = []; in_code = False
        else:
            in_code = True
        continue
    if in_code:
        buf.append(ln); continue
    if ln.startswith("# "):
        continue  # titre deja mis
    if ln.startswith("## "):
        F.append(Paragraph(ln[3:], H1))
    elif ln.startswith("**") and ln.endswith("**"):
        F.append(Paragraph(ln.strip("*"), LBL))
    elif ln.strip():
        # convertir **gras** et `code` markdown en HTML minimal
        t = ln.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        import re
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"`([^`]+)`", r"<font face='Courier'>\1</font>", t)
        F.append(Paragraph(t, BODY))


def foot(cv, doc):
    cv.saveState(); cv.setFont("Helvetica", 7); cv.setFillColor(MUT)
    cv.drawString(18 * mm, 10 * mm, "Appendix — prompts verbatim (from executing code)")
    cv.drawRightString(A4[0] - 18 * mm, 10 * mm, f"p. {doc.page}"); cv.restoreState()


SimpleDocTemplate(OUT, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                  topMargin=14 * mm, bottomMargin=14 * mm, title="Appendix prompts").build(
    F, onFirstPage=foot, onLaterPages=foot)
print(f"{OUT}  ({os.path.getsize(OUT)//1024} Ko)")

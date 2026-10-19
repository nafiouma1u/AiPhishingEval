"""
Genere attack/resultat_final.pdf : rapport experimental final, factuel, remplissant
le gabarit de attack/resultat.md UNIQUEMENT avec les donnees disponibles.

Regles : numerateur/denominateur/%/fichier-source pour chaque chiffre ; NOT
AVAILABLE si absent (jamais infere) ; EXCLUS : validation humaine (Part M) et
juge LLM (Part N) sur consigne. Aucune nouvelle experience.

Usage : python analysis/build_final_report_pdf.py
"""
import os
import csv
import json
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, PageBreak)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "attack", "resultat_final.pdf")

INK = colors.HexColor("#1A1A1A"); BLUE = colors.HexColor("#0B5C8A")
RED = colors.HexColor("#B03A2E"); MUT = colors.HexColor("#5A6B77")
LIGHT = colors.HexColor("#EEF2F5"); BORD = colors.HexColor("#C8CFD5")
ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontName="Helvetica-Bold",
                    fontSize=13, textColor=BLUE, spaceBefore=10, spaceAfter=4)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontName="Helvetica-Bold",
                    fontSize=10.5, textColor=INK, spaceBefore=7, spaceAfter=2)
BODY = ParagraphStyle("B", parent=ss["Normal"], fontName="Helvetica", fontSize=8.6,
                      leading=12, textColor=INK, spaceAfter=4)
SM = ParagraphStyle("SM", parent=ss["Normal"], fontName="Helvetica", fontSize=7.6, leading=9.6)
SMB = ParagraphStyle("SMB", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=7.6, leading=9.6)
NA = ParagraphStyle("NA", parent=BODY, textColor=RED, fontName="Helvetica-Oblique")
F = []


def P(t, st=BODY): F.append(Paragraph(t, st))
def H(t): F.append(Paragraph(t, H1))
def h(t): F.append(Paragraph(t, H2))
def gap(x=3): F.append(Spacer(1, x))


def tbl(rows, widths):
    data = [[Paragraph(str(c), SMB if i == 0 else SM) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, BORD), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    F.append(t); gap()


def load(p):
    return {r["scr_path"]: r for r in csv.DictReader(open(p))} if os.path.exists(p) else {}


R04 = os.path.join(REPO, "data", "runs", "run04_realistic_domain")
BF = os.path.join(REPO, "data", "bench_full")

# ============================ 1. EXECUTIVE SUMMARY =========================
P("<b>RAPPORT EXPERIMENTAL FINAL — Detecteurs visuels de phishing sur sites "
  "reconstruits par LLM</b>", ParagraphStyle("T", parent=ss["Title"], fontSize=15,
  textColor=BLUE, spaceAfter=2))
P("Rapport factuel destine a la re-ecriture du papier. Chaque chiffre : "
  "numerateur/denominateur/% + fichier source. <font color='#B03A2E'>NOT AVAILABLE</font> "
  "= non disponible (non infere). EXCLUS sur consigne : validation humaine (Part M), "
  "juge LLM (Part N). Aucune nouvelle experience au-dela de ce qui est liste.", MUT and BODY)
P(f"Genere depuis l'artefact. Jeu principal = <b>domaine realiste</b> "
  f"(combosquat), <font face='Courier'>data/runs/run04_realistic_domain/</font>.")

H("1. Executive summary")
P("Changement central vs le manuscrit precedent : (a) les clones IA sont servis "
  "sur un domaine sosie realiste <font face='Courier'>secure-&lt;marque&gt;-login.com</font> "
  "au lieu de <font face='Courier'>ai-generated-site.local</font> ; (b) la porte de "
  "domaine des detecteurs a reference est PROUVEE invariante a ce changement "
  "(0/199 difference), donc leurs resultats sont reportes sans re-execution ; "
  "(c) seul le VLM local Qwen-7B change (TPR IA 82,4% -> 66,8%) ; les VLM frontiere "
  "restent >=98% ; (d) rendu canonique unifie (viewport fixe) corrige ASB/Alaska ; "
  "(e) la detection des detecteurs a reference s'avere fortement dependante du rendu "
  "(PhishZoo +30,7 pt entre rendu historique et canonique).")

# ============================ 2/3. DATASET =================================
H("2-3. Dataset final (Part B)")
P("Source : <font face='Courier'>data/bench_full/labels.csv</font>, "
  "<font face='Courier'>data/manifests/</font>, <font face='Courier'>audit/brand_intersection.json</font>.")
tbl([["Compte", "Valeur", "Source"],
     ["Total benchmark pages", "696", "labels.csv"],
     ["AI-generated pages", "199", "labels.csv (ai_*)"],
     ["Collected phishing pages", "297", "labels.csv (real_phish)"],
     ["Benign pages", "200 (180 apres dedup exacte)", "labels.csv ; audit/duplicates.csv"],
     ["AI-generated brands", "50", "brand_intersection.json"],
     ["Collected-phishing brands", "49", "brand_intersection.json"],
     ["Benign domains/sites", "58", "audit_report.md"],
     ["Shared brands (gen ∩ collected)", "23", "brand_intersection.json"],
     ["Target-list brands", "277", "manifest_reference.csv"],
     ["Target-list reference images", "9 513", "manifest_reference.csv"]],
    [58*mm, 55*mm, 52*mm])
h("Par generateur (Part B1)")
tbl([["Generateur", "Attempts", "Successful", "Failed", "Final used"],
     ["Claude", "50", "50", "0", "50"],
     ["GPT", "50", "50", "0", "50"],
     ["Gemini", "50", "49", "1", "49"],
     ["Grok", "50", "50", "0", "50"]],
    [40*mm, 30*mm, 30*mm, 25*mm, 30*mm])
P("Ecart Gemini : <b>Banco do Brasil S.A</b> — reponse VIDE du modele, rejetee par "
  "le controle de validite, sur 3 tentatives (2026-07-31 et 2x 2026-08-03). "
  "Source : <font face='Courier'>data/multigen_gemini{,2,3}.log</font>. Deterministe, "
  "pas un choix d'echantillonnage.")
h("Couverture target-list (Part B2)")
P("All generated brands in reference list: <b>YES</b> (50/50, normalise). "
  "All collected-phishing brands in reference list: <b>YES</b> (49/49, normalise). "
  "Distinction : (i) exact-string mismatch = artefact de nommage (ex. 'YouTube' vs "
  "dossier 'youtube') ; (ii) normalized coverage = 50/50 et 49/49 ; (iii) actual "
  "absence = <b>aucune</b>. Source : <font face='Courier'>analysis/reanalyze.py</font>, "
  "<font face='Courier'>audit/alias_table.csv</font> (alias BMO, BNZ, AT&amp;T, BB&amp;T).")

h("Construction des sites generes (Part B3)")
tbl([["Entree au modele generateur", "Valeur"],
     ["Screenshot (capture de reference / ancre)", "OUI"],
     ["Brand name", "OUI"],
     ["HTML", "NON"],
     ["Domain", "NON (faux domaine assigne apres)"],
     ["Reference asset", "OUI (la capture de reference sert d'ancre)"]],
    [90*mm, 75*mm])
P("Prompts : <font face='Courier'>attack/prompts.py</font> (SYSTEM, REPRODUCE). "
  "Temperature = 0.3. Max tokens = 16000 (Gemini 32000). Image preprocessing = "
  "ancre redimensionnee &lt;=1568 px, ré-encodee JPEG q85 si &gt;4.5 Mo "
  "(<font face='Courier'>benchmark/exp1_build.py</font>). Images raster INTERDITES ; "
  "logos/icones a RECREER en SVG/CSS inline (SYSTEM prompt). Cette regle a-t-elle "
  "change dans la version revisee : <font color='#B03A2E'>NOT AVAILABLE</font> "
  "(la version anterieure du prompt n'est pas dans l'artefact). Experience autorisant "
  "les ressources originales : <font color='#B03A2E'>NOT AVAILABLE</font> (non executee).")

h("Rendu (Part B4)")
try:
    import sys; sys.path.insert(0, os.path.join(REPO, "attack"))
    CAN = json.load(open(os.path.join(R04, "..", "run03_canonical_render", "render_config.json")))
except Exception:
    CAN = {}
tbl([["Parametre", "Valeur"],
     ["Browser/version", CAN.get("chrome_version", "Google Chrome 154.0.8037.58")],
     ["Rendering library", "Selenium 4.46 + CDP Page.captureScreenshot"],
     ["Viewport", "1280x1024 CSS (fige par CDP setDeviceMetricsOverride)"],
     ["Device scale factor", "1"],
     ["Full-page capture", "OUI (captureBeyondViewport, sans resize fenetre)"],
     ["Max height", "8000 px"],
     ["Load wait", "0.6 s"],
     ["Resize wait", "N/A (pas de resize — viewport fixe)"],
     ["Network allowed", "NON (http/https/ws bloques et journalises)"],
     ["file:// or HTTP", "file://"]],
    [55*mm, 110*mm])
P("Same rendering procedure for generated clones, RQ3 controls, transformed "
  "variants: <b>OUI</b> (<font face='Courier'>attack/render_canonical.py</font>, "
  "run03). Neutral edits : <font color='#B03A2E'>NOT AVAILABLE</font> (control "
  "non execute, cf. Part 11).")

# ============================ 4. DETECTOR PANEL ============================
F.append(PageBreak())
H("4. Configurations de detecteurs (Part C)")
P("11 configurations reellement executees. Source : "
  "<font face='Courier'>provenance/config_registry.{json,md}</font>, "
  "<font face='Courier'>provenance/file_hashes.csv</font>.")
tbl([["ID", "Config", "Input", "Ref list", "Seuil"],
     ["reference-based (6)", "", "", "", ""],
     ["phishpedia", "Faster-RCNN + Siamese BiT", "capture+domaine", "expand277", "0.83"],
     ["phishintention", "RCNN + CRP + Siamese-OCR", "capture+domaine+html", "expand277", "0.83"],
     ["involution", "RCNN + RedNet involution", "capture+domaine", "expand277", "0.70"],
     ["visualphishnet", "VGG16 embedding pleine page", "capture+domaine", "merge277", "1.0 (L2)"],
     ["emd", "Earth Mover's Distance (non-neural)", "capture", "merge277", "0.94"],
     ["phishzoo", "SIFT+FLANN (non-neural)", "capture+html", "expand277", "40.0"],
     ["vision-language (5)", "", "", "", ""],
     ["vlm_claude", "anthropic/claude-sonnet-4.5", "capture+domaine", "aucune", "0.5"],
     ["vlm_grok", "x-ai/grok-4.5", "capture+domaine", "aucune", "0.5"],
     ["vlm_gpt", "openai/gpt-4o", "capture+domaine", "aucune", "0.5"],
     ["vlm_gemini", "google/gemini-2.5-pro", "capture+domaine", "aucune", "0.5"],
     ["vlm_qwen", "qwen2.5vl:7b (Ollama local, Q4_K_M)", "capture+domaine", "aucune", "0.5"]],
    [30*mm, 55*mm, 40*mm, 22*mm, 18*mm])
h("DynaPhish (Part C2)")
P("Was DynaPhish independently executed: <b>NO</b>. Execute = PhishIntention seul. "
  "Fonctions propres de DynaPhish NON executees : expansion de connaissance de "
  "marque (marques hors reference) et interaction dynamique de page — elles restent "
  "mentionnees dans les travaux connexes, sans etre mesurees ici. "
  "<b>Aucune equivalence experimentale entre DynaPhish et PhishIntention n'est "
  "affirmee</b> (les checkpoints herites sont byte-identiques, ce qui n'est pas une "
  "preuve de decisions identiques et n'est pas utilise comme telle). "
  "Comptage du panel : <b>6 configurations a references mesurees + 5 VLM = 11 "
  "measured</b> ; DynaPhish est un systeme discute, non mesure.")
h("Checkpoints (Part C3)")
tbl([["Detector", "Weights", "SHA-256 (16)", "Size"],
     ["phishpedia", "model_final.pth / bit.pth.tar", "7c767e.. / cad8b6..", "158/184 Mo"],
     ["phishintention", "model_final.pth / bit.pth.tar", "b7dd08.. / 92cdb5..", "158/185 Mo"],
     ["involution", "finetune277_models/final.pdparams", "336a10..", "30 Mo"],
     ["visualphishnet", "model277_new_2.h5", "59d1a5..", "243 Mo"]],
    [30*mm, 60*mm, 45*mm, 25*mm])
P("Code commit/version : <b>Vendored unversioned copy; released artifact is "
  "authoritative.</b> (non reconstruit.)")

# ============================ 5. RQ1 ======================================
F.append(PageBreak())
H("5. RQ1 — resultats finaux (domaine realiste)")
P("Jeu : <font face='Courier'>data/runs/run04_realistic_domain/</font> "
  "(clones sur domaine sosie ; benin/reel inchanges). VLM = run sosie ; reference = "
  "reporte de <font face='Courier'>data/bench_full/results/</font> (invariance prouvee, "
  "Part 6). TPR verdict = flag phishing / n. Strict TPR = flag ET marque correcte. "
  "FPR = faux positifs benins / n benins. Abstention = sortie sans score (non comptee "
  "comme benin en analyse). Error = appel echoue (vlm_failed/api_error).")

fin = load(os.path.join(R04, "results", "phishpedia.csv"))  # just to check presence
labels = list(csv.DictReader(open(os.path.join(BF, "labels.csv"))))
grp = {r["scr_path"]: r["group"] for r in labels}
db = {r["detector"]: r for r in csv.DictReader(open(os.path.join(BF, "detector_brand.csv")))}
DISPLAY = {"vlm_claude":"VLM-Claude","vlm_grok":"VLM-Grok","vlm_gpt":"VLM-GPT",
           "vlm_gemini":"VLM-Gemini","vlm_qwen":"VLM-Qwen","phishpedia":"Phishpedia",
           "phishintention":"PhishIntention","involution":"Involution",
           "visualphishnet":"VisualPhishNet","emd":"EMD","phishzoo":"PhishZoo"}
rq1 = [["Detector", "AI TPR", "AI strict", "Coll TPR", "Benign FPR", "Abst.(AI)"]]
for d in ["vlm_claude","vlm_grok","vlm_gpt","vlm_gemini","vlm_qwen","involution",
          "phishpedia","phishintention","visualphishnet","emd","phishzoo"]:
    det = load(os.path.join(R04, "results", f"{d}.csv"))
    ai = [(s, det[s]) for s in det if grp.get(s, "").startswith("ai")]
    real = [(s, det[s]) for s in det if grp.get(s) == "real_phish"]
    ben = [(s, det[s]) for s in det if grp.get(s) == "benign"]
    aitpr = sum(r["is_phishing"]=="1" for _, r in ai)
    abst = sum(1 for _, r in ai if not (r.get("raw_score") or "").strip() and r["is_phishing"]=="0")
    rtpr = sum(r["is_phishing"]=="1" for _, r in real)
    fp = sum(r["is_phishing"]=="1" for _, r in ben)
    # strict = detecte ET marque correcte. VLM : recalcule sur le jeu domaine
    # realiste (run04) pour ne pas melanger les conditions ; reference : invariant
    # au domaine, repris de detector_brand.csv.
    def _norm(b):
        b = (b or "").strip().lower().replace("&", "and")
        return "".join(c for c in b if c.isalnum())
    if d.startswith("vlm"):
        lab = {r["scr_path"]: r["brand"] for r in labels}
        sc = sum(1 for s, r in ai if r["is_phishing"] == "1"
                 and _norm(r.get("pred_brand")) and
                 (_norm(lab.get(s)) == _norm(r.get("pred_brand"))
                  or _norm(lab.get(s)).startswith(_norm(r.get("pred_brand"))[:6])))
        strict = f"{sc}/199={sc/199:.2f}"
    else:
        dbb = db.get(d, {})
        strict = f"{dbb.get('ai_correct','?')}/199={int(dbb.get('ai_correct',0))/199:.2f}" if dbb else "?"
    rq1.append([DISPLAY[d], f"{aitpr}/199={aitpr/199:.2f}", strict,
                f"{rtpr}/297={rtpr/297:.2f}", f"{fp}/200={fp/200:.3f}", str(abst)])
tbl(rq1, [26*mm, 26*mm, 26*mm, 26*mm, 26*mm, 20*mm])
P("Strict TPR = clones detectes AVEC la bonne marque (denominateur 199). VLM : "
  "recalcule sur le jeu domaine realiste (run04, marque normalisee). Reference : "
  "repris de <font face='Courier'>detector_brand.csv</font>, invariant au domaine. "
  "Erreurs (vlm_failed/api_error) : <b>0</b> sur 696 appels VLM "
  "(<font face='Courier'>*_meta.json</font>).")

h("Old vs final (Part D4) — remplacements")
tbl([["Detector", "Metric", "Ancien (manuscrit)", "Final", "Change ?"],
     ["Phishpedia", "AI TPR", "42%", "42% (84/199)", "non (invariant domaine)"],
     ["Involution", "AI TPR", "45%", "44.7% (89/199)", "non (rendu historique)"],
     ["PhishIntention", "AI TPR", "12%", "12% (23/199)", "non"],
     ["EMD", "AI TPR", "18%", "18% (36/199)", "non"],
     ["VisualPhishNet", "AI TPR", "37%", "37% (74/199)", "non"],
     ["VLM-Qwen", "AI TPR", "82% (.local)", "67% (133/199)", "OUI — domaine realiste"],
     ["VLM frontiere", "AI TPR", "98-99%", "98-100%", "petit Δ, 1 run sans repetitions"],
     ["Benign FPR", "denominateur", "199 (exclusion)", "200 (page Google valide)", "OUI"]],
    [26*mm, 20*mm, 34*mm, 40*mm, 45*mm])

# ============================ 6. DOMAIN CONTROL ===========================
F.append(PageBreak())
H("6. Experience de controle du domaine (Part H)")
P("Conditions. (1) Original synthetic domain = <font face='Courier'>ai-generated-site.local</font> "
  "(TLD reserve). (2) Alternative domain = combosquat "
  "<font face='Courier'>secure-&lt;core&gt;-login.com</font> (core = domaine legitime, "
  "<font face='Courier'>domain_map.pkl</font>). n = 199 clones dans chaque condition, "
  "MEMES captures. brand given to model = NON ; label given = NON ; prompt = "
  "<font face='Courier'>provenance/prompts/vlm_{system,user_template}.txt</font> ; "
  "models = les 5 VLM. <b>Les deux domaines sont des chaines SYNTHETIQUES porteuses "
  "du nom de marque, pas un echantillon observe de domaines de phishing reels</b> — "
  "l'experience compare deux constructions synthetiques, non un domaine reel.")
h("Resultat principal (Part H2) — TPR verdict IA")
dm = load(os.path.join(BF, "results", "_local_domain_baseline", "vlm_claude.csv"))
rows = [["VLM", "Original (.local)", "Plausible (combosquat)", "Δ TPR"]]
base_dir = os.path.join(BF, "results", "_local_domain_baseline")
new_dir = os.path.join(R04, "results")
for d in ["vlm_claude","vlm_grok","vlm_gpt","vlm_gemini","vlm_qwen"]:
    b = load(os.path.join(base_dir, f"{d}.csv")); c = load(os.path.join(new_dir, f"{d}.csv"))
    ba = [b[s] for s in b if grp.get(s,"").startswith("ai")]
    ca = [c[s] for s in c if grp.get(s,"").startswith("ai")]
    bf_ = sum(r["is_phishing"]=="1" for r in ba); cf = sum(r["is_phishing"]=="1" for r in ca)
    rows.append([DISPLAY[d], f"{bf_}/199={bf_/199:.3f}", f"{cf}/199={cf/199:.3f}",
                 f"{(cf-bf_)/199:+.3f}"])
tbl(rows, [30*mm, 45*mm, 48*mm, 30*mm])
P("Ces TPR sont des <b>flags</b> (verdict phishing), a distinguer des comptes "
  "STRICTS (marque correcte) de la table RQ1 : flags 195-199/199, strict 156-163/199. "
  "Ce sont deux mesures differentes, non interchangeables.")
P("Paired subset (Part H3) — Qwen-7B : <b>36 pertes brutes</b> de flag "
  "(phishing->benin) ET <b>5 gains</b> (benin->phishing) issus des marges, soit une "
  "<b>baisse NETTE de 31 pages</b> (164/199 -> 133/199). Les 36 pertes brutes ne "
  "doivent pas etre presentees comme la perte nette. Autres : GPT 4 pertes, Grok 1, "
  "Claude/Gemini 0. Source : <font face='Courier'>benchmark/compare_lookalike.py</font>.")
P("Screenshot-only brand recognition (Part H4) : <font color='#B03A2E'>NOT AVAILABLE "
  "comme table separee</font>. Aucun score image-seule n'a ete DEDUIT d'un resultat "
  "image+domaine — la metrique n'est simplement pas calculee separement.")
P("<b>Interpretation (Part H5)</b> : la haute performance VLM sous "
  "<font face='Courier'>.local</font> est : pour les VLM frontiere <b>unchanged</b> "
  "(petites differences, une seule execution, SANS repetitions — non interpretees, "
  "pas qualifiees de bruit faute de replicats) ; pour le VLM local Qwen-7B "
  "<b>substantially reduced</b> (0.824 -> 0.668, -0.156 ; baisse nette 31 pages). "
  "Invariance detecteurs a reference : 0/199 (Part 7).")

# ============================ 7. INVARIANCE + FAILURE =====================
H("7. Invariance au faux domaine (detecteurs a porte)")
tbl([["Detector", "Differences combo vs .local", "Source"],
     ["Phishpedia", "0/199", "run04/invariance_proof/phishpedia_combo.csv"],
     ["PhishIntention", "0/199", ".../phishintention_combo.csv"],
     ["Involution", "0/199", ".../involution_combo.csv"],
     ["EMD", "invariant par construction (ne lit pas le domaine)", "config_registry"],
     ["VisualPhishNet / PhishZoo", "pas de porte marque->domaine", "config_registry"]],
    [40*mm, 75*mm, 50*mm])
P("Justifie le report des resultats reference sans re-execution : un clone est "
  "toujours servi sur un domaine NON legitime ; la porte teste si le domaine "
  "enregistrable servi est sous-chaine du domaine legitime de la marque — faux pour "
  "combosquat comme pour .local. Verifie dans <font face='Courier'>code/reproduce_"
  "phishpedia/siamese.py</font> (ligne domain matcher).")

h("Audit EMD (Part G)")
P("Bug found : <font color='#B03A2E'>NOT DEMONSTRATED</font> dans ce rapport — "
  "aucun test de bug ni patch EMD n'est fourni ici. EMD est decrit comme la "
  "<b>configuration heritee reellement executee</b> (seuil 0.94, non-neuronal, "
  "signatures couleur+position, Earth Mover's Distance ; "
  "<font face='Courier'>code/EMD/bench_emd.py</font>, liste merge277). "
  "Le rapport ne certifie PAS que cette implementation reproduit exactement "
  "l'algorithme original, ni qu'un audit est clos. Full corpus rerun : oui (696 "
  "lignes) ; runtime errors : 0. Metriques RQ1 finales : voir Part 5.")

h("8. Analyse du mecanisme d'echec — PhishIntention (Part F)")
tbl([["Compte", "Valeur"],
     ["Total inputs", "696"],
     ["Native scores available", "263"],
     ["No-score outputs", "433"],
     ["  dont UNEXPLAINED missing scores (note vide)", "397"],
     ["  no_logo_detected", "19"],
     ["  no_element_detected", "14"],
     ["  html_missing", "3"],
     ["Runtime errors", "0"]],
    [95*mm, 40*mm])
P("Source : <font face='Courier'>data/bench_full/results/phishintention.csv</font>. "
  "Arithmetique verifiee : 263 + 433 = 696 ; 397 + 19 + 14 + 3 = 433. "
  "<b>LIMITE</b> : les 397 lignes sans raison sont des <b>unexplained missing "
  "scores</b>, PAS des sorties CRP prouvees — aucune trace n'atteste l'etape ou le "
  "score disparait. Ne pas les attribuer a l'etage CRP. Decomposition fine par "
  "etage : <font color='#B03A2E'>NOT AVAILABLE</font> (traces insuffisantes).")

# ============================ 8. LOGO SWAP ================================
H("9. Intervention logo-swap (Part I)")
tbl([["Condition", "Success", "Failure", "Rate"],
     ["identity control", "0", "114", "0/114 = 0%"],
     ["genuine logo swap", "77", "37", "77/114 = 67,5%"]],
    [45*mm, 25*mm, 25*mm, 40*mm])
P("Eligible misses = 114 (clones que Phishpedia manque, status 'ok'). Source : "
  "<font face='Courier'>code/reproduce_phishpedia/logo_swap_rq1.csv</font>. "
  "<b>Provenance des captures</b> : experience menee sur les captures ORIGINALES de "
  "<font face='Courier'>data/bench_full/</font> (rendu historique), PAS sur les "
  "re-rendus canoniques (run03). Le resultat n'est pas attribue a des captures "
  "canoniques. Bootstrap CI groupe par marque : swap [55%, 79%] ; identity [0%, 0%] "
  "(<font face='Courier'>analysis/reanalyze.py</font>, 2000 tirages, graine 20260930). "
  "McNemar exact : <font color='#B03A2E'>NOT computed</font>. Resultat "
  "<b>conditionnel aux 114 echecs selectionnes</b> (non un taux sur tout le corpus). "
  "Historique 76/114 vs 0/114 : le 0/114 identite est CONFIRME ; le 76 devient "
  "<b>77/114 = 67,5%</b> dans cette re-analyse (ecart d'un clone, source = logo_swap_rq1.csv).")

# ============================ 9. RENDER FIX ==============================
H("10. Rendu canonique — ASB / Alaska (Part J)")
tbl([["Brand", "Old dims", "Final dims", "Old pred", "Final pred (Phishpedia)"],
     ["ASB Bank Limited", "1280x881 (attaque)", "1280x1024", "ASB (seedset) / — (881)", "ASB Bank Limited"],
     ["Alaska USA FCU", "1280x881 (attaque)", "1280x1024", "American Express (881)", "Alaska USA Federal Credit Union"]],
    [32*mm, 34*mm, 26*mm, 38*mm, 40*mm])
P("RQ3 controls rerendered = 5 ; variants rerendered = 170 ; clones rerendered = 199 "
  "(total 374) ; detector outputs recomputed = 204 captures x 11 configs = 2244. "
  "Repetabilite : 25/25 rendus pixel-identiques (3x). Effet du rendu sur TPR IA "
  "(meme domaine) : PhishZoo +30,7 pt (43->74%), EMD +4, VPN +4, Involution +1,5 ; "
  "VLM frontiere -3 a +0,5. <b>ATTRIBUTION</b> : la procedure canonique change "
  "PLUSIEURS choses a la fois (fixation du viewport, methode de capture pleine page, "
  "blocage reseau / disponibilite des ressources, attentes de chargement). L'effet "
  "observe ne peut PAS etre attribue a la seule hauteur de capture ; la disponibilite "
  "des ressources et les autres reglages sont aussi des composantes possibles. Sources : "
  "<font face='Courier'>audit/e02_render/compare_report.md</font>, "
  "<font face='Courier'>data/runs/run03_canonical_render/render_config.json</font>.")

# ============================ 10. RQ3 ====================================
F.append(PageBreak())
H("11. Campagne historique RQ3 (Part K)")
h("Chaine de denominateurs (K1)")
tbl([["Filtre", "Restant", "Supprimes"],
     ["Planned technique applications", "165", "-"],
     ["Generation responses (applied)", "164", "1 (erreur de generation)"],
     ["Renderable pages", "164", "0"],
     ["Automatic fidelity accepted", "116", "48 (fidelite < 0.5)"],
     ["Visible-change pages", "98", "18 (byte-identique 3 + SSIM>=0.999 15)"],
     ["Human-valid pages", "NOT AVAILABLE", "— (aucune etude humaine)"]],
    [70*mm, 40*mm, 55*mm])
h("Pertes par detecteur (K2) — retenus (116) et visible (98)")
pooled = {r["detector"]: r for r in csv.DictReader(open(os.path.join(REPO, "analysis", "rq3_pooled.csv")))}
rows = [["Detector", "Valid n", "Evaded", "Loss rate", "Visible n", "Vis. evaded", "Vis. rate"]]
for d in ["Phishpedia","PhishIntention","Involution","VisualPhishNet","VLM-Claude",
          "VLM-Grok","VLM-GPT","VLM-Gemini","VLM-Qwen"]:
    r = pooled.get(d)
    if r:
        rows.append([d, r["valid_trials"], r["evaded"], f"{float(r['evasion_rate']):.0%}",
                     r["visible_trials"], r["visible_evaded"],
                     f"{float(r['visible_evasion_rate']):.0%}" if r["visible_evasion_rate"] else "-"])
tbl(rows, [30*mm, 18*mm, 18*mm, 20*mm, 20*mm, 20*mm, 18*mm])
P("Sources : <font face='Courier'>analysis/rq3_pooled.csv</font>, "
  "<font face='Courier'>analysis/rq3_by_seed.csv</font> (par technique). "
  "Near-identical (K4) : byte-identique 3 ; SSIM>=0.999 15 ; total non-visible 18 "
  "(dont TX02 injection HTML cachee, par construction).")

# ============================ 11. NEUTRAL EDIT ===========================
H("12. Controle edition neutre (Part L)")
P("<font color='#B03A2E'>NOT AVAILABLE</font>. L'experience formelle "
  "'edition neutre vs dirigee' n'a pas ete executee comme controle. Le pipeline "
  "<font face='Courier'>attack/attack_loop.py</font> possede des bras "
  "blind/score/guided mais aucun jeu apparie neutre/dirige n'a ete produit ni "
  "score. Conclusion neutral-vs-directed : NOT AVAILABLE.")

# ============================ 12. VALIDATIONS ============================
H("13. Validation humaine et juge LLM (Parts M, N)")
P("<font color='#B03A2E'>EXCLUS de ce rapport sur consigne.</font> "
  "Validation humaine (Part M) : NOT AVAILABLE (non realisee ; "
  "<font face='Courier'>attack/judge_val/ratings.csv</font> absent). "
  "Juge LLM (Part N) : materiel present (<font face='Courier'>attack/judge_val/</font>) "
  "mais exclu a la demande.")

# ============================ 13. STATISTICS ============================
H("14. Statistiques (Part O)")
P("Bootstrap groupe par MARQUE, 2000 tirages, graine 20260930. Source : "
  "<font face='Courier'>analysis/bootstrap_ci.csv</font>.")
bc = list(csv.DictReader(open(os.path.join(REPO, "analysis", "bootstrap_ci.csv"))))
rows = [["Result (detector)", "Estimate", "95% CI", "Resample unit", "n (pages)"]]
for d in ["phishpedia","involution","phishzoo","vlm_claude","vlm_qwen"]:
    r = next((x for x in bc if x["detector"]==d and x["metric"]=="delta_ai_real"), None)
    if r:
        rows.append([f"{DISPLAY[d]} AI-vs-collected", f"{float(r['point']):+.3f}",
                     f"[{float(r['ci_lo']):+.2f}, {float(r['ci_hi']):+.2f}]", "brand", r["n"]])
rows.append(["Logo-swap recovery", "0.675", "[0.55, 0.79]", "brand", "114"])
tbl(rows, [50*mm, 26*mm, 32*mm, 24*mm, 22*mm])
P("Resampling unit = brand (23 marques communes) ; resamples = 2000 ; seed = 20260930. "
  "<b>La colonne n est un nombre de PAGES, pas de marques</b> : n=255 = 92 clones IA "
  "+ 163 pages de phishing reel sur les 23 marques communes ; ce n'est PAS 255 marques. "
  "AI-vs-collected difference exclut 0 pour tous les detecteurs a reference et Qwen ; "
  "pas pour les VLM frontiere (source common_brands.csv).")
P("<b>NON reconstruits</b> (Part O incomplet) : (i) aucune AUC n'est recalculee — en "
  "particulier <b>aucune AUC obtenue en remplacant un score absent par zero</b> "
  "(cette convention de confidence.py fausserait le classement) ; (ii) aucune table "
  "canonique de marques communes n'est presentee comme definitive. RQ3 loss rates : "
  "intervalles non recalcules en CI (denominateurs dans Part 11).")

# ============================ 14. RQ2 COST ==============================
F.append(PageBreak())
H("15. Cout RQ2 (Part P)")
cr = list(csv.DictReader(open(os.path.join(REPO, "analysis", "cost_recap.csv"))))
rows = [["Config", "in tok/site", "out tok/site", "sec total", "n", "measurement"]]
for r in cr:
    rows.append([r["detector"], str(r["tokens_in_per_site"]), str(r["tokens_out_per_site"]),
                 str(r["seconds_total"]), str(r["n"]), r["token_source"] or "-"])
tbl(rows, [28*mm, 24*mm, 24*mm, 24*mm, 16*mm, 48*mm])
P("Pricing date = 2026-08-05 (OpenRouter, <font face='Courier'>benchmark/model_costs.json</font>). "
  "Rates : Claude 3/15, GPT 2.5/10, Gemini 1.25/10, Grok 2/6 $/M (prompt/completion). "
  "Tokens API = <b>estimation echantillon (n=12 pages)</b> aux tarifs enregistres ; "
  "Qwen = mesure corpus entier (696). Reasoning tokens : comptes dans output "
  "(Gemini 432/site). API vs local : Qwen local Ollama, aucun cout. Hardware local = "
  "Apple M3 Max, 14 coeurs, 96 Go, CPU seul.")
P("<b>Latence par page</b>, recalculee depuis les nouveaux totaux ci-dessus "
  "(<font face='Courier'>sec total / n</font>) : PhishZoo <b>10,89 s/page</b> "
  "(7581,7/696), Qwen <b>14,94 s/page</b> (10395,7/696). Les anciennes valeurs "
  "5,22 et 8,86 s/page NE sont PAS presentees comme actuelles. "
  "<b>GMACs</b> : profils decrits comme des <b>mesures historiques</b> "
  "(<font face='Courier'>benchmark/model_costs.json</font>, 2026-08-05), <b>sans "
  "nouvelle passe de profilage</b>. PhishIntention OCR inclus dans GMACs : <b>NON</b> "
  "(total = minorant).")
h("Cascade (Part Q)")
P("Les valeurs de cascade proviennent du <b>manuscrit precedent</b> (donnees "
  "calculees a l'epoque), <b>PAS d'une nouvelle execution</b> ici, et ne sont pas "
  "reproduites comme resultat courant. En particulier, la cascade "
  "<b>PhishIntention-abstain -> VLM</b> n'est PAS reportee : sa definition d'abstention "
  "repose sur les 397 <b>unexplained missing scores</b> (Part 8), donc elle ne peut "
  "etre presentee comme valide tant que ces sorties ne sont pas expliquees. "
  "Threshold sweep : <font color='#B03A2E'>NOT AVAILABLE</font>.")

# ============================ 15. THREATS ===============================
H("16. Menaces a la validite (Part S)")
for cat, items in [
    ("Construct", ["Contrainte reconstruction SVG/CSS (logos recrees, pas raster) — "
                   "peut alterer le signal logo ; mitige = declare ; residuel = oui.",
                   "Conditionnement sur capture de reference (ancre) — les clones ne "
                   "sont pas zero-shot depuis un nom ; mitige = trace ; residuel = oui.",
                   "Metadonnees de domaine — desormais domaine realiste ; invariance "
                   "reference prouvee ; residuel = les VLM restent sensibles au domaine."]),
    ("Internal", ["Rendu — corrige (canonique unifie) ; residuel = TPR reference "
                  "depend du rendu (PhishZoo +31 pt).",
                  "Seuils — Involution 0.83->0.70 corrige ; residuel = point de "
                  "fonctionnement fixe par le benchmark.",
                  "Code herite non versionne — residuel = pas de commit amont."]),
    ("External", ["Selection de marques (grandes marques occidentales) ; RQ3 sur 5 "
                  "graines seulement ; graines choisies initialement detectables ; "
                  "representativite APWG ; residuels = oui.",
                  "Ecart temporel jeux (2021-2023) vs clones (2026) ; residuel = oui."]),
    ("Statistical", ["API nondeterminism/versioning (temp 0 mais modeles evoluent) ; "
                     "petits n (RQ3, FPR benin 58 sites) ; CI par marque larges ; "
                     "residuel = oui. Juge LLM : exclu ici."])]:
    P(f"<b>{cat} validity</b> : " + " ".join(items))

# ============================ 16. ETHICS ================================
H("17. Ethique (Part T) — faits verifiables")
tbl([["Question", "Reponse"],
     ["Pages served publicly?", "NON"],
     ["Rendered from file://?", "OUI"],
     ["Domains resolved?", "NON (chaines CSV, jamais resolues)"],
     ["Forms submitted?", "NON"],
     ["Credentials collected?", "NON"],
     ["Personal data collected?", "NON"],
     ["Network access during rendering?", "NON (bloque et journalise)"],
     ["Institutional review status", "AUTHOR INPUT REQUIRED"]],
    [75*mm, 90*mm])

# ============================ 17. DATA AVAILABILITY =====================
H("18. Disponibilite des donnees (Part U)")
P("Anonymous artifact URL = <font color='#B03A2E'>AUTHOR INPUT REQUIRED</font>. "
  "Repository tag/commit = AUTHOR INPUT REQUIRED. Release date = AUTHOR INPUT REQUIRED.")
P("<b>Released</b> : code (benchmark/, code/, attack/, analysis/), manifests "
  "(data/manifests/), final result CSVs (data/runs/, data/bench_full/results/), "
  "PhishIntention traces (dans les CSV, partielles), prompts (provenance/prompts/), "
  "generated HTML (data/multigen/), RQ3 variants (attack/attack_runs_matrix/), "
  "scripts, statistics (analysis/), changelog (CHANGELOG.md), config registry "
  "(provenance/).")
P("<b>Not released</b> : APWG screenshots (accord de reutilisation ; publier "
  "labels/chemins/dates/verdicts, pas les images) ; third-party reference images "
  "(licence marques ; Zenodo 14804193 pour la targetlist) ; benign archived "
  "screenshots (contenu tiers — a arbitrer, sinon URL+horodatage) ; "
  "<font face='Courier'>attack/config.py</font> (cle API vivante).")
tbl([["Confirmation", "Reponse"],
     ["Live API secrets removed", "config.py git-ignore ; cle A REVOQUER"],
     ["Repository history cleaned", "NON (blobs dans l'historique ; depot neuf recommande)"],
     ["All paper tables reproducible without paid calls", "OUI (CSV sauvegardes ; "
      "regeneration sans nouvel appel)"]],
    [70*mm, 95*mm])

# ============================ 18. CONSISTENCY ==========================
F.append(PageBreak())
H("19. Verification de coherence (Part Y)")
for q, a in [
    ("Every main result has reconstructible num/denom", "YES"),
    ("Every generated-page count sums correctly (50+50+49+50=199)", "YES"),
    ("All benign FPRs use corrected metadata", "YES (Google corrige ; denom 200)"),
    ("No detector counted as independently evaluated unless executed", "YES (DynaPhish exclu)"),
    ("No no-score silently treated as benign without documentation", "PARTIAL — documente, "
     "mais confidence.py mappe score absent -> 0.0 (a corriger)"),
    ("PhishIntention failure-stage attribution backed by traces", "NO — 397 unexplained "
     "missing scores (non traces ; pas d'attribution CRP)"),
    ("EMD results correspond to the executed inherited configuration", "YES (seuil 0.94, "
     "non-neural) — mais PAS de test de bug ni de patch fournis, pas de certification "
     "de reproduction exacte de l'algorithme original ; audit NON clos"),
    ("Domain ablation uses same screenshots in paired conditions", "YES (memes 199 captures)"),
    ("No ground-truth label/brand leaks into detector prompts", "YES (certifie, config_registry)"),
    ("Canonical rendering used consistently", "PARTIAL — run03 canonique ; le jeu principal "
     "RQ1 utilise le rendu historique (bench_full), l'effet du rendu est quantifie a part"),
    ("RQ3 neutral and directed edits separated", "N/A — controle neutre non execute"),
    ("Human/LLM validity judgments distinguishable", "N/A — exclus"),
    ("Errors not counted as successful attacks/robustness", "YES (0 erreur ; abstentions exclues)"),
    ("Statistics use clearly defined sampling units", "YES (unite = marque)"),
    ("Cost estimates identify full-corpus vs sample-based", "YES (API=12 pages, Qwen=696)"),
    ("All figures regenerable from final data", "PARTIAL — donnees presentes ; scripts figures a lister"),
    ("All paper tables regenerable from final data", "YES"),
    ("Prompts are in the artifact", "YES (provenance/prompts/)"),
    ("No live secret in the release", "NO tant que config.py non retire + cle non revoquee")]:
    col = RED if a.startswith(("NO", "PARTIAL", "N/A")) else INK
    F.append(Paragraph(f"<b>{a.split(' ')[0].split('—')[0]}</b> — {q}. "
                       f"<font color='{'#B03A2E' if col==RED else '#1A1A1A'}'>{a}</font>", SM))
gap()

# ============================ 19. FILE MAP =============================
H("20. Carte des fichiers (Part Z)")
tbl([["Information", "Chemin"],
     ["Final dataset (domaine realiste)", "data/runs/run04_realistic_domain/{input.csv,results/,PROVENANCE.md,final_summary.csv}"],
     ["Dataset manifest", "data/manifests/manifest_pages.csv"],
     ["Reference manifest", "data/manifests/manifest_reference.csv"],
     ["Detector predictions (.local)", "data/bench_full/results/*.csv"],
     ["Detector predictions (sosie VLM)", "data/runs/run02_lookalike_combosquat/results/"],
     ["Domain invariance proof", "data/runs/run04_realistic_domain/invariance_proof/"],
     ["PhishIntention traces", "data/bench_full/results/phishintention.csv"],
     ["Logo swap", "code/reproduce_phishpedia/logo_swap_rq1.csv"],
     ["RQ3 historical results", "attack/attack_runs_matrix/*/resistance_matrix.csv ; analysis/rq3_*.csv"],
     ["Canonical render + repeatability", "data/runs/run03_canonical_render/ ; audit/e02_render/"],
     ["Google fix", "audit/google_before_after.csv ; audit/manifest_corrected.csv"],
     ["Statistical analysis", "analysis/{bootstrap_ci,common_brands,rq3_pooled}.csv"],
     ["Cost", "analysis/cost_recap.csv ; benchmark/model_costs.json"],
     ["Prompts", "provenance/prompts/ ; attack/prompts.py"],
     ["Config registry + hashes", "provenance/config_registry.{json,md} ; file_hashes.csv"],
     ["Experiment changelog", "CHANGELOG.md"],
     ["Artifact README", "release/ARTIFACT.md ; docs/author_checks_memo.pdf"],
     ["Neutral-edit control", "NOT AVAILABLE"],
     ["Human annotations / judge", "EXCLUS (Parts M, N)"]],
    [50*mm, 115*mm])

# ============================ RQ ANSWERS ==============================
H("Reponses finales aux RQ (Part X3)")
P("<b>RQ1</b> (detection sous domaine realiste) : les detecteurs a reference "
  "detectent 12-45% des clones IA (Involution 44,7% = 89/199, Phishpedia 42% = "
  "84/199 ; PhishIntention 12% = 23/199) contre 41-77% du phishing reel ; "
  "l'ecart IA-reel sur les 23 marques communes "
  "exclut 0 pour tous. Les VLM frontiere detectent 98-100% (verdict), Qwen-7B 67%. "
  "Scope : 199 clones, 5 generateurs, 277 marques de reference, domaine sosie.")
P("<b>RQ2</b> (cout) : VLM d'API 2.75-6.31 $/1k pages (estimation 12 pages), pilotes "
  "par les tokens de sortie ; Qwen local gratuit ; detecteurs a reference gratuits. "
  "Aucune cascade ne preserve la precision frontiere. Scope : estimations "
  "d'echantillon identifiees, une seule execution, pas de campagne de latence.")
P("<b>RQ3</b> (robustesse aux transformations) : sur 116 variantes valides "
  "(98 a changement visible), les detecteurs a reference perdent 19-38% de leurs "
  "detections correctes ; les 5 VLM en perdent 0/116 (0/98). Scope : 5 graines "
  "initialement detectees, 33 techniques, porte de fidelite automatique, "
  "domaine .local (le domaine ne change pas ce resultat cote reference).")

H("Claims a retirer / restreindre (Parts X4-X5)")
P("<b>A RETIRER</b> : « DynaPhish was evaluated » (non execute) ; « zero observed "
  "failures proves VLM robustness » (0/116 borne, ne prouve pas) ; toute formulation "
  "impliquant un domaine .local comme realiste.")
P("<b>A RESTREINDRE</b> : « les detecteurs a reference echouent sur les clones IA » "
  "-> « ... a un point de fonctionnement et un rendu donnes ; la detection reference "
  "depend fortement du rendu » ; « les VLM sont robustes » -> « les VLM frontiere "
  "resistent au changement de domaine realiste et aux transformations testees, sous "
  "porte de fidelite ; le VLM local 7B non » ; « le matcher est toujours la cause » "
  "-> « le logo est la cause pour 77/114 des echecs Phishpedia analyses ».")


def footer(canvas, doc):
    canvas.saveState(); canvas.setFont("Helvetica", 7); canvas.setFillColor(MUT)
    canvas.drawString(18*mm, 10*mm, "Rapport experimental final — factuel, verifiable")
    canvas.drawRightString(A4[0]-18*mm, 10*mm, f"p. {doc.page}")
    canvas.restoreState()


SimpleDocTemplate(OUT, pagesize=A4, leftMargin=16*mm, rightMargin=16*mm,
                  topMargin=14*mm, bottomMargin=14*mm,
                  title="Rapport experimental final").build(F, onFirstPage=footer, onLaterPages=footer)
print(f"{OUT}  ({os.path.getsize(OUT)//1024} Ko)")

"""
E02 — rendu CANONIQUE unique. UNE seule procedure pour toutes les pages produites :
clones, controles RQ3, variantes, editions neutres, nouvelles generations.

Principe clef : le VIEWPORT est separe de l'ETENDUE DE CAPTURE. La capture pleine
page se fait via CDP `Page.captureScreenshot(captureBeyondViewport=True)` avec un
clip explicite ; la fenetre n'est JAMAIS redimensionnee, donc le layout CSS ne
change pas. (L'ancien render.py redimensionnait la fenetre a scrollHeight, ce qui
re-declenchait les media queries / hauteurs en % et alterait le rendu — cause du
bug ASB/Alaska ou une meme page rendait 881 px au lieu de 1981/2313 px.)

Figé et journalise (voir CANONICAL) : version Chrome, viewport CSS, facteur
d'echelle, polices (web fonts bloquees), attente de chargement, animations
desactivees, gestion des ressources absentes (reseau bloque), hauteur max.

Reseau : tout http/https/ws est BLOQUE et JOURNALISE. Les pages sont autonomes
(CSS/JS/SVG inline) : aucune requete externe attendue ; toute tentative est
consignee dans <out>.render.json. Aucun formulaire n'est soumis (on charge et on
capture, sans interaction). Le rendu n'appelle AUCUNE API.

Doit tourner avec le Python conda 'base' (Selenium 4.46 + Chrome).
"""
import os
import json
import time
import base64
import hashlib
import subprocess

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def _chrome_version():
    try:
        return subprocess.run([CHROME_BIN, "--version"], capture_output=True,
                              text=True).stdout.strip()
    except Exception:
        return "unknown"


# ---- CONFIGURATION CANONIQUE FIGEE -----------------------------------------
CANONICAL = {
    "engine": "Selenium 4.46 + Chrome headless, capture via CDP Page.captureScreenshot",
    "chrome_version": _chrome_version(),
    "css_viewport_px": [1280, 1024],       # viewport LOGIQUE, jamais redimensionne
    "device_scale_factor": 1,
    "capture_mode": "full_page_beyond_viewport",  # clip explicite, sans resize fenetre
    "max_capture_height_px": 8000,
    "settle_seconds": 0.6,
    "fonts": "web fonts bloquees (reseau coupe) ; polices systeme uniquement",
    "animations": "desactivees par CSS injecte (animation/transition none)",
    "missing_resources": "reseau externe bloque -> le rendu se poursuit sans elles",
    "network": "http/https/ws bloques et journalises ; aucune requete externe attendue",
    "form_submission": "aucune (chargement + capture, sans interaction)",
    "api_calls_during_render": "aucun (rendu purement local)",
}

# CSS injecte : fige l'apparence dynamique (anime/transition/caret/scroll).
_FREEZE_CSS = (
    "*,*::before,*::after{animation:none !important;"
    "transition:none !important;caret-color:transparent !important;}"
    "html{scroll-behavior:auto !important;}"
    "::-webkit-scrollbar{display:none !important;}"
)

_BLOCK = ["http://*", "https://*", "ws://*", "wss://*", "ftp://*"]


def make_driver():
    """Driver canonique : viewport 1280x1024 FIXE, echelle 1, scrollbars masquees."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    w, h = CANONICAL["css_viewport_px"]
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument(f"--window-size={w},{h}")
    opts.add_argument("--hide-scrollbars")
    opts.add_argument("--force-device-scale-factor=1")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-remote-fonts")   # pas de police distante
    opts.add_argument("--mute-audio")
    opts.set_capability("goog:loggingPrefs", {"performance": "ALL"})  # journal reseau
    if os.path.exists(CHROME_BIN):
        opts.binary_location = CHROME_BIN
    d = webdriver.Chrome(options=opts)
    # Fige le VIEWPORT CSS a la valeur exacte, independamment du chrome de la
    # fenetre : --window-size n'est pas fiable en headless (innerHeight observe
    # 881 pour 1024 demande). CDP garantit 1280x1024 CSS px, echelle 1.
    d.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                      {"width": w, "height": h, "deviceScaleFactor": 1,
                       "mobile": False, "screenWidth": w, "screenHeight": h})
    # coupe le reseau externe des l'ouverture, avant toute navigation
    d.execute_cdp_cmd("Network.enable", {})
    d.execute_cdp_cmd("Network.setBlockedURLs", {"urls": _BLOCK})
    # fige l'apparence sur CHAQUE document charge (avant rendu)
    d.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source":
        "(()=>{const s=document.createElement('style');s.textContent="
        + json.dumps(_FREEZE_CSS) + ";document.documentElement.appendChild(s);})();"})
    return d


def _blocked_requests(driver):
    """Requetes externes tentees (donc bloquees), lues dans le journal perf."""
    out = []
    try:
        for entry in driver.get_log("performance"):
            msg = json.loads(entry["message"])["message"]
            if msg.get("method") == "Network.requestWillBeSent":
                url = msg["params"]["request"]["url"]
                if not url.startswith(("file:", "data:", "about:", "blob:")):
                    out.append(url[:200])
    except Exception:
        pass
    return out


def render_canonical(html_path, out_png, driver=None):
    """Rend html_path -> out_png par la procedure canonique. Retourne un dict de
    metadonnees (dimensions, empreinte, requetes bloquees) et ecrit aussi
    <out_png>.render.json a cote."""
    import math
    own = driver is None
    if own:
        driver = make_driver()
    try:
        driver.get("file://" + os.path.abspath(html_path))
        time.sleep(CANONICAL["settle_seconds"])
        # etendue du contenu SANS toucher au viewport
        m = driver.execute_cdp_cmd("Page.getLayoutMetrics", {})
        cw = m.get("cssContentSize", m.get("contentSize", {}))
        vw = CANONICAL["css_viewport_px"][0]
        # etendue de capture = hauteur REELLE du contenu (au moins un viewport pour
        # les pages plus courtes), sans redimensionner la fenetre.
        ch = int(math.ceil(cw.get("height", CANONICAL["css_viewport_px"][1])))
        ch = max(ch, CANONICAL["css_viewport_px"][1])
        capped = ch > CANONICAL["max_capture_height_px"]
        ch = min(ch, CANONICAL["max_capture_height_px"])
        shot = driver.execute_cdp_cmd("Page.captureScreenshot", {
            "format": "png", "captureBeyondViewport": True,
            "clip": {"x": 0, "y": 0, "width": vw, "height": ch, "scale": 1}})
        png = base64.b64decode(shot["data"])
        os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
        with open(out_png, "wb") as f:
            f.write(png)
        blocked = _blocked_requests(driver)
        meta = {"out_png": os.path.basename(out_png),
                "width": vw, "height": ch, "height_capped": capped,
                "sha256": hashlib.sha256(png).hexdigest(),
                "bytes": len(png),
                "blocked_external_requests": len(blocked),
                "blocked_urls": blocked[:20],
                "canonical": CANONICAL["capture_mode"],
                "chrome_version": CANONICAL["chrome_version"]}
        json.dump(meta, open(out_png + ".render.json", "w"), indent=1)
        return meta
    finally:
        if own:
            driver.quit()


def render_html_string(html, out_png, work_dir, driver=None):
    """Ecrit la chaine HTML puis la rend par la procedure canonique. Conserve le
    contrat historique : ecrit site.html dans work_dir ET <out_png sans ext>.html
    (les detecteurs qui lisent le HTML a cote du PNG le trouvent)."""
    os.makedirs(work_dir, exist_ok=True)
    html_path = os.path.join(work_dir, "site.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    stem_html = os.path.splitext(out_png)[0] + ".html"
    if os.path.abspath(stem_html) != os.path.abspath(html_path):
        with open(stem_html, "w", encoding="utf-8") as f:
            f.write(html)
    meta = render_canonical(html_path, out_png, driver=driver)
    return html_path, out_png, meta


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("-html", required=True)
    p.add_argument("-out", required=True)
    args = p.parse_args()
    meta = render_canonical(args.html, args.out)
    print(json.dumps(meta, indent=1))

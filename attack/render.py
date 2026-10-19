"""
Renderer : rend un fichier .html en capture d'ecran (Selenium + Chrome headless).

Doit tourner avec le Python conda 'base' (Selenium 4.46 + Chrome installe ;
chromedriver est telecharge automatiquement par Selenium Manager).

Rendu deterministe : viewport fixe, scrollbars masquees, capture pleine page
(hauteur ajustee au contenu) pour coller a ce que crawlent les detecteurs.
"""
import os
import time

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
DEFAULT_WIDTH = 1280
DEFAULT_HEIGHT = 1024


def make_driver(width=DEFAULT_WIDTH, height=DEFAULT_HEIGHT):
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument(f"--window-size={width},{height}")
    opts.add_argument("--hide-scrollbars")
    opts.add_argument("--force-device-scale-factor=1")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    if os.path.exists(CHROME_BIN):
        opts.binary_location = CHROME_BIN
    return webdriver.Chrome(options=opts)


def render_html_file(html_path, out_png, width=DEFAULT_WIDTH, height=DEFAULT_HEIGHT,
                     full_page=True, settle=0.6, driver=None):
    """Rend html_path -> out_png. Retourne le chemin du PNG.

    full_page : ajuste la hauteur de fenetre a la hauteur du document pour
    capturer toute la page (comme un crawler)."""
    own = driver is None
    if own:
        driver = make_driver(width, height)
    try:
        url = "file://" + os.path.abspath(html_path)
        driver.get(url)
        time.sleep(settle)
        if full_page:
            total_h = driver.execute_script(
                "return Math.max(document.body.scrollHeight, "
                "document.documentElement.scrollHeight, "
                "document.body.offsetHeight, document.documentElement.offsetHeight);")
            total_h = max(int(total_h or height), height)
            total_h = min(total_h, 8000)  # garde-fou
            driver.set_window_size(width, total_h)
            time.sleep(0.2)
        os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
        driver.save_screenshot(out_png)
    finally:
        if own:
            driver.quit()
    return out_png


def render_html_string(html, out_png, work_dir, **kwargs):
    """Ecrit une chaine HTML dans work_dir/site.html puis la rend.

    Ecrit AUSSI une copie du HTML au meme radical que la capture
    (<out_png sans extension>.html), pour que les detecteurs qui cherchent
    `<stem>.html` a cote du .png (bench_phishintention, bench_phishzoo) le
    trouvent — meme comportement que les workers qui lisent `site.html`."""
    os.makedirs(work_dir, exist_ok=True)
    html_path = os.path.join(work_dir, "site.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    stem_html = os.path.splitext(out_png)[0] + ".html"
    if os.path.abspath(stem_html) != os.path.abspath(html_path):
        with open(stem_html, "w", encoding="utf-8") as f:
            f.write(html)
    render_html_file(html_path, out_png, **kwargs)
    return html_path, out_png


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("-html", required=True)
    p.add_argument("-out", required=True)
    p.add_argument("-width", type=int, default=DEFAULT_WIDTH)
    args = p.parse_args()
    render_html_file(args.html, args.out, width=args.width)
    print("rendered:", args.out, os.path.getsize(args.out), "bytes")

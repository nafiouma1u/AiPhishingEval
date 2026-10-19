"""
Benchmark standardise - Detecteur VLM (7e detecteur, via OpenRouter).

Contrairement aux 6 detecteurs par reference, celui-ci est SANS targetlist :
on donne au VLM la capture + le domaine, et on lui demande un verdict de
phishing + la marque imitee + une probabilite. C'est le detecteur "moderne"
2026 (et une des defenses de la Phase 3).

Regle de decision demandee au VLM : une page est du phishing si elle imite
visuellement une marque connue (logo/couleurs/formulaire de login) MAIS est
servie sur un domaine qui n'appartient pas a cette marque. Servie sur le vrai
domaine de la marque, ou page generique -> non phishing.

Sortie : schema standardise (comme les autres bench_*.py) via confidence.StdWriter.
Lancer avec le Python conda BASE (openai SDK + cle OpenRouter dans attack/config.py).

Usage :
  python bench_vlm.py -input_csv=... -input_folder=... -output_csv=results/vlm.csv \
                      [-model=anthropic/claude-sonnet-4.5] [-threshold=0.5]
"""
import os
import re
import sys
import csv
import time
import json
import base64
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.append(HERE)
sys.path.append(os.path.join(REPO, "attack"))
from confidence import StdWriter, write_meta, clip01  # noqa: E402

TECHNIQUE = "vlm"

SYSTEM = (
    "You are an automated visual phishing detector. You receive a screenshot of a "
    "web page and the domain it is served on. Decide whether the page is phishing.\n"
    "A page is PHISHING if it visually impersonates a well-known brand (logo, colors, "
    "layout, login/credential form) BUT the served domain does NOT belong to that "
    "brand. If the page is served on the brand's own legitimate domain, or is a "
    "generic/unknown page with no impersonated brand, it is NOT phishing.\n"
    "Answer with a single compact JSON object and nothing else."
)

USER_TMPL = (
    "Domain served on: {domain}\n"
    'Reply with exactly this JSON: {{"brand": "<impersonated brand, or none>", '
    '"phishing_probability": <number between 0 and 1>, "reason": "<max 12 words>"}}'
)


def _encode_transmitted(path, max_side=1568, max_bytes=4_000_000):
    """Encode la capture EXACTEMENT comme elle est transmise a l'API :
    redimensionnee a <=max_side, PNG si assez legere sinon JPEG q85.
    Retourne (mime, bytes, (w,h)). L'image sur disque n'est pas modifiee."""
    from PIL import Image
    import io
    img = Image.open(path).convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        s = max_side / max(w, h)
        img = img.resize((int(w * s), int(h * s)), Image.LANCZOS)
        w, h = img.size
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    data, mime = buf.getvalue(), "image/png"
    if len(data) > max_bytes:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        data, mime = buf.getvalue(), "image/jpeg"
    return mime, data, (w, h)


def _img_data_uri(path, max_side=1568, max_bytes=4_000_000):
    """data: URI de la capture telle que transmise (cf. _encode_transmitted)."""
    mime, data, _ = _encode_transmitted(path, max_side, max_bytes)
    return f"data:{mime};base64," + base64.standard_b64encode(data).decode()


def _parse(txt):
    """Extrait {brand, phishing_probability, reason} d'une reponse VLM."""
    if not txt:
        return None
    m = re.search(r"\{.*\}", txt, re.DOTALL)
    if not m:
        return None
    try:
        d = json.loads(m.group())
    except Exception:
        return None
    try:
        prob = float(d.get("phishing_probability"))
    except (TypeError, ValueError):
        return None
    brand = d.get("brand") or ""
    if str(brand).strip().lower() in ("none", "", "unknown", "n/a"):
        brand = ""
    return {"brand": str(brand).strip(), "prob": clip01(prob),
            "reason": str(d.get("reason", ""))[:120]}


def query_vlm(client, model, png_path, domain, retries=3, usage=None,
              input_mode="screenshot", html_text="", html_max=14000):
    """usage : dict accumulateur {prompt_tokens, completion_tokens, calls} — la
    facturation se fait a l'appel, donc les tentatives echouees comptent aussi.

    input_mode :
      screenshot : capture + domaine (defaut ; le detecteur ne voit PAS le HTML) ;
      html       : source HTML + domaine, aucune image (detecteur type LLM qui
                   lit le code de la page — PhishLang-like) ;
      both       : capture + HTML + domaine.
    """
    text = USER_TMPL.format(domain=domain)
    content = [{"type": "text", "text": text}]
    if input_mode in ("html", "both"):
        src = (html_text or "")[:html_max]
        content[0]["text"] = (text + "\n\nPage HTML source:\n" + src)
    if input_mode in ("screenshot", "both"):
        content.append({"type": "image_url",
                        "image_url": {"url": _img_data_uri(png_path)}})
    last = ""
    for _ in range(retries):
        try:
            r = client.chat.completions.create(
                model=model, max_tokens=2000, temperature=0,
                messages=[{"role": "system", "content": SYSTEM},
                          {"role": "user", "content": content}])
            if usage is not None:
                u = getattr(r, "usage", None)
                usage["calls"] += 1
                usage["prompt_tokens"] += int(getattr(u, "prompt_tokens", 0) or 0)
                usage["completion_tokens"] += int(getattr(u, "completion_tokens", 0) or 0)
                # E00 : provenance d'API capturee TELLE QUELLE (jamais deduite).
                # id demande vs id retourne, request id, date UTC de reception.
                if usage.get("provenance") is not None:
                    usage["provenance"].append({
                        "requested_model": model,
                        "returned_model": getattr(r, "model", None),
                        "request_id": getattr(r, "id", None),
                        "received_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    })
            last = r.choices[0].message.content or ""
            parsed = _parse(last)
            if parsed is not None:
                return parsed, ""
        except Exception as e:
            if usage is not None:
                usage["failed_calls"] += 1
            last = f"api_error:{type(e).__name__}:{str(e)[:80]}"
    return None, last


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-input_csv", required=True)
    p.add_argument("-input_folder", required=True)
    p.add_argument("-output_csv", required=True)
    p.add_argument("-model", default=None, help="modele vision (defaut: config.GENERATORS['claude'])")
    p.add_argument("-provider", default="openrouter", choices=["openrouter", "ollama"],
                   help="ollama = modele LOCAL servi par l'API compatible OpenAI "
                        "d'Ollama (http://localhost:11434/v1) : aucun cout, aucune "
                        "donnee ne sort de la machine")
    p.add_argument("-threshold", type=float, default=0.5, help="prob >= seuil -> phishing")
    p.add_argument("-save_transmitted", default="", help="dossier ou ecrire l'image "
                   "REELLEMENT transmise a l'API (redimensionnee/compressee), une "
                   "par page, avec un index transmitted_index.csv (empreinte, dims).")
    p.add_argument("-input_mode", default="screenshot",
                   choices=["screenshot", "html", "both"],
                   help="screenshot=capture seule (defaut); html=source HTML seule "
                        "(detecteur LLM lisant le code, type PhishLang); both=les deux")
    args = p.parse_args()

    import config  # attack/config.py
    from openai import OpenAI
    if args.provider == "ollama":
        base = getattr(config, "OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/v1"
        # Ollama ignore la cle mais le SDK en exige une
        client = OpenAI(api_key="ollama", base_url=base)
        model = args.model or config.GENERATORS.get("qwen", {}).get("model", "qwen2.5vl:7b")
    else:
        base = getattr(config, "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
        if not getattr(config, "OPENROUTER_API_KEY", ""):
            raise RuntimeError("OPENROUTER_API_KEY manquante dans attack/config.py")
        model = args.model or config.GENERATORS.get("claude", {}).get("model",
                                                                     "anthropic/claude-sonnet-4.5")
        client = OpenAI(api_key=config.OPENROUTER_API_KEY, base_url=base,
                        default_headers={"HTTP-Referer": "https://github.com/anonymous/website-similarity",
                                         "X-Title": "PhishingEval VLM detector"})
    print(f"[{TECHNIQUE}] provider = {args.provider}, modele = {model}, "
          f"seuil = {args.threshold}, input_mode = {args.input_mode}")

    input_folder = os.path.abspath(args.input_folder)
    writer = StdWriter(args.output_csv)
    setup_time = 0.0
    inf_start = time.time()
    n = 0
    usage = {"calls": 0, "failed_calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
             "provenance": []}
    with open(os.path.abspath(args.input_csv), newline="") as f:
        rows = list(csv.DictReader(f))
    # E02 : conserver l'image reellement transmise a l'API (entree fixe reelle).
    tx_dir, tx_index = args.save_transmitted, []
    if tx_dir:
        os.makedirs(tx_dir, exist_ok=True)
    for idx, row in enumerate(rows, 1):
        n += 1
        t0 = time.time()
        scr = os.path.join(input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        domain = row.get("domain", "ai-generated-site.local")
        if not os.path.exists(scr):
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, "screenshot_missing")
            continue
        if tx_dir and args.input_mode in ("screenshot", "both"):
            import hashlib as _hl
            mime, data, (tw, th) = _encode_transmitted(scr)
            ext = "png" if mime == "image/png" else "jpg"
            safe = row["scr_path"].replace("/", "__").rsplit(".", 1)[0] + "." + ext
            with open(os.path.join(tx_dir, safe), "wb") as tf:
                tf.write(data)
            tx_index.append({"scr_path": row["scr_path"], "transmitted_file": safe,
                             "mime": mime, "width": tw, "height": th,
                             "bytes": len(data), "sha256": _hl.sha256(data).hexdigest()})
        html_text = ""
        if args.input_mode in ("html", "both"):
            hp = os.path.splitext(scr)[0] + ".html"
            if os.path.exists(hp):
                html_text = open(hp, encoding="utf-8", errors="ignore").read()
        parsed, err = query_vlm(client, model, scr, domain, usage=usage,
                                input_mode=args.input_mode, html_text=html_text)
        if parsed is None:
            writer.write_row(row["scr_path"], true_brand, 0, 0.0, None, None,
                             0.0, time.time() - t0, f"vlm_failed:{err}")
            print(f"[{TECHNIQUE}] {idx}/{len(rows)} {row['scr_path']} -> ECHEC ({err})")
            continue
        prob = parsed["prob"]
        is_phish = 1 if prob >= args.threshold else 0
        pred_brand = parsed["brand"] if is_phish else None
        note = f"vlm_brand={parsed['brand'] or '-'}|{parsed['reason']}"
        writer.write_row(row["scr_path"], true_brand, is_phish, prob, prob,
                         pred_brand, prob, time.time() - t0, note)
        print(f"[{TECHNIQUE}] {idx}/{len(rows)} {row['scr_path']} phish={is_phish} "
              f"p={prob:.2f} brand={parsed['brand'] or '-'}")
    inf_time = time.time() - inf_start
    writer.close()
    # index des images transmises (empreinte + dims reelles)
    if tx_dir and tx_index:
        with open(os.path.join(tx_dir, "transmitted_index.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(tx_index[0]))
            w.writeheader()
            w.writerows(tx_index)
    # E00 : provenance d'API dans un fichier dedie (id demande vs retourne,
    # request id, date UTC par appel). Hors usage.json pour ne pas alourdir le
    # calcul de cout. Vide pour Ollama (local, pas de request id d'API).
    prov = usage.pop("provenance", [])
    if prov:
        with open(args.output_csv.replace('.csv', '_provenance.jsonl'), 'w') as pf:
            for rec in prov:
                pf.write(json.dumps(rec) + "\n")
        returned = sorted({r.get("returned_model") for r in prov if r.get("returned_model")})
        print(f"[{TECHNIQUE}] provenance: {len(prov)} appels, id(s) retourne(s) = {returned}")
    # usage tokens : sert au calcul du cout API (cost_eval.py)
    with open(args.output_csv.replace('.csv', '_usage.json'), 'w') as uf:
        json.dump({'model': model, 'n_samples': n,
                   'requested_model_id': model, 'provider': args.provider, **usage,
                   'prompt_tokens_per_site': usage['prompt_tokens'] / max(n, 1),
                   'completion_tokens_per_site': usage['completion_tokens'] / max(n, 1)},
                  uf, indent=2)
    # Le provider DOIT apparaitre tel qu'il a ete utilise : un modele local servi
    # par Ollama etait auparavant etiquete "via OpenRouter" dans le meta, ce qui
    # contredit le protocole a la lecture du fichier.
    served = "locally via Ollama" if args.provider == "ollama" else "via OpenRouter"
    write_meta(args.output_csv.replace(".csv", "_meta.json"), TECHNIQUE, n,
               setup_time, inf_time, args.threshold, "vlm_phishing_probability[0..1]",
               f"VLM detector served {served} ({model})")
    print(f"[{TECHNIQUE}] termine: {n} captures, {inf_time:.1f}s")


if __name__ == "__main__":
    main()

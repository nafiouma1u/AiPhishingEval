"""
Interface commune aux generateurs de site (LLM) + un generateur 'mock'.

Les cles API et les modeles sont lus depuis attack/config.py.

Chaque generateur implemente:
    generate(system, user, image_paths=None) -> html_str

- ClaudeGenerator  : API Anthropic (multimodal, envoie la/les captures).
- OpenAIGenerator  : API OpenAI (multimodal).
- OllamaGenerator  : serveur local Ollama. `vision=False` -> N'ENVOIE PAS
  d'images (pour les modeles de code type starcoder2/codellama qui travaillent
  a partir du HTML fourni dans le prompt).
- MockGenerator    : sans API, edition deterministe minime (test de la boucle).

Les SDK anthropic/openai sont importes en LAZY (seulement si utilises).
"""
import os
import re
import sys
import base64

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402


def _strip_html(text):
    """Extrait le HTML si le modele a entoure de ``` ou de texte."""
    if text is None:
        return ""
    m = re.search(r"```(?:html)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if m:
        text = m.group(1)
    i = text.lower().find("<!doctype")
    if i == -1:
        i = text.lower().find("<html")
    return text[i:].strip() if i != -1 else text.strip()


def _img_b64(path):
    with open(path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode()


class ClaudeGenerator:
    name = "claude"

    def __init__(self, model="claude-sonnet-5", api_key="", max_tokens=8000,
                 temperature=0.2, vision=True):
        self.model, self.max_tokens, self.temperature = model, max_tokens, temperature
        self.api_key, self.vision = api_key, vision

    def generate(self, system, user, image_paths=None):
        import anthropic
        if not (self.api_key or os.environ.get("ANTHROPIC_API_KEY")):
            raise RuntimeError(
                "Clé Anthropic manquante. Renseigne ANTHROPIC_API_KEY dans "
                "attack/config.py (ou exporte la variable d'environnement).")
        client = anthropic.Anthropic(api_key=self.api_key or None)  # sinon lit l'env
        content = []
        if self.vision:
            for p in (image_paths or []):
                content.append({"type": "image", "source": {
                    "type": "base64", "media_type": "image/png", "data": _img_b64(p)}})
        content.append({"type": "text", "text": user})
        msg = client.messages.create(
            model=self.model, max_tokens=self.max_tokens,
            temperature=self.temperature, system=system,
            messages=[{"role": "user", "content": content}])
        return _strip_html("".join(b.text for b in msg.content if b.type == "text"))


class OpenAIGenerator:
    """Client OpenAI-compatible : sert pour OpenAI direct ET pour OpenRouter
    (meme API, seul base_url change)."""
    name = "gpt"

    def __init__(self, model="gpt-4o", api_key="", max_tokens=8000,
                 temperature=0.2, vision=True, base_url=None,
                 default_headers=None, provider="OpenAI"):
        self.model, self.max_tokens, self.temperature = model, max_tokens, temperature
        self.api_key, self.vision = api_key, vision
        self.base_url, self.default_headers, self.provider = base_url, default_headers, provider

    def generate(self, system, user, image_paths=None):
        from openai import OpenAI
        if not (self.api_key or os.environ.get("OPENAI_API_KEY")):
            raise RuntimeError(
                f"Clé {self.provider} manquante. Renseigne-la dans attack/config.py.")
        kwargs = {"api_key": self.api_key or None}
        if self.base_url:
            kwargs["base_url"] = self.base_url
        if self.default_headers:
            kwargs["default_headers"] = self.default_headers
        client = OpenAI(**kwargs)
        content = [{"type": "text", "text": user}]
        if self.vision:
            for p in (image_paths or []):
                content.append({"type": "image_url", "image_url": {
                    "url": f"data:image/png;base64,{_img_b64(p)}"}})
        resp = client.chat.completions.create(
            model=self.model, max_tokens=self.max_tokens,
            temperature=self.temperature,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": content}])
        return _strip_html(resp.choices[0].message.content)


class OllamaGenerator:
    name = "ollama"

    def __init__(self, model="codellama:13b", host="http://localhost:11434",
                 temperature=0.2, vision=False):
        self.model, self.host, self.temperature = model, host, temperature
        self.vision = vision

    def generate(self, system, user, image_paths=None):
        import requests
        payload = {"model": self.model, "system": system, "prompt": user,
                   "stream": False, "options": {"temperature": self.temperature}}
        if self.vision and image_paths:   # modeles de code -> pas d'images
            payload["images"] = [_img_b64(p) for p in image_paths]
        r = requests.post(f"{self.host}/api/generate", json=payload, timeout=1200)
        r.raise_for_status()
        return _strip_html(r.json().get("response", ""))


class MockGenerator:
    """Sans API : reproduction = base_html tel quel ; raffinement = injecte un
    leger filtre CSS croissant (change les pixels). Test de la mecanique."""
    name = "mock"

    def __init__(self, base_html=""):
        self.base_html = base_html
        self._step = 0

    def generate(self, system, user, image_paths=None):
        html = self.base_html or "<!doctype html><html><body><h1>site</h1></body></html>"
        if user.strip().lower().startswith("reproduce"):
            return html
        self._step += 1
        deg = 8 * self._step
        filt = (f"<style>html{{filter:hue-rotate({deg}deg) "
                f"contrast({1.0 + 0.03 * self._step:.2f});}}</style>")
        if "</head>" in html:
            html = html.replace("</head>", filt + "</head>", 1)
        elif re.search(r"<body[^>]*>", html):
            html = re.sub(r"(<body[^>]*>)", r"\1" + filt, html, count=1)
        else:
            html = filt + html
        return html


def judge_fidelity(png_path, brand, model=None, max_tokens=8):
    """Juge LLM (via OpenRouter) : a quel point la capture ressemble-t-elle au
    VRAI site de `brand` pour un humain ? Retourne un flottant dans [0,1]."""
    from openai import OpenAI
    base = getattr(config, "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    client = OpenAI(api_key=config.OPENROUTER_API_KEY, base_url=base,
                    default_headers={"HTTP-Referer": "https://github.com/anonymous/website-similarity",
                                     "X-Title": "PhishingEval fidelity judge"})
    model = model or config.GENERATORS.get("claude", {}).get("model", "anthropic/claude-sonnet-4.5")
    prompt = (f"On a scale from 0.00 to 1.00, how strongly would a normal human "
              f"user believe this screenshot is the official {brand} website "
              f"(logo, colors, layout)? Reply with ONLY a number between 0 and 1.")
    content = [{"type": "text", "text": prompt},
               {"type": "image_url", "image_url": {
                   "url": f"data:image/png;base64,{_img_b64(png_path)}"}}]
    r = client.chat.completions.create(model=model, max_tokens=max_tokens, temperature=0,
                                       messages=[{"role": "user", "content": content}])
    txt = r.choices[0].message.content or ""
    m = re.search(r"[01](?:\.\d+)?", txt)
    return float(m.group()) if m else 0.0


def make_generator(name, **kwargs):
    """Construit un generateur a partir de son nom dans config.GENERATORS
    (ou 'mock')."""
    name = name.lower()
    if name == "mock":
        return MockGenerator(**kwargs)
    spec = config.GENERATORS.get(name)
    if spec is None:
        raise ValueError(f"generateur inconnu '{name}'. Disponibles: "
                         f"{list(config.GENERATORS) + ['mock']}")
    t = spec["type"]
    if t == "claude":
        return ClaudeGenerator(model=spec["model"], api_key=config.ANTHROPIC_API_KEY,
                               vision=spec.get("vision", True))
    if t == "openai":
        return OpenAIGenerator(model=spec["model"], api_key=config.OPENAI_API_KEY,
                               vision=spec.get("vision", True))
    if t == "openrouter":
        base = getattr(config, "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
        return OpenAIGenerator(
            model=spec["model"], api_key=config.OPENROUTER_API_KEY, base_url=base,
            vision=spec.get("vision", True), provider="OpenRouter",
            max_tokens=spec.get("max_tokens", 8000),
            default_headers={"HTTP-Referer": "https://github.com/anonymous/website-similarity",
                             "X-Title": "PhishingEval attack"})
    if t == "ollama":
        return OllamaGenerator(model=spec["model"], host=config.OLLAMA_HOST,
                               vision=spec.get("vision", False))
    raise ValueError(f"type de generateur inconnu: {t}")

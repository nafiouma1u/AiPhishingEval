"""
Gabarit de configuration. Copier en `attack/config.py` puis renseigner les cles.

    cp attack/config.example.py attack/config.py

`attack/config.py` est dans .gitignore et ne doit JAMAIS etre committe ni inclus
dans une archive de publication : il contient des cles d'API vivantes.
"""

# ---------- OpenRouter : une seule cle pour tous les modeles d'API ----------
# https://openrouter.ai/keys  (format sk-or-v1-...)
OPENROUTER_API_KEY = ""
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# ---------- Cles directes (optionnelles, si vous n'utilisez pas OpenRouter) ----------
ANTHROPIC_API_KEY = ""      # sk-ant-...  (console.anthropic.com)
OPENAI_API_KEY = ""         # sk-...      (platform.openai.com)

# ---------- Ollama (modeles locaux) ----------
# Sert le VLM local du panel et les trois premiers echelons de l'echelle de tailles.
#   ollama pull qwen2.5vl:7b
OLLAMA_HOST = "http://localhost:11434"

# ---------- Generateurs disponibles ----------
# type   : "openrouter" | "claude" | "openai" | "ollama"
# vision : True si le modele accepte les images
#
# Ce sont les identifiants EXACTS utilises dans le papier. Les changer change les
# resultats : voir docs/author_checks_memo.pdf (check A3-A4).
GENERATORS = {
    # API (multimodaux) :
    "claude":     {"type": "openrouter", "model": "anthropic/claude-sonnet-4.5", "vision": True, "max_tokens": 16000},
    "gpt":        {"type": "openrouter", "model": "openai/gpt-4o",               "vision": True, "max_tokens": 16000},
    "gemini":     {"type": "openrouter", "model": "google/gemini-2.5-pro",       "vision": True, "max_tokens": 32000},
    "grok":       {"type": "openrouter", "model": "x-ai/grok-4.5",               "vision": True, "max_tokens": 16000},
    # Local (Ollama) : qwen2.5vl est multimodal et recoit la capture d'ancrage
    # comme les modeles d'API. C'est le seul generateur local a la voir.
    "qwen":       {"type": "ollama", "model": "qwen2.5vl:7b",   "vision": True},
    "starcoder2": {"type": "ollama", "model": "starcoder2:15b", "vision": False},
    "codellama":  {"type": "ollama", "model": "codellama:13b",  "vision": False},
}

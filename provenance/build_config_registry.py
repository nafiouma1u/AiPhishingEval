"""
E00 — gel du protocole. Construit le REGISTRE DES CONFIGURATIONS du panel :
une entree par detecteur reellement execute, avec code, poids+empreinte, liste
de reference, seuil, pretraitement, interface, dependances, materiel, et pour
les VLM les parametres d'API + les prompts exacts.

Principe : une information non capturee reste "unknown", jamais deduite du nom du
modele. Le code vendorise conserve EST la reference de l'execution historique
(les commits amont n'ont pas ete enregistres — cf. docs/author_checks_memo.pdf).

Ne relance rien, ne lit que l'arbre. Produit :
  provenance/config_registry.json     registre machine
  provenance/config_registry.md       lecture humaine
  provenance/file_hashes.csv          empreintes SHA-256 des fichiers executes
  provenance/prompts/vlm_*.txt        prompts VLM verbatim

Usage : python provenance/build_config_registry.py
"""
import os
import csv
import json
import time
import hashlib
import platform
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = HERE


def sha256(path, cap=None):
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hw():
    m = ""
    try:
        m = subprocess.run(["sysctl", "-n", "hw.model"], capture_output=True,
                           text=True).stdout.strip()
    except Exception:
        pass
    u = platform.uname()
    return {"machine": m or u.machine, "system": f"{u.system} {u.release}",
            "arch": u.machine, "python": platform.python_version(),
            "note": "detecteurs a reference : CPU seul, env conda dedie par detecteur ; "
                    "VLM d'API : appel reseau ; Qwen local : Ollama sur la meme machine."}


# --- prompts VLM verbatim (importes du detecteur reellement execute) --------
def vlm_prompts():
    """Importe les constantes du module bench_vlm lui-meme : le prompt capture
    est EXACTEMENT celui envoye (aucune reconstruction)."""
    import sys, importlib.util
    sys.path.insert(0, os.path.join(REPO, "benchmark"))
    sys.path.insert(0, os.path.join(REPO, "attack"))
    spec = importlib.util.spec_from_file_location(
        "bench_vlm", os.path.join(REPO, "benchmark", "bench_vlm.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.SYSTEM, mod.USER_TMPL


SYSTEM_PROMPT, USER_TMPL = vlm_prompts()

# --- entrees du registre ----------------------------------------------------
# Chaque detecteur declare ses interfaces : ce qu'il reçoit REELLEMENT.
#   capture / domaine / html / references / interaction
REF6 = [
    dict(id="phishpedia", family="reference-based", executed=True,
         code="code/reproduce_phishpedia/bench_phishpedia.py",
         env="conda:env_phishpedia",
         weights=["code/reproduce_phishpedia/models/model_final.pth",
                  "code/reproduce_phishpedia/models/bit.pth.tar"],
         reference_list="data/targetlist/expand277",
         threshold=0.83, threshold_meaning="cosine(logo) >= seuil",
         preprocessing="Faster-RCNN detecte le logo -> crop -> encodeur Siamese BiT ; "
                       "porte de domaine via domain_map.pkl.",
         interfaces=dict(screenshot=True, domain=True, html=False,
                         references=True, interaction=False),
         is_full_phishing_detector=True),
    dict(id="phishintention", family="reference-based", executed=True,
         code="code/reproduce_phishintention/bench_phishintention.py",
         env="conda:env_phishintention",
         weights=["code/reproduce_phishintention/models/model_final.pth",
                  "code/reproduce_phishintention/models/bit.pth.tar"],
         reference_list="data/targetlist/expand277",
         threshold=0.83, threshold_meaning="cosine(logo, OCR-aided) >= seuil",
         preprocessing="RCNN d'elements -> classifieur CRP (sortie anticipee si non-CRP) "
                       "-> Siamese-OCR ; porte de domaine.",
         interfaces=dict(screenshot=True, domain=True, html=True,
                         references=True, interaction=False),
         is_full_phishing_detector=True),
    dict(id="involution", family="reference-based", executed=True,
         code="code/Involution/bench_involution.py",
         env="conda:env_involution",
         weights=["code/Involution/involution_paddlepaddle/finetune277_models/final.pdparams",
                  "code/Involution/object_detection/models/model_final.pth"],
         reference_list="data/targetlist/expand277",
         threshold=0.70, threshold_meaning="cosine(logo, RedNet/involution) >= seuil",
         preprocessing="RCNN logo -> crop -> encodeur involution RedNet26 ; porte de domaine.",
         interfaces=dict(screenshot=True, domain=True, html=False,
                         references=True, interaction=False),
         is_full_phishing_detector=True),
    dict(id="visualphishnet", family="reference-based", executed=True,
         code="code/VisualPhishnet/bench_visualphishnet.py",
         env="conda:env_visualphishnet",
         weights=["code/VisualPhishnet/models/model277_new_2.h5"],
         reference_list="data/targetlist/merge277",
         threshold=1.0, threshold_meaning="distance L2 min <= seuil (plus petit = phishing)",
         preprocessing="Embedding VGG16 de la capture entiere ; distance a la targetlist ; "
                       "pas de detecteur d'objets.",
         interfaces=dict(screenshot=True, domain=True, html=False,
                         references=True, interaction=False),
         is_full_phishing_detector=False,
         interface_note="Reconnaissance visuelle par similarite ; sans porte de marque->domaine "
                        "forte, a documenter comme config de similarite, pas detecteur complet."),
    dict(id="emd", family="reference-based", executed=True,
         code="code/EMD/bench_emd.py", env="conda:env_emd",
         weights=[], reference_list="data/targetlist/merge277",
         threshold=0.94, threshold_meaning="similarite EMD du meilleur match >= seuil",
         preprocessing="Signatures couleur+position de la capture ; Earth Mover's Distance ; "
                       "non-neuronal, aucun poids appris.",
         interfaces=dict(screenshot=True, domain=False, html=False,
                         references=True, interaction=False),
         is_full_phishing_detector=False,
         interface_note="Similarite visuelle pure, sans domaine : config de similarite."),
    dict(id="phishzoo", family="reference-based", executed=True,
         code="code/PhishZoo/bench_phishzoo_fast.py", env="conda:env_phishzoo",
         weights=[], reference_list="data/targetlist/expand277",
         threshold=40.0, threshold_meaning="ratio d'appariement SIFT du meilleur match > seuil",
         preprocessing="SIFT sur la capture + appariement FLANN des logos ; non-neuronal. "
                       "Garde-fous min_logo_kp=20, min_match_kp=4, lowe_ratio=0.8.",
         interfaces=dict(screenshot=True, domain=False, html=True,
                         references=True, interaction=False),
         is_full_phishing_detector=False,
         interface_note="URL utilisee comme indice textuel du profil, PAS comme porte "
                        "marque->domaine (cf. author_checks_memo)."),
]

VLM_MODELS = [
    ("vlm_claude", "openrouter", "anthropic/claude-sonnet-4.5"),
    ("vlm_grok",   "openrouter", "x-ai/grok-4.5"),
    ("vlm_gpt",    "openrouter", "openai/gpt-4o"),
    ("vlm_gemini", "openrouter", "google/gemini-2.5-pro"),
    ("vlm_qwen",   "ollama",     "qwen2.5vl:7b"),
]


def vlm_entries():
    out = []
    for name, provider, model in VLM_MODELS:
        served = "OpenRouter gateway" if provider == "openrouter" else "Ollama (local, meme machine)"
        out.append(dict(
            id=name, family="vlm", executed=True,
            code="benchmark/bench_vlm.py", env="python:base",
            requested_model_id=model, provider=provider, served_by=served,
            returned_model_id="unknown (non capture historiquement)",
            request_id="unknown (non capture historiquement)",
            run_datetime_utc="unknown (non capture historiquement)",
            params=dict(temperature=0, max_tokens=2000, retries=3,
                        image_max_side=1568, threshold=0.5),
            prompt_system_file="provenance/prompts/vlm_system.txt",
            prompt_user_template_file="provenance/prompts/vlm_user_template.txt",
            reference_list=None, weights=(
                ["local: qwen2.5vl:7b image 5ced39dfa4ba, Q4_K_M, 8.3B params (vision incluse)"]
                if provider == "ollama" else []),
            preprocessing="Capture redimensionnee <=1568px -> data URI (base64) ; "
                          "domaine passe en texte. Le detecteur ne recoit NI HTML NI "
                          "chemin NI marque attendue.",
            interfaces=dict(screenshot=True, domain=True, html=False,
                            references=False, interaction=False),
            is_full_phishing_detector=True,
        ))
    return out


def contracts():
    """Contrats d'entree/sortie verifies sur le code reellement execute."""
    return {
        "no_ground_truth_leak": {
            "status": "CERTIFIE",
            "evidence": "benchmark/bench_vlm.py:query_vlm n'envoie que SYSTEM + domaine + "
                        "octets de l'image (data URI). true_brand ne sert qu'a ecrire la "
                        "ligne de sortie ; scr_path (qui revele ai_gpt/benign/generateur) "
                        "n'entre pas dans l'appel ; l'image est transmise en base64, pas "
                        "par chemin. Temperature 0.",
        },
        "output_separation": {
            "status": "PARTIEL — a corriger",
            "issue_1": "bench_vlm.py n'ecrit pred_brand que si is_phishing=1 : une marque "
                       "reconnue sur un verdict benin est perdue. Reconnaissance de marque "
                       "et decision doivent etre stockees separement.",
            "issue_2": "confidence.py mappe un score absent a phishing_confidence=0.0, ce "
                       "qui confond 'abstention' et 'benin' (cf. author_checks_memo A5).",
            "issue_3": "Pas de colonne d'ETAT d'execution distincte (terminee/partielle/"
                       "echouee/interface non supportee) ; l'etat est encode dans 'note'.",
            "go_forward": "Les futurs runs doivent ecrire trois axes distincts : "
                          "brand_recognition {correct|other|unknown|none}, "
                          "pipeline_decision {phishing|benign|abstain|no_result}, "
                          "run_state {ok|partial|failed|unsupported_interface}.",
        },
        "verdict_not_blindly_score_ge_threshold": {
            "status": "NOTE",
            "detail": "Une porte de domaine (Phishpedia/PhishIntention/Involution) ou une "
                      "sortie anticipee (CRP de PhishIntention) peut donner benin malgre "
                      "score>=seuil. Ne pas reconstruire le verdict par score>=seuil seul ; "
                      "utiliser la colonne is_phishing du detecteur.",
        },
    }


def main():
    entries = REF6 + vlm_entries()
    # empreintes
    files = []
    for e in entries:
        for w in e.get("weights", []):
            if w.startswith(("code/", "data/")):
                p = os.path.join(REPO, w)
                files.append((w, sha256(p), os.path.getsize(p) if os.path.exists(p) else None))
    for tl in ("data/targetlist/expand277/LOGO_FILES.npy",
               "data/targetlist/merge277",):
        pass  # les listes sont des dossiers : on empreinte leur index a part si besoin

    registry = {
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "note": "Registre de gel du protocole (E00). Panel principal = 6 configs a "
                "reference reellement executees + 5 VLM. DynaPhish EXCLU du panel : "
                "aucune execution historique (docs/author_checks_memo.pdf), necessiterait "
                "un run independant avec ses propres sorties.",
        "hardware": hw(),
        "provenance_policy": "Le code vendorise conserve est la reference de l'execution "
                             "historique ; les commits amont n'ont pas ete enregistres et "
                             "ne sont PAS reconstruits.",
        "panel": entries,
        "excluded": [dict(id="dynaphish", reason="jamais execute historiquement ; "
                          "poids byte-identiques a PhishIntention ; requiert un run "
                          "independant pour figurer au panel.")],
        "contracts": contracts(),
    }
    json.dump(registry, open(os.path.join(OUT, "config_registry.json"), "w"),
              indent=2, ensure_ascii=False)

    # prompts verbatim
    pd = os.path.join(OUT, "prompts")
    os.makedirs(pd, exist_ok=True)
    open(os.path.join(pd, "vlm_system.txt"), "w").write(SYSTEM_PROMPT)
    open(os.path.join(pd, "vlm_user_template.txt"), "w").write(USER_TMPL)

    # empreintes CSV
    with open(os.path.join(OUT, "file_hashes.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["path", "sha256", "bytes"])
        for path, h, b in files:
            w.writerow([path, h, b])

    # lecture humaine
    write_md(registry)
    print(f"registre : {len(entries)} configs ({sum(1 for e in entries if e['family']=='reference-based')} reference + "
          f"{sum(1 for e in entries if e['family']=='vlm')} VLM), DynaPhish exclu")
    print(f"empreintes : {len(files)} fichiers")
    print(f"-> provenance/config_registry.json, .md, file_hashes.csv, prompts/")


def write_md(reg):
    L = ["# Registre des configurations (gel du protocole E00)", "",
         f"Genere {reg['generated_utc']}. Machine : {reg['hardware']['machine']}, "
         f"{reg['hardware']['system']}, Python {reg['hardware']['python']}.", "",
         reg["note"], "",
         f"**Provenance** — {reg['provenance_policy']}", "",
         "## Panel", "",
         "| id | famille | interfaces (capture/domaine/html/ref/interaction) | liste ref | seuil | detecteur complet ? |",
         "|---|---|---|---|---|---|"]
    for e in reg["panel"]:
        i = e["interfaces"]
        iv = "/".join("O" if i[k] else "-" for k in
                      ("screenshot", "domain", "html", "references", "interaction"))
        L.append(f"| {e['id']} | {e['family']} | {iv} | {e.get('reference_list') or '-'} | "
                 f"{e.get('threshold', '-')} | {'oui' if e.get('is_full_phishing_detector') else 'non'} |")
    L += ["", "Configs de similarite visuelle (non detecteurs complets) : "
          + ", ".join(e["id"] for e in reg["panel"] if not e.get("is_full_phishing_detector"))
          + ".", "",
          "## VLM — provenance d'API", "",
          "| id | modele demande | fournisseur | modele retourne | request id | date UTC |",
          "|---|---|---|---|---|---|"]
    for e in reg["panel"]:
        if e["family"] != "vlm":
            continue
        L.append(f"| {e['id']} | `{e['requested_model_id']}` | {e['provider']} | "
                 f"{e['returned_model_id']} | {e['request_id']} | {e['run_datetime_utc']} |")
    L += ["", "> Les champs `unknown` n'ont pas ete captures a l'execution historique et "
          "ne sont pas deduits du nom du modele. Le run sosie v2 et les suivants les "
          "capturent (voir CHANGELOG).", "",
          "## Exclusions", ""]
    for x in reg["excluded"]:
        L.append(f"- **{x['id']}** : {x['reason']}")
    L += ["", "## Contrats verifies", ""]
    for k, v in reg["contracts"].items():
        L.append(f"### {k} — {v['status']}")
        for kk, vv in v.items():
            if kk != "status":
                L.append(f"- **{kk}** : {vv}")
        L.append("")
    open(os.path.join(HERE, "config_registry.md"), "w").write("\n".join(L))


if __name__ == "__main__":
    main()

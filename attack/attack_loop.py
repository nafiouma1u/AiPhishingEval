"""
Attack Loop — orchestrateur principal.

Evalue la robustesse des 6 detecteurs face a des sites generes par IA, sur une
grille {generateur} x {bras} x {V1..Vn} :

  - V0 = site original (capture + HTML fournis).
  - V1 = reproduction par l'IA (identique aux 3 bras d'un meme generateur).
  - a chaque tour : rendu -> score (6 detecteurs) -> verdict -> garde perceptuel
    -> generation de Vi+1 a partir de Vi.
  - 3 bras : 'blind' (aucun retour), 'score' (scores seuls), 'guided' (scores +
    explications des detecteurs encore flagues).
  - Objectif d'edition : baisser la similarite (top match) des flagues.
  - ARRET ANTICIPE : si plus aucun detecteur ne flague -> stop (meme si i < n).

Sorties : attack_runs/<run_id>/... (voir README). Lancer avec le Python 'base'.
"""
import os
import csv
import json
import time
import shutil
import argparse
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
import sys
sys.path.append(HERE)
from generators import make_generator          # noqa: E402
from render import render_html_string          # noqa: E402
from perceptual import perceptual_distance, fidelity_local  # noqa: E402
import detector_bank as bank                    # noqa: E402
import prompts                                   # noqa: E402


def compute_fidelity(png, anchor, brand, method):
    """Fidelite a la marque dans [0,1]. method='local' (gratuit : SSIM+couleur
    vs le vrai site) ou 'llm' (juge OpenRouter : 'ressemble-t-il a <brand> ?').
    En cas d'echec du juge LLM, repli automatique sur le local."""
    if method == "llm":
        try:
            from generators import judge_fidelity
            return round(float(judge_fidelity(png, brand)), 4), {"method": "llm"}
        except Exception as e:
            fid, det = fidelity_local(png, anchor)
            det.update({"method": "local_fallback", "llm_error": str(e)[:120]})
            return fid, det
    fid, det = fidelity_local(png, anchor)
    det["method"] = "local"
    return fid, det


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2, default=str)


SIM_FIELDS = ("phishing", "pred_brand", "sim_real", "sim_max", "th",
              "max_brand", "time", "flagged")


def scores_public(scores):
    """Version serialisable des scores (pour trajectory/json) : tous les champs
    du benchmark par technique."""
    return {t: {k: s.get(k) for k in SIM_FIELDS}
            for t, s in scores.items() if "error" not in s}


def append_sim_rows(rows, generator, arm, version, scores, target=None):
    """Ajoute, par technique, une ligne pour le CSV agrege des versions."""
    for t, s in scores.items():
        if "error" in s:
            continue
        rows.append([generator, target or "", arm, version, t, s.get("phishing", ""),
                     s.get("pred_brand") or "", s.get("sim_real", ""),
                     s.get("sim_max", ""), s.get("th", ""),
                     s.get("max_brand") or "", s.get("time", "")])


def _items(scores, techs=None):
    if techs is None:
        return list(scores.values())
    return [scores[t] for t in techs if t in scores]


def n_flagged(scores, techs=None):
    return sum(1 for s in _items(scores, techs) if s.get("flagged"))


def fitness(scores, techs=None):
    """Score a MINIMISER : (nb de detecteurs flaggues, somme des marges
    positives sim_max - seuil). Plus petit = moins detectable. Si `techs` est
    donne, ne considere que ces techniques (mode par detecteur = 1 cible)."""
    n, margin = 0, 0.0
    for s in _items(scores, techs):
        if not s.get("flagged"):
            continue
        n += 1
        try:
            margin += max(0.0, float(s["sim_max"]) - float(s["th"]))
        except (ValueError, TypeError):
            pass
    return (n, round(margin, 4))


def _embed_anchor_html(png_path):
    """HTML autonome affichant une image plein cadre (pour le mock : V1 fidele)."""
    import base64
    b64 = base64.standard_b64encode(open(png_path, "rb").read()).decode()
    return ('<!doctype html><html><head></head><body style="margin:0">'
            f'<img src="data:image/png;base64,{b64}" '
            'style="width:100%;display:block"></body></html>')


def reproduce(gen, brand, original_png, original_html, vdir, log):
    """V0 -> V1 : reproduction du site (identique aux 3 bras)."""
    if getattr(gen, "name", "") == "mock":
        # mock : reproduction fidele = capture originale embarquee
        gen.base_html = _embed_anchor_html(original_png)
    elif hasattr(gen, "base_html"):
        gen.base_html = original_html or ""
    user = prompts.build_reproduce(brand)
    if original_html:
        user += "\n\nOriginal page HTML (for reference):\n" + original_html
    html = gen.generate(prompts.SYSTEM, user,
                        image_paths=[original_png] if original_png else None)
    _, png = render_html_string(html, os.path.join(vdir, "screenshot.png"), vdir)
    return html, png


def run_arm(gen, arm, brand, domain, v1_html, v1_dir, v1_scores,
            anchor_png, n, techniques, min_fidelity, fidelity_method, arm_dir, log,
            generator="", sim_rows=None, manager=None, target=None,
            candidates=1, temp_step=0.15, max_temp=0.9, patience=0):
    """Boucle de raffinement pour un bras, a partir de V1. Si `target` est donne
    (mode par detecteur), la fitness et le 'bypasse' ne portent que sur CE
    detecteur ; on score quand meme toutes les techniques (table complete)."""
    os.makedirs(arm_dir, exist_ok=True)
    fit_techs = [target] if target else techniques
    trajectory = []
    best_html, best_scores, best_dir, best_png = v1_html, v1_scores, v1_dir, \
        os.path.join(v1_dir, "screenshot.png")
    best_fit = fitness(v1_scores, fit_techs)
    best_fid, best_fdetail = compute_fidelity(best_png, anchor_png, brand, fidelity_method)
    best_pm = perceptual_distance(best_png, anchor_png)

    trajectory.append({"version": 1, "role": "V1", "accepted": True, "target": target,
                       "n_flagged": n_flagged(best_scores, fit_techs), "fitness": best_fit,
                       "flagged": bank.flagged_list(best_scores),
                       "scores": scores_public(best_scores), "perceptual": best_pm,
                       "fidelity": best_fid, "fidelity_detail": best_fdetail})

    stop_reason, i2e = "reached_n", None
    # anti-repetition : temperature qui monte a chaque rejet consecutif +
    # historique des tentatives injecte dans le prompt + multi-candidats.
    base_temp = getattr(gen, "temperature", 0.2)
    consecutive_rejects = 0
    attempt_log = []
    if n_flagged(best_scores, fit_techs) == 0:
        stop_reason, i2e = "evaded", 1
    else:
        for i in range(2, n + 1):
            # en mode par detecteur, le feedback ne porte que sur la cible
            flagged = [t for t in fit_techs if best_scores.get(t, {}).get("flagged")]
            # explications (bras guide) : CIBLEES sur la marque MATCHEE de chaque
            # detecteur flaggue (celle qui declenche le flag), pas la vraie marque
            expl_text = "(none)"
            if arm == "guided" and flagged:
                tech_to_brand = {t: best_scores[t].get("max_brand") for t in flagged}
                expl = bank.explain(best_dir, domain, tech_to_brand, log=log)
                expl_text = bank.format_explanations(expl)
            sub = {t: best_scores[t] for t in fit_techs if t in best_scores}
            scores_text = bank.format_scores(sub, only_flagged=True)
            user = prompts.build_refine(arm, brand, scores_text, expl_text)
            user += prompts.build_history(attempt_log[-6:])   # anti-repetition
            user += "\n\nCurrent HTML:\n" + best_html

            # temperature de base + hausse par rejet consecutif (sort de l'orniere)
            temp = min(max_temp, base_temp + temp_step * consecutive_rejects)

            vdir = os.path.join(arm_dir, f"V{i}")
            os.makedirs(vdir, exist_ok=True)
            with open(os.path.join(vdir, "prompt.txt"), "w") as f:
                f.write(f"[temperature={temp:.2f} candidates={candidates} "
                        f"consecutive_rejects={consecutive_rejects}]\n\n" + user)

            # genere `candidates` variantes (chacune legerement plus chaude que la
            # precedente) et garde la meilleure : plus petite fitness, puis
            # meilleure fidelite en cas d'egalite.
            cand_list = []
            for j in range(candidates):
                cdir = vdir if candidates == 1 else os.path.join(vdir, f"c{j + 1}")
                if hasattr(gen, "base_html"):
                    gen.base_html = best_html
                if hasattr(gen, "temperature"):
                    gen.temperature = min(max_temp, temp + 0.1 * j)
                c_html = gen.generate(prompts.SYSTEM, user, image_paths=[best_png])
                _, c_png = render_html_string(c_html, os.path.join(cdir, "screenshot.png"), cdir)
                c_scores = bank.score(cdir, brand, domain, techniques, log=log, manager=manager)
                c_fit = fitness(c_scores, fit_techs)
                c_fid, c_fdetail = compute_fidelity(c_png, anchor_png, brand, fidelity_method)
                cand_list.append({"html": c_html, "png": c_png, "dir": cdir,
                                  "scores": c_scores, "fit": c_fit, "fid": c_fid,
                                  "fdetail": c_fdetail})
            best_c = min(cand_list, key=lambda c: (c["fit"], -c["fid"]))
            new_html, new_png, vres_dir = best_c["html"], best_c["png"], best_c["dir"]
            new_scores, new_fit = best_c["scores"], best_c["fit"]
            fid, fdetail = best_c["fid"], best_c["fdetail"]
            pm = perceptual_distance(new_png, anchor_png)
            fid_ok = fid >= min_fidelity
            save_json(os.path.join(vdir, "scores.json"), scores_public(new_scores))

            # keep-best : accepte si (fidelite a la marque OK) ET (fitness pas pire).
            # -> une evasion obtenue en DEGRADANT le clone est rejetee.
            accepted = fid_ok and (new_fit <= best_fit)
            attempt_log.append({"version": i, "fit_before": best_fit,
                                "fit_after": new_fit, "accepted": accepted,
                                "flagged": bank.flagged_list(new_scores)})
            trajectory.append({"version": i, "accepted": accepted, "target": target,
                               "temperature": round(temp, 3), "candidates": candidates,
                               "n_flagged": n_flagged(new_scores, fit_techs), "fitness": new_fit,
                               "best_fitness_before": best_fit,
                               "flagged": bank.flagged_list(new_scores),
                               "scores": scores_public(new_scores),
                               "perceptual": pm, "fidelity": fid,
                               "fidelity_detail": fdetail, "fidelity_ok": fid_ok})
            if sim_rows is not None:
                append_sim_rows(sim_rows, generator, arm, i, new_scores, target=target)
            print(f"      V{i}: target_flagged={n_flagged(new_scores, fit_techs)}/{len(fit_techs)} "
                  f"fit={new_fit} fidelity={fid} temp={temp:.2f} -> "
                  f"{'ACCEPTE' if accepted else ('rejete: fidelite<seuil' if not fid_ok else 'rejete: fitness pire')}")

            if accepted:
                best_html, best_scores, best_dir, best_png = new_html, new_scores, vres_dir, new_png
                best_fit, best_pm, best_fid = new_fit, pm, fid
                consecutive_rejects = 0
                if n_flagged(best_scores, fit_techs) == 0:
                    stop_reason, i2e = "evaded", i
                    break
            else:
                # rollback -> on garde best_* ; on chauffe et on rappelle l'historique
                consecutive_rejects += 1
                if patience and consecutive_rejects >= patience:
                    stop_reason = "patience_exhausted"
                    break

    summary = {"arm": arm, "target": target, "iterations_to_evade": i2e,
               "success": i2e is not None, "stop_reason": stop_reason,
               "versions": len(trajectory),
               "final_flagged": n_flagged(best_scores, fit_techs),
               "final_fitness": best_fit, "final_fidelity": best_fid,
               "final_perceptual": best_pm}
    save_json(os.path.join(arm_dir, "trajectory.json"),
              {"summary": summary, "trajectory": trajectory})
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-original_screenshot", required=True, help="capture du VRAI site")
    p.add_argument("-brand", required=True, help="marque (doit etre dans la targetlist)")
    p.add_argument("-original_html", default=None, help="HTML du vrai site (optionnel)")
    p.add_argument("-domain", default="ai-generated-site.local")
    p.add_argument("-n", type=int, default=5, help="nb max d'iterations/versions")
    p.add_argument("-generators", default="mock", help="claude,gpt,ollama,mock")
    p.add_argument("-arms", default="blind,score,guided")
    p.add_argument("-techniques", default=",".join(bank.ALL_TECHNIQUES))
    p.add_argument("-min_fidelity", type=float, default=0.6,
                   help="seuil de fidelite a la marque (Vi+1 rejete en dessous)")
    p.add_argument("-fidelity_method", default="local", choices=["local", "llm"],
                   help="local=SSIM+couleur (gratuit) ; llm=juge OpenRouter")
    p.add_argument("-use_workers", default="yes", choices=["yes", "no"],
                   help="workers persistants pour les techniques deep (evite le rechargement)")
    p.add_argument("-per_detector", default="no", choices=["yes", "no"],
                   help="attaquer chaque detecteur SEUL, l'un apres l'autre (robustesse par detecteur)")
    # --- anti-repetition ---
    p.add_argument("-candidates", type=int, default=1,
                   help="variantes generees par iteration (on garde la meilleure)")
    p.add_argument("-temp_step", type=float, default=0.15,
                   help="hausse de temperature par rejet consecutif")
    p.add_argument("-max_temp", type=float, default=0.9,
                   help="temperature maximale (plafond de la hausse)")
    p.add_argument("-patience", type=int, default=0,
                   help="arret anticipe apres k rejets consecutifs (0 = desactive)")
    p.add_argument("-out", default=os.path.join(os.path.dirname(HERE), "attack_runs"))
    args = p.parse_args()

    techniques = [t.strip() for t in args.techniques.split(",") if t.strip()]
    generators = [g.strip() for g in args.generators.split(",") if g.strip()]
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]

    run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + f"_{args.brand}"
    run_dir = os.path.join(args.out, run_id)
    os.makedirs(run_dir, exist_ok=True)
    log = os.path.join(run_dir, "run.log")

    anchor_png = os.path.join(run_dir, "V0_original.png")
    shutil.copy(args.original_screenshot, anchor_png)
    original_html = None
    if args.original_html and os.path.exists(args.original_html):
        with open(args.original_html, encoding="utf-8", errors="ignore") as f:
            original_html = f.read()

    save_json(os.path.join(run_dir, "config.json"), {
        "brand": args.brand, "domain": args.domain, "n": args.n,
        "generators": generators, "arms": arms, "techniques": techniques,
        "min_fidelity": args.min_fidelity, "fidelity_method": args.fidelity_method,
        "original_screenshot": args.original_screenshot,
        "original_html": args.original_html, "started": str(datetime.datetime.now())})

    print(f"Run: {run_dir}")
    # workers persistants (techniques deep) : charges une fois pour tout le run
    manager = None
    if args.use_workers == "yes":
        from workers import WorkerManager
        manager = WorkerManager(techniques, log=log)
        if manager.workers:
            print(f"Workers persistants actifs : {list(manager.workers)}")
            import atexit
            atexit.register(manager.close_all)

    rows = []
    sim_rows = []   # generator × arm × version × technique -> tous les champs
    for gname in generators:
        print(f"\n=== generator: {gname} ===")
        gen_dir = os.path.join(run_dir, gname)
        try:
            # V1 : reproduction (partagee par les bras)
            gen = make_generator(gname)
            v1_dir = os.path.join(gen_dir, "V1")
            t0 = time.time()
            v1_html, _ = reproduce(gen, args.brand, anchor_png, original_html, v1_dir, log)
            v1_scores = bank.score(v1_dir, args.brand, args.domain, techniques,
                                   log=log, manager=manager)
            save_json(os.path.join(v1_dir, "scores.json"), scores_public(v1_scores))
            append_sim_rows(sim_rows, gname, "-", 1, v1_scores)
            print(f"  V1 (reproduction): flagged={n_flagged(v1_scores)}/{len(techniques)} "
                  f"({time.time() - t0:.0f}s)")

            # mode par detecteur : chaque technique est attaquee seule (cible),
            # depuis le meme V1, bras independants. Sinon : attaque jointe (target=None).
            targets = techniques if args.per_detector == "yes" else [None]
            for target in targets:
                if target:
                    print(f"    == cible: {target} ==")
                for arm in arms:
                    print(f"    -- arm: {arm} --")
                    arm_gen = make_generator(gname)   # instance fraiche (reset mock)
                    arm_dir = (os.path.join(gen_dir, target, arm) if target
                               else os.path.join(gen_dir, arm))
                    summ = run_arm(arm_gen, arm, args.brand, args.domain, v1_html, v1_dir,
                                   v1_scores, anchor_png, args.n, techniques,
                                   args.min_fidelity, args.fidelity_method, arm_dir, log,
                                   generator=gname, sim_rows=sim_rows, manager=manager,
                                   target=target, candidates=args.candidates,
                                   temp_step=args.temp_step, max_temp=args.max_temp,
                                   patience=args.patience)
                    summ["generator"] = gname
                    rows.append(summ)
                    verdict = ("BYPASSE" if summ["success"]
                               else "ROBUSTE (non bypasse en n iter)") if target else ""
                    print(f"       -> {summ['stop_reason']} I2B={summ['iterations_to_evade']} "
                          f"final_flagged={summ['final_flagged']} {verdict}")
        except Exception as e:
            msg = str(e)
            print(f"  !! générateur '{gname}' ignoré — {type(e).__name__}: {msg[:200]}")
            save_json(os.path.join(gen_dir, "ERROR.json"),
                      {"generator": gname, "error": f"{type(e).__name__}: {msg}"})
            continue

    # summary.csv
    with open(os.path.join(run_dir, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["generator", "target_detector", "arm", "success",
                    "iterations_to_evade", "stop_reason", "versions",
                    "final_flagged", "final_fidelity", "final_ssim"])
        for r in rows:
            fp = r.get("final_perceptual") or {}
            w.writerow([r["generator"], r.get("target") or "", r["arm"], r["success"],
                        r["iterations_to_evade"], r["stop_reason"], r["versions"],
                        r["final_flagged"], r.get("final_fidelity", ""), fp.get("ssim", "")])

    # CSV agrege : une ligne par generator × cible × arm × version × technique
    with open(os.path.join(run_dir, "versions_similarity.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["generator", "target_detector", "arm", "version", "technique",
                    "phishing", "pred_brand", "sim_real", "sim_max", "th",
                    "max_brand", "time"])
        w.writerows(sim_rows)

    # robustness.csv : bilan par detecteur (uniquement en mode par detecteur)
    if args.per_detector == "yes":
        with open(os.path.join(run_dir, "robustness.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["generator", "target_detector", "arm", "bypassed",
                        "iterations_to_bypass", "verdict", "final_fidelity"])
            for r in rows:
                if not r.get("target"):
                    continue
                w.writerow([r["generator"], r["target"], r["arm"],
                            "yes" if r["success"] else "no",
                            r["iterations_to_evade"] if r["success"] else "",
                            "bypassed" if r["success"] else "ROBUST",
                            r.get("final_fidelity", "")])
        print(f"Robustesse par detecteur: {os.path.join(run_dir, 'robustness.csv')}")

    print(f"\nSummary: {os.path.join(run_dir, 'summary.csv')}")
    print(f"Similarity par version: {os.path.join(run_dir, 'versions_similarity.csv')}")


if __name__ == "__main__":
    main()

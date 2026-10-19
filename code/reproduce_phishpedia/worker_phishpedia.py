"""
Worker persistant - Phishpedia (env_phishpedia).

Charge le RCNN + le Siamese + les embeddings de la targetlist (cache) UNE SEULE
FOIS, puis reste en vie : il lit des requetes JSON sur stdin (une par ligne) et
renvoie les scores sur stdout (une ligne JSON), sans jamais recharger.

Protocole :
  entree  : {"screenshot": "<abspath>", "brand": "Paypal", "domain": "paypal.com"}
            {"cmd": "quit"}
  sortie  : {"phishing","flagged","pred_brand","sim_real","sim_max","th",
             "max_brand","time"}   (scores normalises [0,1], higher=more_similar)

Lancer avec le python de l'env : .../envs/env_phishpedia/bin/python worker_phishpedia.py
                                  -targetlist=... -siamese_weights=...
"""
import os
import sys
import json
import time
import argparse
import numpy as np
from PIL import Image

from train_ob.inference_ob import pred_rcnn, config_rcnn
from train_siamese.inference_siamese import pred_siamese
from train_siamese.utils import brand_converter
from siamese import phishpedia_config, phishpedia_config_easy, phishpedia_classifier_logo

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import normalize_similarity, norm_brand  # noqa: E402

TECH = "phishpedia"
SCORE_TYPE = "cosine_similarity(logo)"
DIRECTION = "higher=more_similar"


def load(targetlist, weights):
    ele = config_rcnn("configs/faster_rcnn.yaml", "models/model_final.pth",
                      conf_threshold=0.05, device="cpu")
    tag = os.path.basename(targetlist.rstrip("/"))
    cf, cff = f"models/cache_{tag}_logo_feats.npy", f"models/cache_{tag}_logo_files.npy"
    if os.path.exists(cf) and os.path.exists(cff):
        model = phishpedia_config_easy(num_classes=277, weights_path=weights)
        feats, files = np.load(cf), np.load(cff)
    else:
        model, feats, files = phishpedia_config(num_classes=277, weights_path=weights,
                                                targetlist_path=targetlist)
        np.save(cf, feats)
        np.save(cff, files)
    # brand de chaque reference (pour sim_real)
    brands = np.array([norm_brand(os.path.basename(os.path.dirname(str(p)))) for p in files])
    return ele, model, feats, files, brands


def score_one(ele, model, feats, files, brands, shot, brand, domain, ts):
    t0 = time.time()
    out = {"phishing": "no", "flagged": False, "pred_brand": None,
           "sim_real": "", "sim_max": "", "th": normalize_similarity(ts, SCORE_TYPE, DIRECTION),
           "max_brand": None, "time": 0.0}
    if not os.path.exists(shot):
        out["time"] = round(time.time() - t0, 4)
        out["note"] = "screenshot_missing"
        return out
    boxes, _, _, _ = pred_rcnn(im=shot, predictor=ele)
    boxes = boxes.detach().cpu().numpy()
    if len(boxes) == 0:
        out["time"] = round(time.time() - t0, 4)
        return out

    # embedding du logo detecte (1re box)
    b = boxes[0]
    cropped = Image.open(shot).crop((b[0], b[1], b[2], b[3]))
    feat = pred_siamese(img=cropped, model=model)
    sims = feats @ feat.T                     # cosinus vs TOUTE la targetlist

    # sim_max (meilleur match toutes marques)
    j = int(np.argmax(sims))
    sim_max = float(sims[j])
    max_brand = brand_converter(os.path.basename(os.path.dirname(str(files[j]))))
    out["sim_max"] = normalize_similarity(sim_max, SCORE_TYPE, DIRECTION)
    out["max_brand"] = max_brand

    # sim_real (vs la vraie marque uniquement, via le meme cache)
    mask = brands == norm_brand(brand)
    if mask.any():
        out["sim_real"] = normalize_similarity(float(sims[mask].max()), SCORE_TYPE, DIRECTION)

    # verdict fidele au pipeline (seuil + alignement + domaine)
    pred_target, _, conf = phishpedia_classifier_logo(
        logo_boxes=boxes, domain_map_path="models/domain_map.pkl", model=model,
        logo_feat_list=feats, file_name_list=files, url=domain, shot_path=shot, ts=ts)
    if pred_target is not None:
        out["phishing"], out["flagged"] = "yes", True
        out["pred_brand"] = brand_converter(pred_target)
    out["time"] = round(time.time() - t0, 4)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-targetlist", default="../../data/targetlist/expand277")
    p.add_argument("-siamese_weights", default="models/bit.pth.tar")
    p.add_argument("-threshold", type=float, default=0.83)
    args = p.parse_args()

    # stdout propre pour le protocole JSON : tout le bruit des libs -> stderr,
    # seules les reponses vont sur le vrai stdout.
    real_out = sys.stdout
    sys.stdout = sys.stderr

    ele, model, feats, files, brands = load(args.targetlist, args.siamese_weights)
    print(f"[{TECH}] READY ({len(feats)} logos)", file=sys.stderr, flush=True)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as e:
            print(json.dumps({"error": f"bad_request:{e}"}), file=real_out, flush=True)
            continue
        if req.get("cmd") == "quit":
            break
        try:
            res = score_one(ele, model, feats, files, brands,
                            req["screenshot"], req.get("brand", ""),
                            req.get("domain", "ai-generated-site.local"), args.threshold)
        except Exception as e:
            res = {"error": f"score_error:{e}", "flagged": False}
        print(json.dumps(res), file=real_out, flush=True)


if __name__ == "__main__":
    main()

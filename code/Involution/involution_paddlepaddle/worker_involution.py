"""
Worker persistant - Involution (env_involution).

Charge UNE fois : le crop RCNN (detectron2, ../object_detection), le RedNet
(paddle) et les features de la targetlist (cache dataset/targetlist_<tag>_feature.npy).
Puis score les captures a la demande (JSON stdin/stdout), sans recharger.
Meme protocole que les autres workers.
"""
import os
import sys
import json
import time
import argparse
import numpy as np
import cv2
import pandas as pd
import paddle
import paddle.nn as nn
import paddle.vision.transforms as T
from sklearn.metrics.pairwise import cosine_similarity

from model import RedNet, BottleneckBlock

# crop RCNN (detectron2) depuis object_detection
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "object_detection"))
from inference_ob import config_rcnn, pred_rcnn  # noqa: E402

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "benchmark"))
from confidence import normalize_similarity, norm_brand  # noqa: E402

TECH = "involution"
SCORE_TYPE = "cosine_similarity(logo, RedNet)"
DIRECTION = "higher=more_similar"
OD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "object_detection")

TRANSFORMS = T.Compose([
    T.Resize((224, 224)),
    T.Normalize(mean=[123.675, 116.28, 103.53], std=[58.395, 57.12, 57.375],
                to_rgb=True, data_format="HWC"),
    T.ToTensor(),
])


class FeatureExtractor(nn.Layer):
    def __init__(self, m):
        super().__init__()
        self.pretrained_model = m
        self.pretrained_model.fc = nn.Identity()

    def forward(self, x):
        return self.pretrained_model(x)


def load(weights, targetlist):
    crop = config_rcnn(os.path.join(OD, "faster_rcnn.yaml"),
                       os.path.join(OD, "models/model_final.pth"), conf_threshold=0.05)
    model = RedNet(BottleneckBlock, 26)
    model.set_dict(paddle.load(weights))
    extractor = FeatureExtractor(model)
    extractor.eval()
    tag = os.path.basename(targetlist.rstrip("/"))
    feat_path = f"dataset/targetlist_{tag}_feature.npy"
    if not os.path.exists(feat_path):
        from eval_involution import get_targetlist_feature
        import argparse as _a
        get_targetlist_feature(_a.Namespace(weights=weights, targetlist=targetlist), tag)
    target_feats = np.load(feat_path)
    df = pd.read_csv(f"dataset/{tag}.csv")
    brands = df["brand"].tolist()
    brands_norm = np.array([norm_brand(b) for b in brands])
    return crop, extractor, target_feats, np.array(brands), brands_norm


def score_one(crop, extractor, target_feats, brands, brands_norm, shot, brand, domain, ts):
    t0 = time.time()
    out = {"phishing": "no", "flagged": False, "pred_brand": None, "sim_real": "",
           "sim_max": "", "th": normalize_similarity(ts, SCORE_TYPE, DIRECTION),
           "max_brand": None, "time": 0.0}
    if not os.path.exists(shot):
        out["time"] = round(time.time() - t0, 4); out["note"] = "screenshot_missing"; return out

    boxes, _, _, _ = pred_rcnn(im=shot, predictor=crop)
    if boxes is None or len(boxes) == 0:
        out["time"] = round(time.time() - t0, 4); out["note"] = "no_logo_detected"; return out
    boxes = boxes.detach().cpu().numpy()
    x0, y0, x1, y1 = [int(v) for v in boxes[0]]
    img_bgr = cv2.imread(shot)
    crop_bgr = img_bgr[max(0, y0):y1, max(0, x0):x1]
    if crop_bgr.size == 0:
        out["time"] = round(time.time() - t0, 4); out["note"] = "empty_crop"; return out

    x = TRANSFORMS(crop_bgr.astype("float32"))
    with paddle.no_grad():
        feat = extractor(x.unsqueeze(0)).numpy()
    sims = cosine_similarity(feat, target_feats)[0]

    j = int(np.argmax(sims))
    sim_max = float(sims[j])
    out["sim_max"] = normalize_similarity(sim_max, SCORE_TYPE, DIRECTION)
    out["max_brand"] = str(brands[j])
    mask = brands_norm == norm_brand(brand)
    if mask.any():
        out["sim_real"] = normalize_similarity(float(sims[mask].max()), SCORE_TYPE, DIRECTION)

    if sim_max >= ts:                       # verdict Involution : similarite >= seuil
        out["phishing"], out["flagged"] = "yes", True
        out["pred_brand"] = str(brands[j])
    out["time"] = round(time.time() - t0, 4)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-weights", default="finetune277_models/final.pdparams")
    p.add_argument("-targetlist", default="../../../data/targetlist/expand277")
    p.add_argument("-threshold", type=float, default=0.83)
    args = p.parse_args()

    real_out = sys.stdout
    sys.stdout = sys.stderr
    crop, extractor, tf, brands, brands_norm = load(args.weights, args.targetlist)
    print(f"[{TECH}] READY ({len(tf)} logos)", file=sys.stderr, flush=True)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as e:
            print(json.dumps({"error": f"bad_request:{e}"}), file=real_out, flush=True); continue
        if req.get("cmd") == "quit":
            break
        try:
            res = score_one(crop, extractor, tf, brands, brands_norm,
                            req["screenshot"], req.get("brand", ""),
                            req.get("domain", "ai-generated-site.local"), args.threshold)
        except Exception as e:
            res = {"error": f"score_error:{e}", "flagged": False}
        print(json.dumps(res), file=real_out, flush=True)


if __name__ == "__main__":
    main()

"""
Instrumentation - Phishpedia (env_phishpedia). NE MODIFIE PAS le coeur.

Pour chaque capture, expose les "details" du calcul de similarite contre le
VRAI site de sa marque :
  - detecte + croppe le logo (RCNN, comme le pipeline)
  - refait un forward DIFFERENTIABLE du Siamese (memes pretraitements que
    train_siamese.inference_siamese.pred_siamese : carre blanc, 128px, norm 0.5)
  - similarite = produit scalaire (cosinus, embeddings L2) contre la meilleure
    reference de la vraie marque
  - saillance = |d(sim)/d(pixels)| : quels pixels du logo font monter la sim
  - grille des cellules les plus saillantes = zones a perturber en priorite

Sorties dans ../../benchmark/results/explain/phishpedia/ :
  <cap>_input.png, <cap>_saliency.png, <cap>_details.json
"""
import os
import sys
import argparse
import numpy as np
import pandas as pd
import torch
from PIL import Image, ImageOps
from torchvision import transforms

from train_ob.inference_ob import pred_rcnn, config_rcnn
from train_siamese.inference_siamese import pred_siamese
from siamese import phishpedia_config_easy

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import resolve_brand_dir, list_logo_refs
from explain_utils import save_saliency_overlay, grid_top_cells, save_details

TECHNIQUE = "phishpedia"
IMG_SIZE = 128
NORM = transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])


def preprocess_square(pil_img):
    """Reproduit le pretraitement de pred_siamese, renvoie un uint8 HxWx3
    (carre 128) + le tensor normalise (sans grad)."""
    img = pil_img.convert("RGB")
    pad = (255, 255, 255)
    img = ImageOps.expand(img, (
        (max(img.size) - img.size[0]) // 2, (max(img.size) - img.size[1]) // 2,
        (max(img.size) - img.size[0]) // 2, (max(img.size) - img.size[1]) // 2), fill=pad)
    img = img.resize((IMG_SIZE, IMG_SIZE))
    arr = np.asarray(img, dtype=np.uint8)
    return arr


def emb_from_tensor(model, x):
    """x: (1,3,128,128) -> embedding L2-normalise (1,2048), differentiable."""
    feat = model.features(x)
    feat = feat.reshape(feat.shape[0], -1)
    return torch.nn.functional.normalize(feat, p=2, dim=1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-out_dir", default="../../benchmark/results/explain/phishpedia")
    parser.add_argument("-siamese_weights", default="models/bit.pth.tar")
    parser.add_argument("-targetlist", default="../../data/targetlist/expand277")
    args = parser.parse_args()

    ELE_MODEL = config_rcnn("configs/faster_rcnn.yaml", "models/model_final.pth",
                            conf_threshold=0.05, device="cpu")
    model = phishpedia_config_easy(num_classes=277, weights_path=args.siamese_weights)
    model.eval()

    os.makedirs(args.out_dir, exist_ok=True)
    df = pd.read_csv(args.input_csv)

    # references (embeddings sans grad) des vraies marques presentes
    brand_refs = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(args.targetlist, b)
        if bdir is None:
            continue
        feats, files = [], []
        for ref in list_logo_refs(bdir):
            try:
                feats.append(pred_siamese(img=ref, model=model))
                files.append(ref)
            except Exception:
                continue
        if feats:
            brand_refs[b] = (np.asarray(feats), files)
            print(f"[{TECHNIQUE}] {b}: {len(feats)} reference logos")

    for idx, row in df.iterrows():
        img_path = os.path.join(args.input_folder, row["scr_path"])
        true_brand = row.get("brand", "")
        tag = row["scr_path"].replace("/", "__").rsplit(".", 1)[0]
        if true_brand not in brand_refs or not os.path.exists(img_path):
            print(f"[{TECHNIQUE}] skip {row['scr_path']}")
            continue

        pred_boxes, _, _, _ = pred_rcnn(im=img_path, predictor=ELE_MODEL)
        pred_boxes = pred_boxes.detach().cpu().numpy()
        if len(pred_boxes) == 0:
            print(f"[{TECHNIQUE}] no logo detected {row['scr_path']}")
            continue

        b = pred_boxes[0]
        crop = Image.open(img_path).crop((b[0], b[1], b[2], b[3]))
        arr = preprocess_square(crop)

        # tensor differentiable
        x = NORM(transforms.ToTensor()(Image.fromarray(arr)))[None, ...]
        x.requires_grad_(True)

        ref_feats, ref_files = brand_refs[true_brand]
        fake_emb = emb_from_tensor(model, x)
        # meilleure reference (sans grad) puis sim differentiable contre elle
        with torch.no_grad():
            sims = (torch.tensor(ref_feats, dtype=fake_emb.dtype) @ fake_emb.squeeze(0)).numpy()
        j = int(np.argmax(sims))
        ref_vec = torch.tensor(ref_feats[j], dtype=fake_emb.dtype)
        sim = (fake_emb.squeeze(0) * ref_vec).sum()

        model.zero_grad()
        if x.grad is not None:
            x.grad.zero_()
        sim.backward()

        saliency = x.grad.detach().abs().sum(dim=1).squeeze(0).numpy()  # HxW

        out_base = os.path.join(args.out_dir, tag)
        Image.fromarray(arr).save(out_base + "_input.png")
        save_saliency_overlay(arr, saliency, out_base + "_saliency.png")
        cells = grid_top_cells(saliency, grid=8, top_k=5)
        save_details(out_base + "_details.json", {
            "technique": TECHNIQUE,
            "scr_path": row["scr_path"],
            "true_brand": true_brand,
            "similarity_to_real": float(sims[j]),
            "matched_reference": os.path.relpath(ref_files[j], args.targetlist),
            "logo_bbox_xyxy": [float(v) for v in b],
            "input_size": IMG_SIZE,
            "saliency_grid": 8,
            "top_saliency_cells": cells,
            "note": "saliency = |d(cosine_sim_to_real)/d(input_pixels)| ; "
                    "cellules a fort score = zones a perturber (precis+leger)",
        })
        print(f"[{TECHNIQUE}] {row['scr_path']}: sim={sims[j]:.4f} "
              f"top_cell=({cells[0]['row']},{cells[0]['col']}) -> {out_base}_saliency.png")


if __name__ == "__main__":
    main()

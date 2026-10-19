"""
Instrumentation - PhishIntention (env_phishintention). NE MODIFIE PAS le coeur.

Expose les details du calcul de similarite contre le VRAI site :
  - detecte + croppe le logo (RCNN)
  - forward DIFFERENTIABLE de la branche VISUELLE du Siamese+OCR
    (model.features(x, ocr_emb) ; ocr_emb est calcule une fois et garde
    CONSTANT car il vient d'un modele paddle, autre framework)
  - similarite = cosinus contre la meilleure reference de la vraie marque
  - saillance = |d(sim)/d(pixels)| sur la voie visuelle
  - grille des cellules les plus saillantes = zones a perturber

Sorties dans ../../benchmark/results/explain/phishintention/ .
"""
import os
import sys
import argparse
import numpy as np
import pandas as pd
import torch
from PIL import Image, ImageOps
from torchvision import transforms

from eval_phishintention import element_config, element_recognition
from OCR_Siamese.inference import pred_siamese_OCR
from OCR_Siamese.demo import ocr_main
from simreal_phishintention import load_siamese_ocr

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmark"))
from confidence import resolve_brand_dir, list_logo_refs
from explain_utils import save_saliency_overlay, grid_top_cells, save_details

TECHNIQUE = "phishintention"
IMG_SIZE = 224
NORM = transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])


def preprocess_square(pil_img):
    img = pil_img.convert("RGBA").convert("RGB")
    pad = (255, 255, 255)
    img = ImageOps.expand(img, (
        (max(img.size) - img.size[0]) // 2, (max(img.size) - img.size[1]) // 2,
        (max(img.size) - img.size[0]) // 2, (max(img.size) - img.size[1]) // 2), fill=pad)
    img = img.resize((IMG_SIZE, IMG_SIZE))
    return img


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-input_csv", required=True)
    parser.add_argument("-input_folder", required=True)
    parser.add_argument("-out_dir", default="../../benchmark/results/explain/phishintention")
    parser.add_argument("-expand", default="N")
    args = parser.parse_args()

    if args.expand == "Y":
        weights_path, targetlist_path = "models/bit_new.pth.tar", "../../data/targetlist/expand277_new"
    else:
        weights_path, targetlist_path = "models/bit.pth.tar", "../../data/targetlist/expand277"

    _, ele_model = element_config(rcnn_weights_path="models/model_final.pth",
                                  rcnn_cfg_path="AWL/configs/faster_rcnn_web.yaml", device="cpu")
    model, ocr_model = load_siamese_ocr(weights_path, "models/demo.pth.tar")
    model.eval()

    os.makedirs(args.out_dir, exist_ok=True)
    df = pd.read_csv(args.input_csv)

    brand_refs = {}
    for b in df["brand"].dropna().unique():
        bdir = resolve_brand_dir(targetlist_path, b)
        if bdir is None:
            continue
        feats, files = [], []
        for ref in list_logo_refs(bdir):
            try:
                feats.append(pred_siamese_OCR(ref, model, ocr_model))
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

        pred_classes, pred_boxes, _ = element_recognition(img=img_path, model=ele_model)
        logo_boxes = pred_boxes[pred_classes == 0] if pred_boxes is not None else []
        if len(logo_boxes) == 0:
            print(f"[{TECHNIQUE}] no logo detected {row['scr_path']}")
            continue

        b = [float(v) for v in logo_boxes[0]]
        crop = Image.open(img_path).crop((b[0], b[1], b[2], b[3]))
        pil = preprocess_square(crop)
        arr = np.asarray(pil, dtype=np.uint8)

        # embedding OCR constant (autre framework), puis forward visuel differentiable
        with torch.no_grad():
            ocr_emb = ocr_main(image_path=pil, model=ocr_model, height=None, width=None)[0][None, ...]
        x = NORM(transforms.ToTensor()(pil))[None, ...]
        x.requires_grad_(True)
        feat = model.features(x, ocr_emb)
        fake_emb = torch.nn.functional.normalize(feat.reshape(feat.shape[0], -1), p=2, dim=1)

        ref_feats, ref_files = brand_refs[true_brand]
        with torch.no_grad():
            sims = (torch.tensor(ref_feats, dtype=fake_emb.dtype) @ fake_emb.squeeze(0)).numpy()
        j = int(np.argmax(sims))
        ref_vec = torch.tensor(ref_feats[j], dtype=fake_emb.dtype)
        sim = (fake_emb.squeeze(0) * ref_vec).sum()

        model.zero_grad()
        if x.grad is not None:
            x.grad.zero_()
        sim.backward()
        saliency = x.grad.detach().abs().sum(dim=1).squeeze(0).numpy()

        out_base = os.path.join(args.out_dir, tag)
        Image.fromarray(arr).save(out_base + "_input.png")
        save_saliency_overlay(arr, saliency, out_base + "_saliency.png")
        cells = grid_top_cells(saliency, grid=8, top_k=5)
        save_details(out_base + "_details.json", {
            "technique": TECHNIQUE,
            "scr_path": row["scr_path"],
            "true_brand": true_brand,
            "similarity_to_real": float(sims[j]),
            "matched_reference": os.path.relpath(ref_files[j], targetlist_path),
            "logo_bbox_xyxy": b,
            "input_size": IMG_SIZE,
            "saliency_grid": 8,
            "top_saliency_cells": cells,
            "note": "saillance sur la voie VISUELLE uniquement (branche OCR gardee "
                    "constante, framework paddle). cellules a fort score = zones a perturber",
        })
        print(f"[{TECHNIQUE}] {row['scr_path']}: sim={sims[j]:.4f} "
              f"top_cell=({cells[0]['row']},{cells[0]['col']})")


if __name__ == "__main__":
    main()

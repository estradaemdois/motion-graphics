#!/usr/bin/env python3
"""Filtro de pele: suaviza a pele do rosto mantendo textura e reduz a vermelhidão.
Lê quadros RGB 1080x1920 da entrada padrão e escreve na saída padrão (usado por montar.py)."""
import sys, os, numpy as np, cv2
sys.path.insert(0, os.path.dirname(__file__))
from comum import DIR
import mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision
W, H = int(sys.argv[1]), int(sys.argv[2]); FORCA = float(sys.argv[3]) if len(sys.argv) > 3 else 0.55; VERM = float(sys.argv[4]) if len(sys.argv) > 4 else 0.35
det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
    base_options=mpt.BaseOptions(model_asset_path=os.path.join(DIR,'assets/models/face_landmarker.task')), num_faces=1))
OVAL = [10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109]
OLHOS_BOCA = [[33,7,163,144,145,153,154,155,133,173,157,158,159,160,161,246],[362,382,381,380,374,373,390,249,263,466,388,387,386,385,384,398],
              [61,146,91,181,84,17,314,405,321,375,291,409,270,269,267,0,37,39,40,185],[70,63,105,66,107,55,65,52,53,46],[300,293,334,296,336,285,295,282,283,276]]
ultima = None; n = 0
while True:
    buf = sys.stdin.buffer.read(W*H*3)
    if len(buf) < W*H*3: break
    img = np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy()
    if n % 2 == 0:  # pontos do rosto a cada 2 quadros (suave e rápido)
        peq = cv2.resize(img, (W//3, H//3))
        r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(peq)))
        ultima = r.face_landmarks[0] if r.face_landmarks else None
    n += 1
    if ultima is not None:
        pts = lambda ids: np.array([[ultima[i].x*W, ultima[i].y*H] for i in ids], np.int32)
        oval = pts(OVAL); x, y, w, h = cv2.boundingRect(oval)
        esc = max(w, h)
        mask = np.zeros((H, W), np.uint8); cv2.fillPoly(mask, [oval], 255)
        mask = cv2.erode(mask, np.ones((3, 3), np.uint8), iterations=max(1, esc//60))
        for g in OLHOS_BOCA: cv2.fillPoly(mask, [cv2.convexHull(pts(g))], 0)
        mask = cv2.GaussianBlur(mask, (0, 0), max(6, esc/22)).astype(np.float32)/255
        x, y = max(0, x-30), max(0, y-30); w, h = min(W-x, w+60), min(H-y, h+60)
        roi = img[y:y+h, x:x+w]
        d = max(5, int(esc/45)) | 1
        lisa = cv2.bilateralFilter(roi, d, 24, d*2)
        # devolve um pouco da textura fina para não "plastificar"
        detalhe = roi.astype(np.float32) - cv2.GaussianBlur(roi, (0, 0), 1.2).astype(np.float32)
        lisa = np.clip(lisa.astype(np.float32) + detalhe*0.35, 0, 255)
        # vermelhidão: reduz só o excesso de vermelho em relação à mediana da pele, de forma contínua
        lab = cv2.cvtColor(lisa.astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
        mm = mask[y:y+h, x:x+w] > 0.6
        if mm.any():
            med = float(np.median(lab[..., 1][mm]))
            excesso = np.clip(lab[..., 1]-med, 0, None)
            lab[..., 1] -= VERM*excesso
        lisa = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float32)
        m = mask[y:y+h, x:x+w, None]*FORCA
        img[y:y+h, x:x+w] = np.clip(roi*(1-m) + lisa*m, 0, 255).astype(np.uint8)
    sys.stdout.buffer.write(img.tobytes())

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
        mask = np.zeros((H, W), np.uint8); cv2.fillPoly(mask, [pts(OVAL)], 255)
        for g in OLHOS_BOCA: cv2.fillPoly(mask, [cv2.convexHull(pts(g))], 0)
        ycc = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)
        pele = cv2.inRange(ycc, (40, 133, 77), (255, 180, 135))
        mask = cv2.bitwise_and(mask, pele)
        mask = cv2.GaussianBlur(mask, (0, 0), 9).astype(np.float32)/255
        x, y, w, h = cv2.boundingRect(pts(OVAL)); x, y = max(0, x-20), max(0, y-20); w, h = min(W-x, w+40), min(H-y, h+40)
        roi = img[y:y+h, x:x+w]
        lisa = cv2.bilateralFilter(roi, 0, 28, 7)
        # vermelhidão: puxa o canal a* (vermelho) da pele em direção ao neutro
        lab = cv2.cvtColor(lisa, cv2.COLOR_RGB2LAB).astype(np.float32)
        mm = mask[y:y+h, x:x+w] > 0.5
        if mm.any():
            med = float(np.median(lab[..., 1][mm]))
            lab[..., 1] = lab[..., 1] - VERM*np.maximum(0, lab[..., 1]-med) - VERM*0.25*np.maximum(0, med-140)
        lisa = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
        m = mask[y:y+h, x:x+w, None]*FORCA
        img[y:y+h, x:x+w] = (roi*(1-m) + lisa*m).astype(np.uint8)
    sys.stdout.buffer.write(img.tobytes())

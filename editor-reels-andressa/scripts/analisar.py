#!/usr/bin/env python3
"""ETAPA 1 — Analisa o vídeo bruto: fala palavra por palavra, volume da voz e rosto (olhar, cabeça, piscadas).
Uso: python3 analisar.py bruto.mp4 pasta_trabalho/
Gera: analise.json (palavras, energia, rosto a cada 1/6 s) e folha_contato.jpg."""
import sys, os, math, subprocess, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from comum import *

def transcrever(path):
    from faster_whisper import WhisperModel
    m = WhisperModel('medium', device='cpu', compute_type='int8')
    x = audio_mono(path)
    segs, _ = m.transcribe(x, language='pt', word_timestamps=True, vad_filter=False, condition_on_previous_text=False)
    palavras = []
    for s in segs:
        for w in s.words:
            palavras.append(dict(p=w.word.strip(), a=round(w.start,3), b=round(w.end,3), conf=round(w.probability,3)))
    return palavras, x

def rosto(path, fps_analise=6):
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision
    det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=mpt.BaseOptions(model_asset_path=os.path.join(DIR,'assets/models/face_landmarker.task')),
        output_face_blendshapes=True, output_facial_transformation_matrixes=True, num_faces=1))
    info = probe(path); W = 360; H = int(round(info['h']*W/info['w']/2)*2)
    p = subprocess.Popen(['ffmpeg','-v','error','-i',path,'-map','0:v:0','-vf',f'fps={fps_analise},scale={W}:{H}',
                          '-f','rawvideo','-pix_fmt','rgb24','-'], stdout=subprocess.PIPE)
    out = []; k = 0
    while True:
        buf = p.stdout.read(W*H*3)
        if len(buf) < W*H*3: break
        t = k/fps_analise; k += 1
        img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img)))
        if not r.face_landmarks:
            out.append(dict(t=round(t,3), face=False)); continue
        bs = {c.category_name: c.score for c in r.face_blendshapes[0]}
        m = np.array(r.facial_transformation_matrixes[0])
        pitch = math.degrees(math.asin(-m[1,2])); yaw = math.degrees(math.atan2(m[0,2], m[2,2]))
        lm = r.face_landmarks[0]; xs = [q.x for q in lm]; ys = [q.y for q in lm]
        olhar_baixo = (bs['eyeLookDownLeft']+bs['eyeLookDownRight'])/2
        out.append(dict(t=round(t,3), face=True, pitch=round(pitch,1), yaw=round(yaw,1),
            olhar_baixo=round(olhar_baixo,3), piscada=round(max(bs['eyeBlinkLeft'],bs['eyeBlinkRight']),3),
            sorriso=round((bs['mouthSmileLeft']+bs['mouthSmileRight'])/2,3), boca=round(bs['jawOpen'],3),
            x0=round(min(xs),3), x1=round(max(xs),3), y0=round(min(ys),3), y1=round(max(ys),3)))
    return out

def luz(path, dur):
    """Brilho e saturação médios de 8 quadros, para a correção de luz."""
    vals = []
    for i in range(8):
        t = dur*(i+0.5)/8
        raw = subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-map','0:v:0','-frames:v','1','-vf','scale=160:-2',
                              '-f','rawvideo','-pix_fmt','rgb24','-'], capture_output=True).stdout
        if not raw: continue
        a = np.frombuffer(raw, np.uint8).astype(np.float32)/255
        a = a.reshape(-1,3); y = (0.299*a[:,0]+0.587*a[:,1]+0.114*a[:,2])
        vals.append((float(y.mean()), float(np.percentile(y,2)), float(np.percentile(y,98)), float((a.max(1)-a.min(1)).mean())))
    v = np.array(vals); return dict(media=round(float(v[:,0].mean()),3), p2=round(float(v[:,1].mean()),3), p98=round(float(v[:,2].mean()),3), sat=round(float(v[:,3].mean()),3))

if __name__ == '__main__':
    src, pasta = sys.argv[1], sys.argv[2]; os.makedirs(pasta, exist_ok=True)
    info = probe(src); print('vídeo:', info, flush=True)
    palavras, x = transcrever(src); print(len(palavras), 'palavras transcritas', flush=True)
    en = energia_db(x)
    face = rosto(src); print(len(face), 'quadros de rosto analisados', flush=True)
    L = luz(src, info['dur'])
    salvar(os.path.join(pasta,'analise.json'), dict(fonte=os.path.abspath(src), info=info, palavras=palavras,
        energia_db=[round(float(v),1) for v in en], energia_passo=0.02, rosto=face, luz=L))
    n = min(40, max(8, int(info['dur']/2)))
    run(['ffmpeg','-v','error','-i',src,'-map','0:v:0','-vf',f"fps={n}/{info['dur']:.3f},scale=120:-2,drawtext=text='%{{pts\\:hms}}':x=2:y=2:fontsize=11:fontcolor=white:box=1:boxcolor=black,tile=10x{math.ceil(n/10)}",
         '-frames:v','1','-y',os.path.join(pasta,'folha_contato.jpg')])
    print('ok ->', pasta)

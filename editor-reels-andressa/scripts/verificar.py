#!/usr/bin/env python3
"""ETAPA 4 — Confere o Reel pronto ANTES de entregar. Se algo reprovar, corrija e rode de novo.
Uso: python3 verificar.py pasta_trabalho/ roteiro.txt
Gera: verificacao.md (aprovado/reprovado item por item), emendas.jpg (quadros em volta de cada emenda) e folha_final.jpg."""
import sys, os, math, difflib, subprocess, re
sys.path.insert(0, os.path.dirname(__file__))
from comum import *
pasta, roteiro = sys.argv[1], sys.argv[2]
final = os.path.join(pasta, 'final.mp4'); M = carregar(os.path.join(pasta,'montagem.json'))
itens = []; ok = lambda nome, passou, det='': itens.append((nome, passou, det))

# 1) fala completa, na ordem, sem repetição e sem palavra cortada
from faster_whisper import WhisperModel
mdl = WhisperModel('medium', device='cpu', compute_type='int8')
x = audio_mono(final)
segs, _ = mdl.transcribe(x, language='pt', word_timestamps=True, vad_filter=False)
ouvido = []; ws = []
for s in segs:
    for w in s.words: ws.append(w); ouvido += normalizar(w.word)
esperado = []
for l in open(roteiro, encoding='utf-8'):
    if l.strip(): esperado += normalizar(l.replace('*',''))
sm = difflib.SequenceMatcher(None, esperado, ouvido)
faltam = [' '.join(esperado[i1:i2]) for op,i1,i2,j1,j2 in sm.get_opcodes() if op in ('delete','replace')]
sobram = [' '.join(ouvido[j1:j2]) for op,i1,i2,j1,j2 in sm.get_opcodes() if op in ('insert','replace')]
ok('Fala igual ao roteiro', sm.ratio() >= 0.9, f'semelhança {sm.ratio():.0%}' + (f' · faltando: {faltam}' if faltam else '') + (f' · a mais: {sobram}' if sobram else ''))
reps = [ouvido[i] for i in range(1, len(ouvido)) if ouvido[i] == ouvido[i-1] and len(ouvido[i]) > 2]
ok('Sem palavra repetida (gagueira)', not reps, ', '.join(reps))
E = energia_db(x); piso = float(np.percentile(E, 10)); cortadas = []
for tr in M['trechos'][:-1]:
    fim = tr['ini'] + tr['d'] - (0 if tr is M['trechos'][-1] else 0)
    k = int(fim/0.02)
    if k-3 >= 0 and k < len(E) and (E[k-3:k] > piso+18).all(): cortadas.append(f"{fim:.2f}s")
ok('Nenhuma palavra cortada nas emendas', not cortadas, ' '.join(cortadas))

# 2) voz e vídeo no mesmo tempo
info = subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_type,duration','-of','csv=p=0',final],capture_output=True,text=True).stdout.split()
dur = {l.split(',')[0]: float(l.split(',')[1]) for l in info if ',' in l}
dif = abs(dur.get('video',0)-dur.get('audio',0))
ok('Voz e vídeo sincronizados', dif < 0.05, f'diferença de {dif*1000:.0f} ms entre áudio e vídeo')
# sincronia labial: a boca deve se mexer quando há voz
import mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision
det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=os.path.join(DIR,'assets/models/face_landmarker.task')),
      output_face_blendshapes=True, output_facial_transformation_matrixes=True, num_faces=1))
Wd, Hd, F = 360, 640, 10
p = subprocess.Popen(['ffmpeg','-v','error','-i',final,'-vf',f'fps={F},scale={Wd}:{Hd}','-f','rawvideo','-pix_fmt','rgb24','-'], stdout=subprocess.PIPE)
boca = []; baixo = []; sem_rosto = 0; tq = 0
while True:
    buf = p.stdout.read(Wd*Hd*3)
    if len(buf) < Wd*Hd*3: break
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.frombuffer(buf,np.uint8).reshape(Hd,Wd,3).copy()))
    t = tq/F; tq += 1
    if not r.face_landmarks: sem_rosto += 1; boca.append(0); continue
    bs = {c.category_name: c.score for c in r.face_blendshapes[0]}; m = np.array(r.facial_transformation_matrixes[0])
    pitch = math.degrees(math.asin(-m[1,2])); boca.append(bs['jawOpen'])
    baixo.append((t, pitch, (bs['eyeLookDownLeft']+bs['eyeLookDownRight'])/2))
pm = float(np.median([b[1] for b in baixo])) if baixo else 0
baixo = [(t, pt) for t, pt, ol in baixo if pt < pm-9 or ol > 0.5]
voz = np.array([E[int(i/F/0.02):int((i+1)/F/0.02)].mean() if int((i+1)/F/0.02) <= len(E) else piso for i in range(len(boca))])
bo = np.array(boca[:len(voz)])
melhor = max(range(-6, 7), key=lambda s: np.corrcoef(np.roll(bo, s), voz)[0,1] if bo.std() > 0 else 0)
ok('Sincronia da boca com a voz', abs(melhor) <= 1, f'deslocamento estimado {melhor*1000/F:.0f} ms')
# 3) enquadramento e olhar
ok('Rosto sempre no quadro', sem_rosto <= 2, f'{sem_rosto} quadros sem rosto (de {tq})')
emendas = [tr['ini'] for tr in M['trechos'][1:]]
perto = sorted({round(t,1) for t, _ in baixo if any(abs(t-e) < 0.6 for e in emendas)})
ok('Sem cabeça baixa/olhar para baixo nas emendas', not perto, ' '.join(f'{t}s' for t in perto))
avisos = [f'{t:.1f}s' for t, _ in baixo if all(abs(t-e) >= 0.6 for e in emendas)]
if avisos: itens.append(('Olhares para baixo no meio das frases (aviso: confira se é natural ou se precisa de outra tentativa)', True, ' '.join(sorted(set(avisos)))))
# 4) volume
lg = subprocess.run(['ffmpeg','-i',final,'-af','ebur128','-f','null','-'],capture_output=True,text=True).stderr
lufs = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', lg)[-1])
ok('Volume no padrão do Instagram (−14 LUFS)', abs(lufs+14) <= 1.5, f'{lufs:.1f} LUFS')
# 5) imagens para olhar com os próprios olhos
tiles = []
for i, e in enumerate(emendas):
    run(['ffmpeg','-v','error','-ss',f'{max(0,e-0.5):.2f}','-t','1.2','-i',final,'-vf','fps=8,scale=135:-2,tile=10x1','-frames:v','1','-y',f'{pasta}/tmp/em{i}.png'])
    tiles.append(f'{pasta}/tmp/em{i}.png')
if tiles:
    run(['ffmpeg','-v','error',*sum([['-i',t] for t in tiles],[]),'-filter_complex',f'vstack={len(tiles)}' if len(tiles)>1 else 'null','-y',f'{pasta}/emendas.jpg'])
run(['ffmpeg','-v','error','-i',final,'-vf',f"fps=20/{M['total']:.2f},scale=135:-2,tile=10x2",'-frames:v','1','-y',f'{pasta}/folha_final.jpg'])
aprovado = all(p for _, p, _ in itens)
txt = ['# Verificação do Reel', f'**Resultado: {"✅ APROVADO" if aprovado else "❌ REPROVADO — corrigir antes de entregar"}**', '']
txt += [f"- {'✅' if p else '❌'} **{n}** — {d}" for n, p, d in itens]
txt += ['', 'Transcrição do vídeo pronto:', '> ' + ' '.join(w.word.strip() for w in ws),
        '', 'Olhe também emendas.jpg (cada linha = uma emenda) e folha_final.jpg antes de entregar.']
open(f'{pasta}/verificacao.md','w',encoding='utf-8').write('\n'.join(txt)); print('\n'.join(txt))
sys.exit(0 if aprovado else 1)

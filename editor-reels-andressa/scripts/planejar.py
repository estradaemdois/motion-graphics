#!/usr/bin/env python3
"""ETAPA 2 — Escolhe a melhor tentativa de cada frase do roteiro e calcula os cortes.
Uso: python3 planejar.py pasta_trabalho/ roteiro.txt
roteiro.txt: uma frase por linha. Marque a palavra de destaque com *asteriscos*.
Gera: plano.json e plano.md (explicação das escolhas, para conferir)."""
import sys, os, re, difflib, statistics
sys.path.insert(0, os.path.dirname(__file__))
from comum import *

MULETAS = {'e','eh','ah','ahn','han','hum','ne','tipo','entao','assim','hm','uhm'}
PRE, TAIL_MIN, TMAX = 0.22, 0.06, 0.35

def frases_roteiro(path):
    out = []
    for l in open(path, encoding='utf-8'):
        l = l.strip()
        if l: out.append(l)
    return out

def candidatos(W, alvo):
    toks = [normalizar(w['p']) for w in W]
    flat = [t[0] if t else '' for t in toks]
    m = len(alvo); res = []
    for i in range(len(W)):
        if not flat[i]: continue
        for L in range(max(1, m-2), m+5):
            j = i+L
            if j > len(W): break
            janela = [x for x in flat[i:j] if x]
            r = difflib.SequenceMatcher(None, janela, alvo).ratio()
            # o começo e o fim precisam bater com o roteiro
            parecido = lambda a, b: a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.75
            if r >= 0.72 and parecido(janela[0], alvo[0]) and parecido(janela[-1], alvo[-1]):
                res.append((r, i, j))
    res.sort(key=lambda x: (-x[0], x[1]))
    escolhidos = []
    for r, i, j in res:
        if all(j <= a or i >= b for _, a, b in escolhidos): escolhidos.append((r, i, j))
    return sorted(escolhidos, key=lambda x: x[1])

def gagueira(W, i, j, alvo):
    janela = [normalizar(w['p']) for w in W[i:j]]; janela = [t[0] for t in janela if t]
    reps = sum(1 for a, b in zip(janela, janela[1:]) if a == b)
    extras = [t for t in janela if t not in alvo]
    muletas = sum(1 for t in extras if t in MULETAS)
    conf = statistics.mean([w['conf'] for w in W[i:j]]) if j > i else 0
    # pausas longas no meio da frase também contam (hesitação)
    pausas = sum(1 for a, b in zip(W[i:j], W[i+1:j]) if b['a']-a['b'] > 0.7) + len(silencios(_E, _P, W[i]['a'], W[j-1]['b']))
    # palavra curta que dura demais = hesitação ("é......") mesmo quando o ruído de fundo esconde o silêncio
    esticada = round(sum(max(0, (w['b']-w['a']) - (0.45 + 0.09*len(normalizar(w['p'])[0] if normalizar(w['p']) else ''))) for w in W[i:j]), 2)
    sil = silencios(_E, _P, W[i]['a'], W[j-1]['b'], minimo=0.35)
    pausa_seg = round(sum(b-a for a, b in sil), 2)
    return dict(repeticoes=reps, extras=len(extras), muletas=muletas, confianca=round(conf,2), pausas=pausas, pausa_seg=pausa_seg, esticada=esticada)

def rosto_em(R, a, b):
    return [r for r in R if a <= r['t'] <= b]

def olhando_baixo(r, ref_pitch):
    if not r['face']: return True
    return (r['pitch'] < ref_pitch-9) or r['olhar_baixo'] > 0.5 or r['piscada'] > 0.75

def fim_real(E, passo, b, limite):
    """Primeiro ponto após b com 0,16 s de silêncio de verdade (volume perto do ruído de fundo)."""
    piso = float(np.percentile(E, 10)); lim = piso + 9
    k0 = int(b/passo); k1 = min(len(E), int(limite/passo))
    for k in range(max(0, k0-5), k1):
        if (E[k:k+8] < lim).all(): return k*passo
    return b + 0.1

def inicio_real(E, passo, a, limite_ant):
    piso = float(np.percentile(E, 10)); lim = piso + 12
    k = int(a/passo)
    while k > 0 and k*passo > limite_ant and E[k-1] > lim: k -= 1
    return k*passo

_det = None
def rosto_fino(src, a, b, ref_pitch, ultimo=False):
    """Analisa o rosto quadro a quadro entre a e b e devolve o primeiro instante em que o olhar/cabeça começa a descer."""
    global _det
    import math, subprocess
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision
    if _det is None:
        _det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=mpt.BaseOptions(model_asset_path=os.path.join(DIR,'assets/models/face_landmarker.task')),
            output_face_blendshapes=True, output_facial_transformation_matrixes=True, num_faces=1))
    Wd, Hd, F = 360, 640, 30
    p = subprocess.Popen(['ffmpeg','-v','error','-ss',f'{a:.3f}','-t',f'{b-a:.3f}','-i',src,'-map','0:v:0','-vf',f'fps={F},scale={Wd}:{Hd}','-f','rawvideo','-pix_fmt','rgb24','-'], stdout=subprocess.PIPE)
    k = 0; base_olhar = None; ruim = None
    while True:
        buf = p.stdout.read(Wd*Hd*3)
        if len(buf) < Wd*Hd*3: break
        t = a + k/F; k += 1
        r = _det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.frombuffer(buf,np.uint8).reshape(Hd,Wd,3).copy()))
        if not r.face_landmarks:
            if ultimo: ruim = t; continue
            p.kill(); return t
        bs = {c.category_name: c.score for c in r.face_blendshapes[0]}; m = np.array(r.facial_transformation_matrixes[0])
        pitch = math.degrees(math.asin(-m[1,2])); olhar = (bs['eyeLookDownLeft']+bs['eyeLookDownRight'])/2
        if base_olhar is None: base_olhar = olhar
        if pitch < ref_pitch-6 or olhar > (0.35 if ultimo else max(0.35, base_olhar+0.18)) or min(bs['eyeBlinkLeft'], bs['eyeBlinkRight']) > 0.55:
            if ultimo: ruim = t; continue
            p.kill(); return t
    return ruim

_modelo = None
def transcrever_trecho(src, a, b, pista=None):
    global _modelo
    if _modelo is None:
        from faster_whisper import WhisperModel
        _modelo = WhisperModel('medium', device='cpu', compute_type='int8')
    x = audio_mono(src, a, b-a)
    segs, _ = _modelo.transcribe(x, language='pt', word_timestamps=True, vad_filter=False, initial_prompt=pista)
    return [dict(p=w.word.strip(), a=round(a+w.start,3), b=round(a+w.end,3), conf=round(w.probability,3)) for s_ in segs for w in s_.words]

def silencios(E, passo, a, b, minimo=0.5):
    piso = float(np.percentile(E, 10)); lim = piso + 9; out = []; k0 = int(a/passo); k = k0; ini = None
    while k < min(len(E), int(b/passo)):
        if E[k] < lim:
            ini = k if ini is None else ini
        else:
            if ini is not None and (k-ini)*passo >= minimo: out.append((ini*passo, k*passo))
            ini = None
        k += 1
    return out

if __name__ == '__main__':
    pasta, roteiro = sys.argv[1], sys.argv[2]
    A = carregar(os.path.join(pasta, 'analise.json'))
    W, R, E, passo = A['palavras'], A['rosto'], np.array(A['energia_db']), A['energia_passo']
    _E, _P = E, passo
    W0 = list(W)  # palavras originais, em ordem de tempo (para achar vizinhas)
    ant_fim = lambda a: max([w['b'] for w in W0 if w['b'] <= a-0.02] or [0])
    prox_ini = lambda b: min([w['a'] for w in W0 if w['a'] >= b+0.02] or [b+5])
    pitch_ref = statistics.median([r['pitch'] for r in R if r['face']]) if any(r['face'] for r in R) else 0
    frases = frases_roteiro(roteiro); plano = []; relatorio = ['# Plano de cortes\n']
    for n, f in enumerate(frases):
        alvo = normalizar(f.replace('*',''))
        cands = candidatos(W, alvo); avals = []
        if not cands:
            # não achou: transcreve de novo com o roteiro como pista (ex.: "Pendulei" ouvido como "Tendo em lei")
            sub = transcrever_trecho(A['fonte'], 0, A['info']['dur'], pista=f.replace('*',''))
            base = len(W); W.extend(sub)
            cands = [(r, i+base, j+base) for r, i, j in candidatos(sub, alvo)]
        # tentativa com pausa longa no meio pode ser duas tentativas emendadas pela transcrição: testa o que vem depois da pausa
        extra = []
        for r, i, j in cands:
            for s0, s1 in silencios(E, passo, W[i]['a'], W[j-1]['b']):
                sub = transcrever_trecho(A['fonte'], s1-0.15, W[j-1]['b']+0.6)
                st = [t for w in sub for t in normalizar(w['p'])]
                rr = difflib.SequenceMatcher(None, st, alvo).ratio()
                if sub and rr >= 0.8 and st and st[0] == alvo[0]:
                    W.extend(sub); extra.append((len(W)-len(sub), len(W)))
        if extra:
            for i0, j0 in extra: cands.append((difflib.SequenceMatcher(None, [t for w in W[i0:j0] for t in normalizar(w['p'])], alvo).ratio(), i0, j0))
        for ordem, (r, i, j) in enumerate(cands):
            a, b = W[i]['a'], W[j-1]['b']
            g = gagueira(W, i, j, alvo)
            rs = rosto_em(R, a, b); baixo = sum(olhando_baixo(x, pitch_ref) for x in rs)/max(1, len(rs))
            nota = r*100 - g['pausa_seg']*10 - g['esticada']*15 - g['repeticoes']*12 - g['muletas']*8 - g['extras']*3 - g['pausas']*6 - baixo*40 + g['confianca']*5 + ordem*0.5
            avals.append(dict(nota=round(nota,1), semelhanca=round(r,2), i=i, j=j, a=a, b=b, texto=' '.join(w['p'] for w in W[i:j]), olhando_baixo=round(baixo,2), **g))
        if not avals:
            relatorio.append(f'## ⚠️ Frase {n+1} NÃO encontrada: "{f}"\n'); plano.append(dict(frase=f, erro='nao_encontrada')); continue
        melhor = max(avals, key=lambda x: x['nota'])
        relatorio.append(f'## Frase {n+1}: "{f}"\n' + '\n'.join(
            f"- {'✅' if c is melhor else '  '} {c['a']:.2f}–{c['b']:.2f}s nota {c['nota']} · \"{c['texto']}\" · repetições {c['repeticoes']}, muletas {c['muletas']}, pausas {c['pausas']} ({c['pausa_seg']}s), hesitação {c['esticada']}s, olhando p/ baixo {int(c['olhando_baixo']*100)}%" for c in avals) + '\n')
        plano.append(dict(frase=f, take=melhor))
    # cortes: início/fim pela voz, congelamento antes de abaixar a cabeça
    usados = [p for p in plano if 'take' in p]
    for k, p in enumerate(usados):
        t = p['take']; ultimo = W[t['j']-1]
        fim_voz = fim_real(E, passo, t['b'], t['b']+0.9)
        ini_voz = inicio_real(E, passo, t['a'], max(t['a']-0.35, ant_fim(t['a'])))
        fala_ini = min(t['a'], ini_voz)
        inicio = max(fala_ini - PRE, ant_fim(t['a'])+0.05)
        # não começar com a cabeça baixa: confere quadro a quadro e começa depois do último quadro ruim
        ruim = rosto_fino(A['fonte'], inicio, fala_ini+0.25, pitch_ref, ultimo=True)
        if ruim is not None: inicio = min(ruim+0.05, fala_ini-0.02)
        fim = fim_voz + TAIL_MIN
        prox = prox_ini(t['b'])
        fim = min(fim, prox - 0.05)
        final = k == len(usados)-1
        if final: fim = min(fim + 1.2, prox - 0.05)
        primeiro = rosto_fino(A['fonte'], ultimo['a'], fim, pitch_ref)
        congela = max(ultimo['a']+0.08, primeiro-0.07) if primeiro is not None else None
        if final and congela: fim = max(fim_voz + TAIL_MIN, min(fim, congela + 0.15))
        p['corte'] = dict(inicio=round(inicio,3), fala_ini=round(fala_ini,3), fim_voz=round(fim_voz,3), fim=round(fim,3), congela=round(congela,3) if congela else None)
    for k in range(1, len(usados)):
        a, b = usados[k-1]['corte'], usados[k]['corte']
        sobra = (a['fim']-a['fim_voz']) + (b['fala_ini']-b['inicio'])
        usados[k]['corte']['transicao'] = round(max(0.12, min(TMAX, sobra)), 3)
    if usados: usados[0]['corte']['transicao'] = 0
    # posição das frases na tela: em cima, a não ser que o rosto chegue perto do topo
    nos_trechos = [r['y0'] for p in usados for r in rosto_em(R, p['corte']['inicio'], p['corte']['fim']) if r['face']]
    topo = float(np.percentile(nos_trechos, 10)) if nos_trechos else 1
    pos = 'topo' if topo > 0.24 else 'baixo'
    salvar(os.path.join(pasta, 'plano.json'), dict(frases=plano, posicao_texto=pos, pitch_ref=pitch_ref))
    relatorio.append(f'\nPosição das frases na tela: **{pos}** (topo do rosto em {topo:.2f} da altura).\n')
    open(os.path.join(pasta, 'plano.md'), 'w', encoding='utf-8').write('\n'.join(relatorio))
    print('\n'.join(relatorio))

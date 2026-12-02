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
            if r >= 0.72 and janela[0] == alvo[0] and janela[-1] == alvo[-1]:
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
    pausas = sum(1 for a, b in zip(W[i:j], W[i+1:j]) if b['a']-a['b'] > 0.7)
    return dict(repeticoes=reps, extras=len(extras), muletas=muletas, confianca=round(conf,2), pausas=pausas)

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

if __name__ == '__main__':
    pasta, roteiro = sys.argv[1], sys.argv[2]
    A = carregar(os.path.join(pasta, 'analise.json'))
    W, R, E, passo = A['palavras'], A['rosto'], np.array(A['energia_db']), A['energia_passo']
    pitch_ref = statistics.median([r['pitch'] for r in R if r['face']]) if any(r['face'] for r in R) else 0
    frases = frases_roteiro(roteiro); plano = []; relatorio = ['# Plano de cortes\n']
    for n, f in enumerate(frases):
        alvo = normalizar(f.replace('*',''))
        cands = candidatos(W, alvo); avals = []
        for ordem, (r, i, j) in enumerate(cands):
            a, b = W[i]['a'], W[j-1]['b']
            g = gagueira(W, i, j, alvo)
            rs = rosto_em(R, a, b); baixo = sum(olhando_baixo(x, pitch_ref) for x in rs)/max(1, len(rs))
            nota = r*100 - g['repeticoes']*12 - g['muletas']*8 - g['extras']*3 - g['pausas']*6 - baixo*40 + g['confianca']*5 + ordem*0.5
            avals.append(dict(nota=round(nota,1), semelhanca=round(r,2), i=i, j=j, a=a, b=b, texto=' '.join(w['p'] for w in W[i:j]), olhando_baixo=round(baixo,2), **g))
        if not avals:
            relatorio.append(f'## ⚠️ Frase {n+1} NÃO encontrada: "{f}"\n'); plano.append(dict(frase=f, erro='nao_encontrada')); continue
        melhor = max(avals, key=lambda x: x['nota'])
        relatorio.append(f'## Frase {n+1}: "{f}"\n' + '\n'.join(
            f"- {'✅' if c is melhor else '  '} {c['a']:.2f}–{c['b']:.2f}s nota {c['nota']} · \"{c['texto']}\" · repetições {c['repeticoes']}, muletas {c['muletas']}, pausas {c['pausas']}, olhando p/ baixo {int(c['olhando_baixo']*100)}%" for c in avals) + '\n')
        plano.append(dict(frase=f, take=melhor))
    # cortes: início/fim pela voz, congelamento antes de abaixar a cabeça
    usados = [p for p in plano if 'take' in p]
    for k, p in enumerate(usados):
        t = p['take']; ultimo = W[t['j']-1]
        fim_voz = fim_real(E, passo, t['b'], t['b']+0.9)
        ini_voz = inicio_real(E, passo, t['a'], t['a']-0.35)
        fala_ini = min(t['a'], ini_voz)
        inicio = max(fala_ini - PRE, (W[t['i']-1]['b']+0.05) if t['i'] > 0 else 0)
        # não começar com a cabeça baixa: avança o início até ela estar olhando
        for r in rosto_em(R, inicio, fala_ini):
            if olhando_baixo(r, pitch_ref): inicio = max(inicio, min(r['t']+0.12, fala_ini-0.04))
        fim = fim_voz + TAIL_MIN
        prox = W[t['j']]['a'] if t['j'] < len(W) else fim+5
        fim = min(fim, prox - 0.05)
        final = k == len(usados)-1
        if final: fim = min(fim + 1.2, prox - 0.05)
        congela = None
        for r in rosto_em(R, ultimo['a'], fim):
            if olhando_baixo(r, pitch_ref): congela = max(ultimo['a']+0.1, r['t']-0.1); break
        if final and congela: fim = max(fim_voz + TAIL_MIN, min(fim, congela + 0.15))
        p['corte'] = dict(inicio=round(inicio,3), fala_ini=round(fala_ini,3), fim_voz=round(fim_voz,3), fim=round(fim,3), congela=round(congela,3) if congela else None)
    for k in range(1, len(usados)):
        a, b = usados[k-1]['corte'], usados[k]['corte']
        sobra = (a['fim']-a['fim_voz']) + (b['fala_ini']-b['inicio'])
        usados[k]['corte']['transicao'] = round(max(0.12, min(TMAX, sobra)), 3)
    if usados: usados[0]['corte']['transicao'] = 0
    # posição das frases na tela: em cima, a não ser que o rosto chegue perto do topo
    topo = min([r['y0'] for r in R if r['face']] or [1])
    pos = 'topo' if topo > 0.24 else 'baixo'
    salvar(os.path.join(pasta, 'plano.json'), dict(frases=plano, posicao_texto=pos, pitch_ref=pitch_ref))
    relatorio.append(f'\nPosição das frases na tela: **{pos}** (topo do rosto em {topo:.2f} da altura).\n')
    open(os.path.join(pasta, 'plano.md'), 'w', encoding='utf-8').write('\n'.join(relatorio))
    print('\n'.join(relatorio))

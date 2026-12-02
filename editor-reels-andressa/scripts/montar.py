#!/usr/bin/env python3
"""ETAPA 3 — Monta o Reel a partir do plano.json.
Uso: python3 montar.py pasta_trabalho/ [--sem-pele] [--pele 0.55] [--vermelhidao 0.35]
Faz: cortes nos pontos do plano, congelamento antes de abaixar a cabeça, zoom lento contínuo, correção de luz,
pele (suavizar + tirar vermelhidão), redução de ruído, fusões suaves de vídeo e áudio, frases e assinatura.
Gera: final.mp4 (alta qualidade) e final_leve.mp4 (até ~3 MB, só para prévia no estúdio)."""
import sys, os, math, subprocess
sys.path.insert(0, os.path.dirname(__file__))
from comum import *
FPS, OW, OH, ZMAX = 30, 1080, 1920, 0.05
args = sys.argv[1:]; pasta = args[0]
PELE = None if '--sem-pele' in args else (float(args[args.index('--pele')+1]) if '--pele' in args else 0.55)
VERM = float(args[args.index('--vermelhidao')+1]) if '--vermelhidao' in args else 0.35
SEM_ASS = '--sem-assinatura' in args
A = carregar(os.path.join(pasta,'analise.json')); P = carregar(os.path.join(pasta,'plano.json'))
src = A['fonte']; info = A['info']; L = A['luz']
frases = [p for p in P['frases'] if 'corte' in p]
tmp = os.path.join(pasta,'tmp'); os.makedirs(tmp, exist_ok=True)

# ---------- luz: corrige exposição, contraste e saturação a partir das medidas ----------
# no eq do ffmpeg, gamma > 1 CLAREIA. Alvo: brilho médio perto de 0,45 (rosto bem iluminado)
gamma = min(1.35, max(0.85, math.log(max(0.05, L['media']))/math.log(0.45))) if L['media'] < 0.40 or L['media'] > 0.58 else 1.0
contraste = 1.0 if L['media'] < 0.40 else (1.04 if (L['p98']-L['p2']) < 0.8 else 1.0)
sat = 1.06 if L['sat'] < 0.22 else (0.96 if L['sat'] > 0.4 else 1.02)
LUZ = f"eq=gamma={gamma:.3f}:contrast={contraste}:saturation={sat}"

# ---------- tempos de cada trecho na saída ----------
trechos = []; t_out = 0.0
for k, p in enumerate(frases):
    c = p['corte']; n = round((c['fim']-c['inicio'])*FPS); d = n/FPS
    T = c.get('transicao', 0) if k else 0
    ini = t_out - T if k else 0.0
    trechos.append(dict(k=k, a=c['inicio'], n=n, d=d, T=T, ini=ini, congela=c['congela']))
    t_out = ini + d
TOTAL = t_out

# ---------- cada trecho: vídeo (zoom + luz + pele) e áudio com o mesmo número exato de amostras ----------
cw = info['w']; ch = info['h']
alvo_h = round(cw*OH/OW)
for tr in trechos:
    a, n, d = tr['a'], tr['n'], tr['d']
    za = 1 + ZMAX*tr['ini']/TOTAL; zb = 1 + ZMAX*(tr['ini']+d)/TOTAL
    vf = (f"scale=w='2*trunc({cw}*({za:.5f}+({zb-za:.5f})*t/{d:.3f})/2)':h=-2:eval=frame:flags=bicubic,"
          f"crop={cw}:{alvo_h}:(iw-{cw})/2:(ih-{alvo_h})*0.35,scale={OW}:{OH}:flags=lanczos,fps={FPS},{LUZ},trim=start_frame=1,setpts=PTS-STARTPTS")
    if tr['congela']:
        fz = max(1, round((tr['congela']-a)*FPS))
        vf += f",trim=end_frame={fz},tpad=stop_mode=clone:stop={n}"
    vf += f",trim=end_frame={n},format=rgb24"
    dec = subprocess.Popen(['ffmpeg','-v','error','-ss',f'{a-1/FPS:.3f}','-t',f'{d+1/FPS+0.2:.3f}','-i',src,'-map','0:v:0','-vf',vf,'-f','rawvideo','-pix_fmt','rgb24','-'], stdout=subprocess.PIPE)
    enc_in = dec.stdout; filtro = None
    if PELE:
        filtro = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(__file__),'pele.py'), str(OW), str(OH), str(PELE), str(VERM)], stdin=dec.stdout, stdout=subprocess.PIPE)
        enc_in = filtro.stdout
    run(['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{OW}x{OH}','-r',str(FPS),'-i','-','-frames:v',str(n),
         '-c:v','libx264','-preset','fast','-crf','12','-pix_fmt','yuv420p','-y',f'{tmp}/v{tr["k"]}.mp4'], stdin=enc_in)
    dec.wait(); filtro and filtro.wait()
    run(['ffmpeg','-v','error','-ss',f'{a:.3f}','-t',f'{d:.4f}','-i',src,'-map','0:a:0',
         '-af',f'aresample=48000,aformat=channel_layouts=stereo,apad,atrim=end_sample={round(d*48000)},afade=t=in:d=0.03,afade=t=out:st={d-0.03:.4f}:d=0.03',
         '-c:a','pcm_s16le','-y',f'{tmp}/a{tr["k"]}.wav'])
    print(f'trecho {tr["k"]+1}/{len(trechos)} pronto', flush=True)

# ---------- frases na tela + assinatura ----------
cfg = dict(posicao=P['posicao_texto'], frases=[p['frase'] if '*' in p['frase'] else re.sub(r'(\S+)([.!?…]*)$', r'*\1*\2', p['frase']) for p in frases])
salvar(f'{tmp}/cartelas.json', cfg)
run(['node', os.path.join(DIR,'templates/cartelas.js'), f'{tmp}/cartelas.json', tmp])

# ---------- junta tudo: fusões suaves (vídeo e áudio com a mesma duração) ----------
ins = []; fc = []
for tr in trechos: ins += ['-i', f'{tmp}/v{tr["k"]}.mp4']
for tr in trechos: ins += ['-i', f'{tmp}/a{tr["k"]}.wav']
N = len(trechos); lv, la = '0:v', f'{N}:a'
for k in range(1, N):
    tr = trechos[k]
    fc.append(f"[{lv}][{k}:v]xfade=transition=fade:duration={tr['T']}:offset={tr['ini']:.4f}[v{k}]")
    fc.append(f"[{la}][{N+k}:a]acrossfade=d={tr['T']}:c1=nofade:c2=nofade[a{k}]")
    lv, la = f'v{k}', f'a{k}'
base = 2*N
for k, tr in enumerate(trechos):
    ins += ['-loop','1','-t',f'{TOTAL:.3f}','-i',f'{tmp}/cartela_{k}.png']
    ent = tr['ini'] + (0.15 if k == 0 else tr['T']*0.6); sai = tr['ini'] + tr['d'] - (trechos[k+1]['T'] if k+1 < N else 0) - 0.05
    f = f"[{base+k}]format=rgba,fade=t=in:st={ent:.3f}:d=0.3:alpha=1"
    if k < N-1: f += f",fade=t=out:st={sai-0.25:.3f}:d=0.25:alpha=1"
    fc.append(f + f"[c{k}]"); fc.append(f"[{lv}][c{k}]overlay[o{k}]"); lv = f'o{k}'
if SEM_ASS:
    fc.append(f"[{lv}]fade=t=in:st=0:d=0.25,fade=t=out:st={TOTAL-0.4:.3f}:d=0.4,format=yuv420p[vo]")
else:
    ins += ['-loop','1','-t',f'{TOTAL:.3f}','-i',f'{tmp}/assinatura.png']
    fc.append(f"[{base+N}]format=rgba,fade=t=in:st={TOTAL-2.6:.3f}:d=0.6:alpha=1[sg]")
    fc.append(f"[{lv}][sg]overlay,fade=t=in:st=0:d=0.25,fade=t=out:st={TOTAL-0.4:.3f}:d=0.4,format=yuv420p[vo]")
# áudio: corta graves de vento/trânsito, reduz ruído de fundo, padroniza volume (−14 LUFS)
limpa = f"highpass=f=80,afftdn=nf=-28:nr=10,afade=t=out:st={TOTAL-0.5:.3f}:d=0.5"
fc.append(f"[{la}]{limpa},loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[ao]")
run(['ffmpeg','-v','error',*ins,'-filter_complex',';'.join(fc),'-map','[vo]','-map','[ao]','-t',f'{TOTAL:.3f}',
     '-c:v','libx264','-preset','slow','-crf','17','-maxrate','14M','-bufsize','20M','-profile:v','high',
     '-c:a','aac','-b:a','192k','-movflags','+faststart','-y',os.path.join(pasta,'final.mp4')])
# versão leve (até ~3 MB) só para a prévia no estúdio
kb = int((3.0*8*1024*1024/TOTAL - 64000)/1000)
run(['ffmpeg','-v','error','-i',os.path.join(pasta,'final.mp4'),'-vf','scale=720:1280','-c:v','libx264','-preset','slow','-b:v',f'{kb}k',
     '-maxrate',f'{int(kb*1.5)}k','-bufsize',f'{kb*2}k','-c:a','aac','-b:a','64k','-movflags','+faststart','-y',os.path.join(pasta,'final_leve.mp4')])
salvar(os.path.join(pasta,'montagem.json'), dict(trechos=trechos, total=TOTAL, luz=LUZ, pele=PELE, vermelhidao=VERM))
print(f'final.mp4 pronto ({TOTAL:.1f}s)')

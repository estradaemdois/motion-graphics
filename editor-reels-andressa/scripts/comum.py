"""Funções compartilhadas do editor de Reels."""
import json, subprocess, numpy as np, os, re, unicodedata
DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)

def probe(path):
    out = subprocess.run(['ffprobe','-v','error','-show_entries','format=duration:stream=index,codec_type,width,height,r_frame_rate',
                          '-of','json',path],capture_output=True,text=True,check=True).stdout
    j = json.loads(out); v = [s for s in j['streams'] if s['codec_type']=='video'][0]
    a = [s for s in j['streams'] if s['codec_type']=='audio']
    num, den = map(int, v['r_frame_rate'].split('/'))
    return dict(dur=float(j['format']['duration']), w=v['width'], h=v['height'], fps=num/den, has_audio=bool(a))

def audio_mono(path, a=None, d=None, sr=16000):
    cmd = ['ffmpeg','-v','error']
    if a is not None: cmd += ['-ss', f'{a:.3f}']
    if d is not None: cmd += ['-t', f'{d:.3f}']
    cmd += ['-i', path, '-map','0:a:0','-f','s16le','-ac','1','-ar',str(sr),'-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32)/32768

def energia_db(x, sr=16000, passo=0.02):
    w = int(sr*passo); n = len(x)//w
    if n == 0: return np.array([])
    x = x[:n*w].reshape(n, w)
    return 20*np.log10(np.sqrt((x**2).mean(1))+1e-9)

def normalizar(t):
    t = unicodedata.normalize('NFD', t.lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9 ]', ' ', t).split()
    return [NUM.get(x, x) for x in t]

NUM = {'1':'um','2':'dois','3':'tres','4':'quatro','5':'cinco','6':'seis','7':'sete','8':'oito','9':'nove','10':'dez','uma':'um'}

def carregar(p):
    with open(p, encoding='utf-8') as f: return json.load(f)

def salvar(p, obj):
    with open(p, 'w', encoding='utf-8') as f: json.dump(obj, f, ensure_ascii=False, indent=1)

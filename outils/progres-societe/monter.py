"""Monte un Short Progrès & Société (piste « le recadrage ») à partir d'un plan.json.
Usage : python3 monter.py plan.json   →   <sortie>.mp4 (pleine qualité) et <sortie>-yt.mp4 (moins de 20 Mo)
Voir exemple-vel-d-hiv.json pour le format du plan."""
import json, sys, os, unicodedata, difflib, subprocess, random, tempfile
from PIL import Image, ImageDraw, ImageFont
ICI = os.path.dirname(os.path.abspath(__file__)); POL = os.path.join(ICI, 'polices')
FK, FB = os.path.join(POL,'BigShoulders-Black.ttf'), os.path.join(POL,'BigShoulders-Bold.ttf')
P = json.load(open(sys.argv[1])); BASEDIR = os.path.dirname(os.path.abspath(sys.argv[1]))
pth = lambda p: p if os.path.isabs(p) else os.path.join(BASEDIR, p)
SRC, TR = pth(P['source']), pth(P['transcription'])
T0, T1 = float(P['debut']), float(P['fin']); D = T1 - T0
OUT = pth(P.get('sortie', 'reel'))
FPS = 25; NB = ' '; BRUN = '#4A2A1E'
TMP = tempfile.mkdtemp()
# ---------- géométrie de la vidéo (cadre 1080 x 720 à y = 452) ----------
w, h = map(int, subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','csv=p=0',SRC],capture_output=True,text=True).stdout.strip().split(','))
sar = P.get('sar', 1.0); ar = w * sar / h
if ar < 1.5:   # 4:3 et plus étroit : on rogne en 3:2
    ch = int(round(w * sar / 1.5)) // 2 * 2; cy = (h - ch) // 2 + int(P.get('decalage_y', 0))
    VF = f"crop={w}:{ch}:0:{cy},scale=1080:720:flags=lanczos,setsar=1"; VY, VH = 452, 720
else:          # 16:9 : pleine largeur, centrée dans le cadre
    VH = int(round(1080 / ar)) // 2 * 2; VY = 452 + (720 - VH) // 2
    VF = f"scale=1080:{VH}:flags=lanczos,setsar=1"
# ---------- couches fixes (année, lieu, titre, source, logo) ----------
def esc(s): return s.replace('&','&amp;').replace('<','&lt;')
html = f'''<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:BS;src:url('file://{FK}');font-weight:900}}
@font-face{{font-family:BS;src:url('file://{FB}');font-weight:700}}
html,body{{margin:0;background:transparent}} p,h1{{margin:0;position:absolute;font-family:BS}}</style></head><body>
<div id="t" style="position:relative;width:1080px;height:1920px;overflow:hidden">
<p style="left:-20px;top:196px;font-weight:900;font-size:600px;line-height:.8;color:#5E3A2C;white-space:nowrap">{esc(P['annee'])}</p>
<p style="left:48px;top:300px;font-weight:900;font-size:34px;line-height:1;text-transform:uppercase;color:#E3D6CB">{esc(P['lieu_date'])}</p>
<p style="right:120px;top:304px;font-weight:700;font-size:28px;line-height:1;color:#E3D6CB">{esc(P.get('credit','Archives INA'))}</p>
<h1 style="left:48px;width:924px;top:344px;font-weight:900;font-size:{P.get('taille_titre',84)}px;line-height:.9;text-transform:uppercase;letter-spacing:.01em;color:#F5F1EC;white-space:nowrap">{esc(P['titre'])}</h1></div>
<div id="b" style="position:absolute;left:{P.get('logo_x',72)}px;top:{VY+24}px;width:80px;height:60px;box-sizing:border-box;border:5px solid #F5F1EC;border-radius:12px/14px;overflow:hidden;opacity:.85;font-family:BS;font-weight:900;color:#F5F1EC"><span style="position:absolute;left:0;right:0;top:-3px;text-align:center;font-size:73px;line-height:1">&amp;</span></div>
</body></html>'''
open(os.path.join(TMP,'c.html'),'w').write(html)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={'width':1080,'height':1920})
    pg.goto('file://'+os.path.join(TMP,'c.html')); pg.wait_for_timeout(400)
    tw = pg.evaluate("document.querySelector('h1').getBoundingClientRect().width")
    if tw > 924: print(f'ATTENTION : le titre déborde ({tw:.0f} px pour 924), baisser taille_titre')
    pg.evaluate("document.getElementById('b').style.visibility='hidden'"); pg.screenshot(path=os.path.join(TMP,'fond.png'), omit_background=True)
    pg.evaluate("document.getElementById('t').style.visibility='hidden';document.getElementById('b').style.visibility='visible'"); pg.screenshot(path=os.path.join(TMP,'logo.png'), omit_background=True)
    b.close()
# ---------- alignement des sous-titres sur la transcription ----------
ww = [tuple(x) for l in open(TR) for x in json.loads(l)['w']]
def norm(s):
    s = unicodedata.normalize('NFD', s.lower()); return ''.join(c for c in s if c.isalnum() and not unicodedata.combining(c))
wc, wmap = [], []
for i, (s, e, x) in enumerate(ww):
    n = norm(x); wc += list(n); wmap += [i]*len(n)
def tokens(txt):
    for a, b2 in [("'", '’'), ('« ', '«'+NB)]: txt = txt.replace(a, b2)
    import re
    txt = re.sub(r'(\d) (\d{3})', lambda m: m.group(1)+NB+m.group(2), txt)
    out = []
    for t in txt.split(' '):
        core = t.strip('*')
        if core in ('!','?',':',';','»') and out:
            prev = out[-1]; stars = len(prev) - len(prev.rstrip('*'))
            out[-1] = (prev[:-stars] if stars else prev) + NB + t
        else: out.append(t)
    return [(t.replace('*',''), 's' if t.startswith('**') else 'e' if t.startswith('*') else 'n') for t in out]
groups = [(g[0], tokens(g[1])) for g in P['groupes']]
mc, mmap = [], []
for gi, (sp, tk) in enumerate(groups):
    for ti, (x, st) in enumerate(tk):
        n = norm(x); mc += list(n); mmap += [(gi, ti)]*len(n)
first = {}
for a, b2, size in difflib.SequenceMatcher(None, mc, wc, autojunk=False).get_matching_blocks():
    for k in range(size): first.setdefault(mmap[a+k], wmap[b2+k])
keys = [(gi, ti) for gi, (sp, tk) in enumerate(groups) for ti in range(len(tk))]
times = {k: ww[first[k]][:2] for k in keys if k in first}
for i, k in enumerate(keys):
    if k not in times:
        p = next((times[keys[j]] for j in range(i-1, -1, -1) if keys[j] in times), (T0, T0))
        times[k] = (p[1]+0.02, p[1]+0.2)
miss = [groups[g][1][t][0] for g, t in keys if (g, t) not in first]
if miss: print('Mots non retrouvés dans la transcription (temps estimé) :', miss)
# ---------- styles ----------
VOIX = P['voix']   # {"bad": {"label": "Robert Badinter", "style": "fort"}, ...}
STY = {'recit': (54, (232,222,213)), 'temoin': (58, (245,241,236)), 'fort': (66, (245,241,236)), 'foule': (66, (245,241,236))}
WHITE = (245,241,236); _fc = {}
def font(wt, sz):
    k = (wt, int(sz))
    if k not in _fc: _fc[k] = ImageFont.truetype(FK if wt == 'K' else FB, int(sz))
    return _fc[k]
BW, BH, BY, TOP, AW = 1080, 254, 1186, 50, 924
def layout(sp, tk, scale):
    st0 = VOIX[sp]['style']; sz0, col = STY[st0]; items = []
    for x, st in tk:
        if st == 'e': it = dict(t=x.upper(), wt='K', sz=sz0*1.42, col=WHITE, shout=False)
        elif st == 's': it = dict(t=x.upper(), wt='K', sz=(170 if st0 == 'foule' else min(150, sz0*2.2)), col=WHITE, shout=True)
        else: it = dict(t=x, wt='B', sz=sz0, col=col, shout=False)
        it['sz'] *= scale; items.append(it)
    lines = [[]]; xx = 0; space = font('B', sz0*scale).getlength(' ')*0.9
    for i, it in enumerate(items):
        wl = font(it['wt'], it['sz']).getlength(it['t'])
        if lines[-1] and xx + wl > AW: lines.append([]); xx = 0
        it['x'], it['w'] = xx, wl; lines[-1].append(i); xx += wl + space
    y = TOP
    for ln in lines:
        mx = max(items[i]['sz'] for i in ln); base = y + 0.80*mx
        for i in ln: items[i]['b'] = base
        y = base + 0.22*mx + 4
    return items, y
win = []
for gi, (sp, tk) in enumerate(groups):
    if sp == 'SKIP': continue
    sc = 1.0
    while True:
        items, hh = layout(sp, tk, sc)
        if hh <= BH - 2: break
        sc *= 0.95
    for ti, it in enumerate(items): it['t0'] = times[(gi, ti)][0] + 0.04; it['t1'] = times[(gi, ti)][1]
    win.append([items[0]['t0'], items[-1]['t1'] + 0.9, sp, items])
for i in range(len(win)-1): win[i][1] = min(win[i][1], win[i+1][0])
# ---------- rendu ----------
def ease(u): return 1 - (1 - u)**3
random.seed(3); lab_f = font('K', 30)
fc = (f"color=c={BRUN.replace('#','0x')}:s=1080x1920:r={FPS}:d={D}[bg];[0:v]split=2[a][v];"
      "[a]scale=-2:480,crop=270:480,hue=s=0,boxblur=6:2,scale=1080:1920:flags=bicubic,format=rgba,"
      f"colorchannelmixer=aa={P.get('opacite_fond',0.2)}[bgv];[bg][bgv]overlay=0:0[l1];[l1][1:v]overlay=0:0[l2];"
      f"[v]{VF}[vid];[l2][vid]overlay=0:{VY}[l3];[l3][2:v]overlay=0:0[l4];[l4][3:v]overlay=0:{BY},format=yuv420p[out];"
      f"[0:a]loudnorm=I=-16:TP=-1.5,aresample=48000,afade=t=in:d=0.2,afade=t=out:st={D-0.5}:d=0.5[aout]")
proc = subprocess.Popen(['ffmpeg','-nostdin','-loglevel','error','-y','-ss',str(T0),'-t',str(D),'-i',SRC,
    '-i',os.path.join(TMP,'fond.png'),'-i',os.path.join(TMP,'logo.png'),
    '-f','rawvideo','-pix_fmt','rgba','-s',f'{BW}x{BH}','-r',str(FPS),'-i','pipe:0','-filter_complex',fc,
    '-map','[out]','-map','[aout]','-t',str(D),'-r',str(FPS),'-c:v','libx264','-preset','veryfast','-crf','19',
    '-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',OUT+'.mp4'], stdin=subprocess.PIPE)
blank = Image.new('RGBA', (BW, BH), (0,0,0,0)).tobytes()
for fi in range(int(D*FPS)):
    t = T0 + fi/FPS; act = [x for x in win if x[0] <= t < x[1]]
    if not act: proc.stdin.write(blank); continue
    a, e, sp, items = act[0]
    im = Image.new('RGBA', (BW, BH), (0,0,0,0)); d = ImageDraw.Draw(im)
    d.text((48, 8), VOIX[sp]['label'].upper(), font=lab_f, fill=(201,169,148,int(255*min(1,(t-a)/0.12))))
    for it in items:
        dt = t - it['t0']
        if dt < 0: continue
        if it['shout']:
            s = 1.6 - 0.6*ease(min(1, dt/0.2)); al = min(1, dt/0.06); amp = 6*max(0, 1-dt/0.45)
            ox, oy = random.uniform(-amp, amp), random.uniform(-amp, amp)
        else:
            s = 1.18 - 0.18*ease(min(1, dt/0.14)); al = min(1, dt/0.07); ox = oy = 0
        f = font(it['wt'], it['sz']*s); wl = f.getlength(it['t'])
        d.text((48 + it['x'] + (it['w']-wl)/2 + ox, it['b'] + oy), it['t'], font=f, fill=it['col'] + (int(255*al),), anchor='ls')
    proc.stdin.write(im.tobytes())
proc.stdin.close(); proc.wait()
# ---------- version de moins de 20 Mo pour Publer (jsDelivr) ----------
vb = min(4000, int((19.0*8*1024 / D) - 140))
for ps in (1, 2):
    cmd = ['ffmpeg','-nostdin','-loglevel','error','-y','-i',OUT+'.mp4','-c:v','libx264','-preset','veryfast','-b:v',f'{vb}k','-pass',str(ps),'-passlogfile',os.path.join(TMP,'p')]
    cmd += (['-an','-f','null','/dev/null'] if ps == 1 else ['-c:a','aac','-b:a','128k','-movflags','+faststart',OUT+'-yt.mp4'])
    subprocess.run(cmd, check=True)
print('Terminé :', OUT+'.mp4', f"{os.path.getsize(OUT+'-yt.mp4')/1e6:.1f} Mo pour Publer")

#!/usr/bin/env python3
"""Reel d'archive « grave » (compte Roussel, espace Publer C) : grandes figures, discours historiques.
Sobre : fond noir, image d'archive en 3:2 au centre, lent travelling avant, sous-titres blancs par phrase
(sans effet), mention de contexte et crédit discrets, fondu au noir. Variante de ../reels-roussel/monter.py
demandée par Tom le 3 décembre 2026 (Thorez, 12e congrès) : « sobre, pro, extrêmement grave ».

  python3 monter_grave.py plan.json

plan.json :
  source        vidéo (temps absolus dans ce fichier) ; largeur/hauteur lues automatiquement
  transcription jsonl de transcrire.py (temps absolus dans la source)
  morceaux      [[t0, t1, cx, cy, h, z0, z1], ...] boîte 3:2 (largeur = 1,5 h) centrée (cx, cy) dans la source,
                zoom de z0 à z1 au fil du morceau ; la boîte reste dans « zone » (pour exclure timecode, logo)
  zone          [x0, y0, x1, y1] partie utilisable de l'image source (défaut : toute l'image)
  contexte      petite ligne en capitales au-dessus du titre (« MAURICE THOREZ · 12E CONGRÈS DU PCF · 1950 »)
  accroche      ["LIGNE 1", "LIGNE 2"] titre blanc
  credit        ligne discrète sous les sous-titres (« Images : Ciné-Archives »)
  corrections   [[temps absolu, "mot transcrit", "mot juste"], ...]
  sortie        dossier
"""
import json, os, re, subprocess, sys
cfg = json.load(open(sys.argv[1]))
OUT = cfg['sortie']; os.makedirs(OUT, exist_ok=True)
W, H, FPS = 1080, 1920, 25
PW, PH, PY = 1080, 720, 600            # panneau image 3:2
ICI = os.path.dirname(os.path.abspath(__file__))
FONTDIR = os.path.join(ICI, 'polices')
src = cfg['source']
pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                'stream=width,height:format=duration', '-of', 'json', src],
                               capture_output=True, text=True).stdout)
SW, SH = pr['streams'][0]['width'], pr['streams'][0]['height']; DUR = float(pr['format']['duration'])
Z = cfg.get('zone', [0, 0, SW, SH])
morceaux = cfg['morceaux']

# ---------- mots ----------
mots = []
for l in open(cfg['transcription']):
    for w in json.loads(l)['w']:
        mots.append([w[0], w[1], w[2].strip()])
m2 = []
for a, b, w in mots:
    if m2 and w[:1] in "'-" and a - m2[-1][1] < 0.3:
        m2[-1][1] = b; m2[-1][2] += w
    else:
        m2.append([a, b, w])
mots = m2
for t, old, neu in cfg.get('corrections', []):
    c = [m for m in mots if m[2].lower().strip('.,;:!?') == old.lower().strip('.,;:!?') and abs(m[0] - t) < 0.8]
    if not c: print('correction introuvable', t, old)
    else: min(c, key=lambda m: abs(m[0] - t))[2] = neu

# coupes sûres : jamais au milieu d'un mot
for i, m in enumerate(morceaux):
    t0, t1 = m[0], m[1]
    saut_apres = i == len(morceaux) - 1 or morceaux[i + 1][0] > t1 + 0.05
    saut_avant = i == 0 or morceaux[i - 1][1] < t0 - 0.05
    if saut_apres:
        dedans = [w for w in mots if w[0] < t1 - 0.02 and w[1] > t0]
        apres = [w[0] for w in mots if w[0] >= t1 - 0.02]
        if dedans:
            fin = max(w[1] for w in dedans) + 0.35
            if apres: fin = min(fin, min(apres) - 0.04)
            m[1] = round(min(max(t1, fin), DUR - 0.05), 3)
    if saut_avant:
        premiers = [w for w in mots if w[0] >= t0 - 0.05 and w[0] < m[1]]
        avant = [w[1] for w in mots if w[1] <= t0 + 0.02 and w[0] < t0]
        if premiers:
            deb = min(w[0] for w in premiers) - 0.12
            if avant: deb = max(deb, max(avant) + 0.03)
            m[0] = round(max(0.0, min(t0, deb)), 3)
    if (m[0], m[1]) != (t0, t1): print(f'coupe ajustée : {t0:.2f}-{t1:.2f} -> {m[0]:.2f}-{m[1]:.2f}')

seg = []; tpos = 0.0
for (t0, t1, *_r) in morceaux:
    for a, b, w in mots:
        if t0 - 0.05 <= a < t1 - 0.05 and w:
            seg.append([a - t0 + tpos, min(b, t1) - t0 + tpos, w])
    tpos += t1 - t0
D = tpos

def fr(t):
    t = t.replace("'", "’")
    return re.sub(r'\s*([?!;:])', ' \\1', t)

# sous-titres par phrase : lignes de 30 signes au plus, deux lignes au plus par carton
MAXL = 30
cartons = []; cur = []
def longueur(ws): return sum(len(x[2]) + 1 for x in ws) - 1
for i, m in enumerate(seg):
    if cur and longueur(cur + [m]) > 2 * MAXL:
        cartons.append(cur); cur = []
    cur.append(m)
    pause = i + 1 < len(seg) and seg[i + 1][0] - m[1] > 0.6
    if m[2][-1:] in '.?!…' or pause or (m[2][-1:] in ',;:' and longueur(cur) > MAXL):
        cartons.append(cur); cur = []
if cur: cartons.append(cur)

def ts(t):
    t = max(t, 0); h = int(t // 3600); mm = int(t % 3600 // 60); s = t % 60
    return f'{h}:{mm:02d}:{s:05.2f}'

def coupe_lignes(ws):
    txt = [fr(x[2]) for x in ws]
    if longueur(ws) <= MAXL: return ' '.join(txt)
    best = None
    for k in range(1, len(txt)):
        a, b = ' '.join(txt[:k]), ' '.join(txt[k:])
        sc = max(len(a), len(b)) + (0 if txt[k - 1][-1:] in ',;:' else 4)
        if best is None or sc < best[0]: best = (sc, a, b)
    return best[1] + '\\N' + best[2]

ass = ['[Script Info]', 'ScriptType: v4.00+', f'PlayResX: {W}', f'PlayResY: {H}', 'WrapStyle: 2', '',
       '[V4+ Styles]',
       'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
       'Style: ST,Barlow Condensed SemiBold,66,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0.5,0,1,0,0,8,70,70,1356,1',
       'Style: CX,Barlow Condensed Medium,34,&H00A8A8A8,&H00A8A8A8,&H00000000,&H00000000,0,0,0,0,100,100,6,0,1,0,0,8,80,80,262,1',
       'Style: HK,Barlow Condensed,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,1,0,1,0,0,8,70,70,330,1',
       'Style: CR,Barlow Condensed Medium,28,&H00777777,&H00777777,&H00000000,&H00000000,0,0,0,0,100,100,3,0,1,0,0,8,80,80,1560,1',
       '', '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
for k, c in enumerate(cartons):
    a = c[0][0]; fin = c[-1][1] + 0.5
    if k + 1 < len(cartons): fin = min(fin, cartons[k + 1][0][0])
    fin = min(fin, D - 0.05)
    ass.append(f'Dialogue: 0,{ts(a)},{ts(fin)},ST,,0,0,0,,{{\\fad(80,80)}}' + coupe_lignes(c).upper())
if cfg.get('contexte'):
    ass.append(f'Dialogue: 1,{ts(0.15)},{ts(D)},CX,,0,0,0,,{{\\fad(400,0)}}' + fr(cfg['contexte']).upper())
if cfg.get('accroche'):
    ass.append(f'Dialogue: 1,{ts(0.15)},{ts(D)},HK,,0,0,0,,{{\\fad(400,0)}}' + '\\N'.join(fr(l).upper() for l in cfg['accroche']))
if cfg.get('credit'):
    ass.append(f'Dialogue: 1,{ts(0.15)},{ts(D)},CR,,0,0,0,,{{\\fad(400,0)}}' + fr(cfg['credit']).upper())
open(os.path.join(OUT, 'st.ass'), 'w').write('\n'.join(ass) + '\n')

# ---------- vidéo ----------
LOOK = 'format=gray,eq=contrast=1.12:brightness=-0.02:gamma=0.95,format=yuv420p'
fc = []; n = len(morceaux)
fc.append(f'[0:v]split={n}' + ''.join(f'[v{k}]' for k in range(n)))
fc.append(f'[0:a]asplit={n}' + ''.join(f'[a{k}]' for k in range(n)))
for k, (t0, t1, cx, cy, h, z0, z1) in enumerate(morceaux):
    h = min(h, Z[3] - Z[1]); w = h * 1.5
    if w > Z[2] - Z[0]: w = Z[2] - Z[0]; h = w / 1.5
    x = max(Z[0], min(Z[2] - w, cx - w / 2)); y = max(Z[1], min(Z[3] - h, cy - h / 2))
    d = t1 - t0
    zz = f'({z0}+({z1}-{z0})*min(t/{d:.3f},1))'
    fc.append(f'[v{k}]trim={t0}:{t1},setpts=PTS-STARTPTS,fps={FPS},crop={int(w)}:{int(h)}:{int(x)}:{int(y)},'
              f'scale={PW * 2}:{PH * 2}:flags=lanczos,'
              f"scale=w='trunc({PW}*{zz}/2)*2':h='trunc({PH}*{zz}/2)*2':eval=frame:flags=lanczos,crop={PW}:{PH},"
              f'{LOOK},unsharp=5:5:0.6,setsar=1[q{k}]')
    fc.append(f'[a{k}]atrim={t0}:{t1},asetpts=PTS-STARTPTS,afade=t=in:d=0.03,afade=t=out:st={d - 0.05:.3f}:d=0.05[s{k}]')
fc.append(''.join(f'[q{k}]' for k in range(n)) + f'concat=n={n}:v=1:a=0[img]')
fc.append(''.join(f'[s{k}]' for k in range(n)) + f'concat=n={n}:v=0:a=1[voix0]')
fc.append(f'[img]noise=alls=7:allf=t,vignette=PI/5[img2]')
fc.append(f'color=c=0x0A0A0A:s={W}x{H}:r={FPS}:d={D:.3f},format=yuv420p[fond]')
fc.append(f'[fond][img2]overlay=0:{PY}:shortest=1[c1]')
# filet rouge au-dessus du contexte, filets fins autour de l'image
fc.append(f'[c1]drawbox=x={W // 2 - 40}:y=226:w=80:h=4:color=0xB3121A@1:t=fill,'
          f'drawbox=x=0:y={PY - 1}:w={W}:h=1:color=white@0.18:t=fill,drawbox=x=0:y={PY + PH}:w={W}:h=1:color=white@0.18:t=fill[c2]')
fc.append(f"[c2]subtitles={os.path.join(OUT, 'st.ass')}:fontsdir={FONTDIR},fade=t=in:st=0:d=0.5,fade=t=out:st={D - 0.7:.3f}:d=0.7[v]")
fc.append(f'[voix0]aformat=channel_layouts=stereo,highpass=f=80,lowpass=f=9000,afftdn=nf=-30,'
          f'loudnorm=I=-15:TP=-1.5:LRA=9,aresample=48000,afade=t=in:d=0.3,afade=t=out:st={D - 0.7:.3f}:d=0.7[a]')
sortie = os.path.join(OUT, 'reel.mp4')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-filter_complex', ';'.join(fc), '-map', '[v]', '-map', '[a]',
                '-c:v', 'libx264', '-preset', 'slow', '-crf', '20', '-pix_fmt', 'yuv420p', '-r', str(FPS),
                '-c:a', 'aac', '-b:a', '192k', '-t', f'{D:.3f}', '-movflags', '+faststart', sortie], check=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', sortie, '-vf', f'fps={8 / D:.4f},scale=360:640,tile=4x2', '-frames:v', '1',
                os.path.join(OUT, 'planche.jpg')], check=True)
if os.path.getsize(sortie) > 19.5e6:
    tmp = sortie + '.tmp.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', sortie, '-c:v', 'libx264', '-preset', 'slow', '-crf', '25',
                    '-c:a', 'copy', '-movflags', '+faststart', tmp], check=True)
    os.replace(tmp, sortie)
print('OK', sortie, f'{D:.1f} s', f'{os.path.getsize(sortie) / 1e6:.1f} Mo')

#!/usr/bin/env python3
"""Moteur v3 des reels du compte Canon (espace Publer C). Un seul outil, un seul fichier par émission.

  python3 reel.py soustitres sous-titres.json3 texte.txt   texte compact (sous-titres YouTube) pour choisir les extraits
  python3 reel.py mots serie.json [id ...]        transcrit seulement les passages retenus, affiche les mots horodatés
  python3 reel.py monter serie.json [id ...]      monte, contrôle, écrit <sortie>/<id>/reel.mp4 et planche.jpg
  python3 reel.py planches serie.json sortie.jpg [id ...]   assemble les planches (3 reels par image)

serie.json (temps en secondes de l'émission) :
  source, sortie     vidéo et dossier de travail ; "decalage" si la source est un extrait (seconde de l'émission à t=0)
  zone               [x0, y0, x1, y1] partie propre de l'image : exclut bandeau, logo, sous-titres incrustés
  credit             « Images : … » (discret, toute la durée)
  noms_propres       ["Raúl Castro", ...] aide la transcription à bien les écrire
  reels : [{
    id, accroche     ["LIGNE 1", "LIGNE *ROUGE*"]
    passages         [[début, fin], ...] ; option 3e valeur : {"zone": [...], "langue": "es", "muet": true}
    corrections      [[temps, "mot transcrit", "mot juste"], ...]   ("" = mot masqué)
    traduction       [[début, fin, "phrase"], ...]  parole étrangère : remplace les sous-titres mot à mot
    noms             [[début, fin, "Nom", "qualité"], ...]  synthé d'identification
    cadres           [[début, fin, cx, cy, h], ...]  force le cadrage (sinon automatique sur le visage)
    illustrations    [[début, fin, seconde source, zone?], ...]  pose d'autres images de la vidéo sur la voix
    archive          true : image un peu plus contrastée, sans recadrage brusque
  }]
"""
import json, os, re, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
NOIR = os.path.join(ICI, 'polices', 'BarlowCondensed-Black.ttf')
W, H = 1080, 1920
PH, PY = 1350, 330            # panneau vidéo 4:5 ; 330-1680
CARTE_Y = 256                 # la grille du profil (3:4) rogne à y < 240 et y > 1680
ST_Y = 1395                   # centre des sous-titres : au-dessus de la légende Instagram
LARG = 860                    # largeur utile des textes : à gauche des boutons Instagram
CIBLE_MO = 14.0               # Publer refuse vers 19 Mo
ROUGE, ENCRE, JAUNE = (214, 26, 26), (17, 17, 17), '&H0000D4FF&'

def run(*a): return subprocess.run(a, check=True, capture_output=True, text=True).stdout
def police(t): return ImageFont.truetype(NOIR, t)
def typo(t):
    t = t.replace("'", '’')
    t = re.sub(r'\s*([?!;:»])', '\u00a0\\1', t)
    return re.sub(r'«\s*', '«\u00a0', t)

def charge(p, ids):
    c = json.load(open(p)); os.makedirs(c['sortie'], exist_ok=True)
    c['reels'] = [r for r in c['reels'] if not ids or r['id'] in ids]
    for r in c['reels']:
        r['src'] = r.get('source', c.get('source')); r['dec'] = r.get('decalage', c.get('decalage', 0))
        r['dir'] = os.path.join(c['sortie'], r['id']); os.makedirs(r['dir'], exist_ok=True)
        r['passages'] = [(p[0], p[1], p[2] if len(p) > 2 else {}) for p in r['passages']]
    return c

# ------------------------------------------------------------------ transcription ciblée
def mots(c):
    from faster_whisper import WhisperModel
    m = WhisperModel('large-v3-turbo', device='cpu', compute_type='int8', cpu_threads=os.cpu_count())
    aide = ', '.join(c.get('noms_propres', [])) or None
    for r in c['reels']:
        o = []
        for a, b, opt in r['passages']:
            if opt.get('muet'): continue
            x = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(max(0, a - r['dec'] - .3)), '-t', str(b - a + 1.2), '-i', r['src'],
                                '-f', 'f32le', '-ac', '1', '-ar', '16000', '-'], capture_output=True, check=True).stdout
            seg, _ = m.transcribe(np.frombuffer(x, np.float32), language=opt.get('langue', 'fr'), beam_size=5, word_timestamps=True,
                                  condition_on_previous_text=False, hotwords=aide)
            d0 = max(r['dec'], a - .3); ws = []
            for s in seg:
                for w in s.words:
                    t = w.word.strip()
                    if ws and t[:1] in "'’-" and w.start + d0 - ws[-1][1] < .3: ws[-1][1] = round(w.end + d0, 2); ws[-1][2] += t
                    elif ws and ws[-1][2][-1:] in "'’": ws[-1][1] = round(w.end + d0, 2); ws[-1][2] += t
                    else: ws.append([round(w.start + d0, 2), round(w.end + d0, 2), t])
            o += ws
        json.dump(o, open(os.path.join(r['dir'], 'mots.json'), 'w'), ensure_ascii=False)
        print(f"## {r['id']}\n" + ' '.join(f'{w[2]}|{w[0]:.1f}' for w in o) + (f'  (fin {o[-1][1]:.2f})' if o else ''))

# ------------------------------------------------------------------ cadrage
_det = None
def visages(im):
    global _det
    h, w = im.shape[:2]; k = 640 / w; p = cv2.resize(im, (640, int(h * k)))
    if _det is None: _det = cv2.FaceDetectorYN.create(os.path.join(ICI, 'yunet.onnx'), '', (640, p.shape[0]), .72)
    _det.setInputSize((640, p.shape[0])); f = _det.detect(p)[1]
    return [] if f is None else [(x[0] / k, x[1] / k, x[2] / k, x[3] / k) for x in f]

def lire(src, t0, t1, fps, sw, sh):
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{t0:.3f}', '-t', f'{t1 - t0 + .2:.3f}', '-i', src, '-vf', f'fps={fps}',
                          '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for _ in range(max(1, round((t1 - t0) * fps))):
        b = p.stdout.read(sw * sh * 3)
        if len(b) < sw * sh * 3: break
        yield np.frombuffer(b, np.uint8).reshape(sh, sw, 3)
    p.stdout.close(); p.terminate(); p.wait()

def plans_de(petits, fps):
    """changements de plan : saut d'image net, comparé à l'agitation voisine"""
    d = np.array([0.] + [float(np.abs(a - b).mean()) for a, b in zip(petits[1:], petits[:-1])])
    b = [0]
    for i in range(1, len(d)):
        v = np.r_[d[max(1, i - 8):i], d[i + 1:i + 9]]
        if d[i] > 11 and d[i] > 3.2 * (np.median(v) if len(v) else 0) + 2 and i - b[-1] > fps * .4: b.append(i)
    return b + [len(petits)]

def cadrer(r, c, a, zone, faces, bornes, mots_, fps, archive):
    """boîte (cx, cy, h) image par image : suit le visage en douceur, relance le rythme sur les plans longs"""
    n = bornes[-1]; out = np.zeros((n, 3)); libre = np.zeros(n, bool); X0, Y0, X1, Y1 = zone; k = 0
    HM = min(Y1 - Y0, (X1 - X0) / .8)
    for s, e in zip(bornes[:-1], bornes[1:]):
        ts, te = a + s / fps, a + e / fps
        force = next((f for f in r.get('cadres', []) if f[0] < (ts + te) / 2 < f[1]), None)
        pts = [(i, max(faces[i], key=lambda f: f[2] * f[3])) for i in range(s, e) if faces.get(i)]
        ech = [i for i in range(s, e) if i in faces]
        visage = not force and len(pts) >= max(1, .4 * len(ech))
        # coupes internes (recadrage) sur une respiration quand une personne parle longtemps
        coupes = [s]
        if visage and not archive and te - ts > 6:
            for w0, w1 in zip(mots_[:-1], mots_[1:]):
                i = int((w1[0] - .06 - a) * fps)
                if (w0[2][-1:] in '.,?!;:' or w1[0] - w0[1] > .3) and i - coupes[-1] > 2.8 * fps and e - i > 2 * fps and i > s: coupes.append(i)
        coupes.append(e)
        if visage:
            I = np.array([p[0] for p in pts]); F = np.array([p[1] for p in pts])
            fx = F[:, 0] + F[:, 2] / 2; fy = F[:, 1] + F[:, 3] / 2; fh = float(np.median(F[:, 3]))
            garde = np.abs(fx - np.median(fx)) < 1.6 * fh; I, fx, fy = I[garde], fx[garde], fy[garde]
            # 30 % du panneau pour le visage ; jamais plus de 2,3x d'agrandissement ; très gros plan : on recule au-delà de l'image
            h0 = float(np.clip(fh / .30, min(HM, max(.55 * HM, PH / 2.3)), HM)); bas = float(np.median(F[garde, 1] + F[garde, 3]))
            if fh / h0 > .40: h0 = min(fh / .37, (X1 - X0) / .8, 1.6 * HM)
            t = np.arange(s, e); sx, sy = np.interp(t, I, fx), np.interp(t, I, fy)
            g = np.exp(-.5 * (np.arange(-3 * int(fps), 3 * int(fps) + 1) / (1.1 * fps)) ** 2); g /= g.sum(); pad = len(g) // 2
            sx, sy = (np.convolve(np.pad(v, pad, 'edge'), g, 'valid') for v in (sx, sy))
        for q, (u, v) in enumerate(zip(coupes[:-1], coupes[1:])):
            x = np.linspace(0, 1, v - u); lent = x * x * (3 - 2 * x)
            ampl = min(.07, .012 * (v - u) / fps + .015)
            z = 1 + ampl * (lent if k % 2 == 0 else 1 - lent)
            if visage and q % 2: z = z * 1.13
            k += 1
            if visage:
                h = h0 / z; y = sy[u - s:v - s] + .09 * h; y = np.clip(y, Y0 + h / 2, np.maximum(Y1 - h / 2, Y0 + h / 2))
                y = np.minimum(y, sy[u - s:v - s] - fh * .62 + .5 * h - .13 * h)   # le front reste sous la carte
                y = np.maximum(y, Y0 + .42 * h)   # le haut de l'image reste caché par la carte
                out[u:v, 0] = sx[u - s:v - s]; out[u:v, 1] = y; out[u:v, 2] = h; libre[u:v] = True
            else:
                cx, cy, h = force[2:5] if force else ((X0 + X1) / 2, (Y0 + Y1) / 2, HM)
                if not force and pts: cx = float(np.median([p[1][0] + p[1][2] / 2 for p in pts]))
                out[u:v] = np.c_[np.full(v - u, cx), np.full(v - u, cy), min(h, HM) / z]
    hh = out[:, 2]; ww = hh * .8
    out[:, 0] = np.clip(out[:, 0], X0 + ww / 2, X1 - ww / 2); out[~libre, 1] = np.clip(out[:, 1], Y0 + hh / 2, Y1 - hh / 2)[~libre]
    return out

# ------------------------------------------------------------------ textes
def carte(lignes, dest):
    """carte blanche ajustée au texte, coins arrondis, ombre douce"""
    parts = [[(p, i % 2 == 1) for i, p in enumerate(typo(l).split('*')) if p] for l in lignes]
    t = 92
    while max(sum(police(t).getlength(x) for x, _ in l) for l in parts) > W - 120 - 72: t -= 1
    f = police(t); il = int(t * .98); hb = il * len(parts) + 44
    lb = int(max(sum(f.getlength(x) for x, _ in l) for l in parts)) + 72; x0 = (W - lb) // 2
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); omb = Image.new('L', (W, H), 0)
    ImageDraw.Draw(omb).rounded_rectangle([x0, CARTE_Y + 8, x0 + lb, CARTE_Y + hb + 8], 18, fill=120)
    im.putalpha(Image.fromarray(cv2.GaussianBlur(np.array(omb), (0, 0), 14)))
    d = ImageDraw.Draw(im); d.rounded_rectangle([x0, CARTE_Y, x0 + lb, CARTE_Y + hb], 18, fill=(255, 255, 255, 255))
    for i, l in enumerate(parts):
        x = (W - sum(f.getlength(p) for p, _ in l)) / 2; y = CARTE_Y + 22 + il * i + il / 2
        for p, rouge in l: d.text((x, y), p, font=f, fill=(ROUGE if rouge else ENCRE) + (255,), anchor='lm'); x += f.getlength(p)
    im.save(dest); return t, CARTE_Y + hb

def synthe(nom, qualite, y, dest):
    f1, f2 = police(50), police(34); nom, qualite = typo(nom).upper(), typo(qualite).upper()
    l = int(max(f1.getlength(nom), f2.getlength(qualite))) + 52
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([60, y, 60 + l, y + 112], fill=(12, 12, 12, 215)); d.rectangle([60, y, 68, y + 112], fill=ROUGE + (255,))
    d.text((92, y + 34), nom, font=f1, fill=(255, 255, 255, 255), anchor='lm')
    d.text((92, y + 82), qualite, font=f2, fill=(215, 215, 215, 255), anchor='lm'); im.save(dest)

def ts(t):
    t = max(t, 0); return f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'

PETITS = set('le la les de des du un une à et au aux pour par dans leur leurs ce ces son sa ses que qui en ne se'.split())
def soustitres(r, seq, D, dest, credit):
    """seq : [(mots du passage, début source, début montage, fin montage)]"""
    L = ['[Script Info]', 'ScriptType: v4.00+', f'PlayResX: {W}', f'PlayResY: {H}', 'WrapStyle: 2', 'ScaledBorderAndShadow: yes', '', '[V4+ Styles]',
         'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
         'Style: ST,Barlow Condensed Black,116,&H00FFFFFF,&H00FFFFFF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,5,3,5,0,0,0,1',
         'Style: TR,Barlow Condensed Black,84,&H00FFFFFF,&H00FFFFFF,&H00101010,&H64000000,0,0,0,0,100,100,0,0,1,4.5,3,5,0,0,0,1',
         'Style: CR,Barlow Condensed Black,29,&H50FFFFFF,&H00FFFFFF,&HA0000000,&H00000000,0,0,0,0,100,100,1,0,1,1.5,0,2,60,60,388,1',
         '', '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    pos = f'{{\\pos({W // 2},{ST_Y})'; tot = []
    for ws, src0, m0, m1 in seq:
        g = []; groupes = []
        for i, w in enumerate(ws):
            g.append(w); nx = ws[i + 1] if i + 1 < len(ws) else None
            plein = nx and police(116).getlength(typo(' '.join(x[2] for x in g + [nx])).upper()) > LARG
            if nx is None or w[2][-1:] in '.,?!;:…' or nx[0] - w[1] > .35: groupes.append(g); g = []
            elif len(g) >= 3 or plein:
                if len(g) > 1 and g[-1][2].lower() in PETITS and not plein: groupes.append(g[:-1]); g = [g[-1]]
                else: groupes.append(g); g = []
        for k, g in enumerate(groupes):
            fin = g[-1][1] + .35
            if k + 1 < len(groupes): fin = min(fin, groupes[k + 1][0][0]) if groupes[k + 1][0][0] - g[-1][1] > .35 else groupes[k + 1][0][0]
            for j, w in enumerate(g):
                a = w[0] - src0 + m0; b = min((g[j + 1][0] if j + 1 < len(g) else fin) - src0 + m0, m1)
                txt = ' '.join(('{\\c' + JAUNE + '}' + typo(x[2]).upper() + '{\\c&HFFFFFF&}') if x is w else typo(x[2]).upper() for x in g)
                pop = '\\fscx106\\fscy106\\t(0,80,\\fscx100\\fscy100)' if j == 0 else ''
                L.append(f'Dialogue: 0,{ts(a)},{ts(b)},ST,,0,0,0,,{pos}{pop}}}{txt}'); tot.append((a, b, 1, police(116).getlength(typo(' '.join(x[2] for x in g)).upper())))
        for a, b, t in r.get('traduction', []):
            if not (src0 - .3 <= a < src0 + (m1 - m0)): continue
            # taille constante ; deux lignes au plus, sinon la phrase se partage en plusieurs cartons
            f = police(84); lignes = ['']
            for m in typo(t).upper().split(' '):
                if lignes[-1] and f.getlength(lignes[-1] + ' ' + m) > LARG: lignes.append(m)
                else: lignes[-1] = (lignes[-1] + ' ' + m).strip()
            nb = -(-len(lignes) // 2); mm = typo(t).upper().split(' '); tl = len(' '.join(mm)); blocs = [[]]
            for m in mm:
                if len(blocs) < nb and len(' '.join(sum(blocs, []))) >= tl * len(blocs) / nb: blocs.append([])
                blocs[-1].append(m)
            a, b = max(a - src0 + m0, m0), min(b - src0 + m0, m1); u = a
            for q in blocs:
                x = ' '.join(q); v = u + (b - a) * len(x) / sum(len(' '.join(z)) for z in blocs)
                best = [x] if f.getlength(x) <= LARG else min(([' '.join(q[:k]), ' '.join(q[k:])] for k in range(1, len(q))), key=lambda l: max(map(f.getlength, l)))
                L.append(f"Dialogue: 0,{ts(u)},{ts(v)},TR,,0,0,0,,{pos}\\fad(60,0)}}" + '\\N'.join(best)); tot.append((u, v, len(best), max(map(f.getlength, best)))); u = v
            if len(t) / max(b - a, .1) > 21: print(f'   ! traduction trop rapide à lire ({len(t) / (b - a):.0f} signes/s) : {t}')
    if credit: L.append(f'Dialogue: 0,{ts(0)},{ts(D)},CR,,0,0,0,,{typo(credit).upper()}')
    open(dest, 'w').write('\n'.join(L) + '\n'); return tot

# ------------------------------------------------------------------ montage
def monter(c):
    for r in c['reels']:
        src, dec, d = r['src'], r['dec'], r['dir']; alertes = []
        pr = json.loads(run('ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,r_frame_rate', '-of', 'json', src))['streams'][0]
        sw, sh = pr['width'], pr['height']; n, q = map(int, pr['r_frame_rate'].split('/')); fps = n / q
        if fps > 31: fps /= 2          # 50 -> 25, 60 -> 30 : jamais de conversion bancale
        archive = r.get('archive', c.get('archive', False))
        W_ = json.load(open(os.path.join(d, 'mots.json'))) if os.path.exists(os.path.join(d, 'mots.json')) else []
        for t, vieux, neuf in r.get('corrections', []):
            x = [w for w in W_ if w[2].lower().strip('.,;:!?…') == vieux.lower().strip('.,;:!?…') and abs(w[0] - t) < .8]
            if x: min(x, key=lambda w: abs(w[0] - t))[2] = neuf
            else: alertes.append(f'correction introuvable {t} {vieux}')
        # coupes : jamais dans un mot, et calées sur l'image
        morceaux = []; m = 0.
        for a, b, opt in r['passages']:
            ws = [w for w in W_ if a - .15 <= w[0] < b - .02]
            if ws and not opt.get('exact'):
                a = min(a, ws[0][0] - .10); b = max(b, ws[-1][1] + .30)
                if morceaux and a < morceaux[-1][1]: a = morceaux[-1][1]
            a, b = round(a * fps) / fps, round(b * fps) / fps
            morceaux.append((a, b, opt, [] if opt.get('langue', 'fr') != 'fr' or opt.get('muet') else [w for w in ws if w[2]], m)); m += b - a
        D = m
        taille, bas_carte = carte(r['accroche'], os.path.join(d, 'carte.png'))
        if taille < 74: alertes.append(f'accroche trop longue : texte réduit à {taille} px, raccourcir')
        tot = soustitres(r, [(ws, a, m0, m0 + b - a) for a, b, o, ws, m0 in morceaux], D, os.path.join(d, 'st.ass'), r.get('credit', c.get('credit')))
        if max([x[3] for x in tot] + [0]) > LARG + 60: alertes.append('sous-titre trop large')
        # audio : raccords fondus, voix nettoyée, volume calé en deux passes à -14 LUFS
        wav = os.path.join(d, 'voix.wav'); ent = []
        for a, b, *_ in morceaux: ent += ['-ss', f'{a - dec:.3f}', '-t', f'{b - a:.3f}', '-i', src]
        fa = [f'[{i}:a:0]aformat=sample_rates=48000:channel_layouts=stereo,afade=t=in:d=0.02,afade=t=out:st={b - a - .06:.3f}:d=0.06,apad,atrim=0:{b - a:.4f}[s{i}]' for i, (a, b, *_) in enumerate(morceaux)]
        ch = ';'.join(fa) + ';' + ''.join(f'[s{i}]' for i in range(len(fa))) + f'concat=n={len(fa)}:v=0:a=1,highpass=f=75,afftdn=nr=8:nf=-45,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=160:makeup=2,afade=t=out:st={D - .25:.3f}:d=0.25'
        run('ffmpeg', '-v', 'error', '-y', *ent, '-filter_complex', ch, wav)
        def mesure(f):
            e = subprocess.run(['ffmpeg', '-hide_banner', '-i', f, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-vn', '-f', 'null', '-'], capture_output=True, text=True).stderr
            return json.loads(e[e.rindex('{'):e.rindex('}') + 1])
        q = mesure(wav)
        ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={q['input_i']}:measured_TP={q['input_tp']}:measured_LRA={q['input_lra']}:"
              f"measured_thresh={q['input_thresh']}:offset={q['target_offset']}:linear=true,aresample=48000")
        # synthés
        imgs = ['-i', os.path.join(d, 'carte.png')]; fv = '[0:v][1:v]overlay=0:0[v0]'; k = 0
        for a, b, nom, qual in r.get('noms', []):
            mo = next((x for x in morceaux if x[0] - .3 <= a < x[1]), None)
            if not mo: alertes.append(f'nom hors passage : {nom}'); continue
            f = os.path.join(d, f'nom{k}.png'); synthe(nom, qual, 1130, f); imgs += ['-loop', '1', '-t', f'{D:.3f}', '-framerate', str(fps), '-i', f]
            u, v = a - mo[0] + mo[4], min(b - mo[0] + mo[4], D); u = max(u, 0)
            fv += f';[{k + 2}:v]format=rgba,fade=t=in:st={u:.2f}:d=0.2:alpha=1,fade=t=out:st={v - .2:.2f}:d=0.2:alpha=1[n{k}];[v{k}][n{k}]overlay=0:0:enable=\'between(t,{u:.2f},{v:.2f})\'[v{k + 1}]'; k += 1
        fv += f";[v{k}]subtitles={os.path.join(d, 'st.ass')}:fontsdir={os.path.join(ICI, 'polices')},format=yuv420p[v]"
        debit = int(min(9e6, CIBLE_MO * 8e6 / D - 170e3)); sortie = os.path.join(d, 'reel.mp4')
        enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', f'{fps}', '-i', '-', *imgs, '-i', wav,
                                '-filter_complex', fv + f';[{k + 2}:a]{ln}[a]', '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                                '-maxrate', str(debit), '-bufsize', str(debit * 2), '-profile:v', 'high', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                                '-c:a', 'aac', '-b:a', '160k', '-t', f'{D:.3f}', '-movflags', '+faststart', sortie], stdin=subprocess.PIPE)
        gx = np.ones((H, 1, 1), np.float32) * .42
        for a, b, opt, ws, m0 in morceaux:
          # découpe visuelle du passage : image d'origine, ou illustration prise ailleurs
          zp = opt.get('zone', r.get('zone', c.get('zone', [0, 0, sw, sh]))); vis = []; t = a; f1 = lambda x: round(x * fps) / fps
          for il in sorted(r.get('illustrations', [])):
              u, v = f1(max(il[0], a)), f1(min(il[1], b))
              if v <= u: continue
              if u > t: vis.append((t, u, t, zp))
              vis.append((u, v, il[2] + u - il[0], il[3] if len(il) > 3 else zp)); t = v
          if b > t + .5 / fps: vis.append((t, b, t, zp))
          for ta, tb, sa, zone in vis:
            a, b = sa, sa + tb - ta
            petits, faces = [], {}; pas = max(1, round(fps / 5))
            for i, im in enumerate(lire(src, a - dec, b - dec, fps, sw, sh)):
                petits.append(cv2.resize(im, (96, 54), interpolation=cv2.INTER_AREA).astype(np.float32))
                if i % pas == 0:
                    faces[i] = [f for f in visages(im) if f[3] > sh * .07 and zone[0] < f[0] + f[2] / 2 < zone[2] and f[1] + f[3] * .7 < zone[3]]
            bornes = plans_de(petits, fps); box = cadrer(r, c, a, zone, faces, bornes, [w for w in W_ if a <= w[0] < b], fps, archive)
            print(f"  {a:.1f}-{b:.1f} plans : " + ' '.join(f'{a + s / fps:.1f}{"v" if any(faces.get(i) for i in range(s, e)) else ""}' for s, e in zip(bornes[:-1], bornes[1:])))
            if not archive:
                for x, y in zip(bornes[:-1], bornes[1:]):
                    tx = ta + x / fps
                    if y - x > fps * .7 and not any(faces.get(i) for i in range(x, y)) and not any(f[0] < a + (x + y) / 2 / fps < f[1] for f in r.get('cadres', [])):
                        alertes.append(f'plan sans visage à {tx:.1f} : le cadrer (cadres) ou le couvrir (illustrations)')
            nb = round((b - a) * fps); i = -1
            for i, im in enumerate(lire(src, a - dec, b - dec, fps, sw, sh)):
                cx, cy, h = box[min(i, len(box) - 1)]; e = PH / h
                p = cv2.warpAffine(im, np.float32([[e, 0, W / 2 - cx * e], [0, e, PH / 2 - cy * e]]), (W, PH), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
                p = cv2.addWeighted(p, 1.45, cv2.GaussianBlur(p, (0, 0), 2.2), -.45, 0)
                p = cv2.convertScaleAbs(p, alpha=1.07 if archive else 1.04, beta=-7 if archive else -3)
                # fond : l'image elle-même, très floue et sombre
                z = im[int(zone[1]):int(zone[3]), int(max(zone[0], cx - h * .4)):int(min(zone[2], cx + h * .4))]
                f = cv2.GaussianBlur(cv2.resize(z, (54, 96), interpolation=cv2.INTER_AREA), (0, 0), 7)
                t = (cv2.resize(f, (W, H), interpolation=cv2.INTER_CUBIC) * gx).astype(np.uint8)
                hy, by = (zone[1] - cy) * e + PH / 2, (zone[3] - cy) * e + PH / 2
                if hy > 1 or by < PH - 1:   # l'image ne remplit pas le panneau : fondu vers le fond
                    yy = np.arange(PH, dtype=np.float32); al = np.ones(PH, np.float32)
                    if hy > 1: al *= np.clip((yy - hy) / 60, 0, 1)
                    if by < PH - 1: al *= np.clip((by - yy) / 170, 0, 1)
                    al = (al * al * (3 - 2 * al))[:, None, None]; p = (p * al + t[PY:PY + PH] * (1 - al)).astype(np.uint8)
                t[PY:PY + PH] = p; enc.stdin.write(t.tobytes())
            for _ in range(nb - i - 1): enc.stdin.write(t.tobytes())
        enc.stdin.close(); enc.wait()
        controler(r, d, sortie, D, tot, alertes, bas_carte, mesure)

def controler(r, d, sortie, D, tot, alertes, bas_carte, mesure):
    s = json.loads(run('ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,duration', '-of', 'json', sortie))['streams']
    du = {x['codec_type']: float(x['duration']) for x in s}; q = mesure(sortie); mo = os.path.getsize(sortie) / 1e6
    if abs(du['video'] - du['audio']) > .15: alertes.append(f"son {du['audio']:.2f} s / image {du['video']:.2f} s")
    if not -15.5 < float(q['input_i']) < -12.5: alertes.append(f"volume {q['input_i']} LUFS")
    if mo > 16: alertes.append(f'fichier trop lourd {mo:.1f} Mo')
    if not 13 <= D <= 60: alertes.append(f'durée {D:.0f} s')
    cap = cv2.VideoCapture(sortie); tuiles = []; touche = []; coupe = []
    for i in range(int(D * 2)):
        t = i / 2 + .2; cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, im = cap.read()
        if not ok: continue
        nl = next((x for x in tot if x[0] <= t < x[1]), None)
        for f in visages(im[PY:PY + PH]):
            if f[3] < 150: continue
            if nl and f[1] + f[3] * .97 + PY > ST_Y - 46 * nl[2]and abs(f[0] + f[2] / 2 - W / 2) < nl[3] / 2 + f[2] / 2 and f[1] + PY < ST_Y: touche.append(round(t, 1))
            if f[1] + PY + f[3] * .12 < bas_carte: coupe.append(round(t, 1))
    sombre = []
    for i in (0, .5):
        cap.set(cv2.CAP_PROP_POS_MSEC, i * 1000 + 50); ok, im = cap.read()
        if ok and im[bas_carte:1300].mean() < 22: sombre.append(i)
    if sombre: alertes.append('ouverture trop sombre : décaler le début ou poser une illustration')
    if touche: alertes.append(f'sous-titre sur un visage à {touche}')
    if coupe: alertes.append(f'carte sur un visage à {coupe}')
    for i in range(8):
        cap.set(cv2.CAP_PROP_POS_MSEC, (D - .4) * i / 7 * 1000 + 100); ok, im = cap.read()
        if ok: tuiles.append(cv2.resize(im, (270, 480), interpolation=cv2.INTER_AREA))
    cv2.imwrite(os.path.join(d, 'planche.jpg'), np.hstack(tuiles), [cv2.IMWRITE_JPEG_QUALITY, 85])
    print(f"{'OK' if not alertes else 'À REVOIR'} {r['id']} {D:.1f} s {mo:.1f} Mo {q['input_i']} LUFS" + ''.join('\n   ! ' + a for a in alertes), flush=True)

def soustitres_youtube(f, dest):
    L = []; s = None; b = []
    for e in json.load(open(f))['events']:
        x = ''.join(g.get('utf8', '') for g in e.get('segs', [])).replace('\n', ' ').strip(); t = e['tStartMs'] / 1000
        if not x: continue
        if s is None: s = t
        b.append(x)
        if t - s > 11: L.append(f'{int(s)} {" ".join(b)}'); s = None; b = []
    if b: L.append(f'{int(s)} {" ".join(b)}')
    open(dest, 'w').write('\n'.join(L)); print(len(L), 'lignes', sum(map(len, L)), 'signes')

if __name__ == '__main__':
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == 'soustitres': soustitres_youtube(*a)
    elif cmd == 'planches':
        c = charge(a[0], a[2:]); ims = [cv2.imread(os.path.join(r['dir'], 'planche.jpg')) for r in c['reels']]
        for k in range(0, len(ims), 3): cv2.imwrite(a[1].replace('.jpg', f'{k // 3}.jpg'), np.vstack(ims[k:k + 3]), [cv2.IMWRITE_JPEG_QUALITY, 82])
    else: {'mots': mots, 'monter': monter}[cmd](charge(a[0], a[1:]))

"""Visuels Instagram et YouTube de Progrès & Société (DA « le recadrage »).
Usage :
  python3 visuels.py citation   --texte "« Vous m'avez fait *honte* ! »" --auteur "Robert Badinter" --lieu-date "Paris, 16 juillet 1992" --annee 1992 [--image fond.jpg] --sortie citation.png
  python3 visuels.py couverture --titre "La colère de Badinter" --lieu-date "Paris, 16 juillet 1992" --annee 1992 --image image.jpg --sortie couverture.png
  python3 visuels.py story      --titre "La colère de Badinter" --lieu-date "Paris, 16 juillet 1992" --annee 1992 --image image.jpg --sortie story.png
  python3 visuels.py une        --mot "Discours" --sortie une-discours.png        (couverture de story à la une)
  python3 visuels.py profil     --sortie profil.png
Dans --texte, *mot* met un mot en relief (capitales noires, plus grand).
Images : n'importe quel format ; la couverture et la story passent l'image d'archive dans un cadre 3:2."""
import argparse, os, re, html as H
from playwright.sync_api import sync_playwright
ICI = os.path.dirname(os.path.abspath(__file__)); POL = os.path.join(ICI, 'polices')
BRUN, CLAIR, GREGE, GREGE2, BRUNM = '#4A2A1E', '#F5F1EC', '#E3D6CB', '#C9A994', '#5E3A2C'
def e(s): return H.escape(s or '', quote=False)
def typo(s):
    s = s.replace("'", '’')
    s = re.sub(r'\s*([!?:;»])', '\u00a0\\1', s); s = re.sub(r'«\s*', '«\u00a0', s)
    s = re.sub(r'(\d) (\d{3})', '\\1\u00a0\\2', s)
    return s
def relief(s):
    return re.sub(r'\*(.+?)\*', lambda m: f'<span class="r">{m.group(1)}</span>', e(typo(s)))
def sym(h, col=CLAIR, extra=''):
    w = h*4/3; s = 0.075*h; inner = h-2*s
    return (f'<div aria-hidden="true" style="position:absolute;{extra};width:{w:.1f}px;height:{h}px;box-sizing:border-box;border:{s:.1f}px solid {col};'
            f'border-radius:{0.2*h:.1f}px/{0.24*h:.1f}px;overflow:hidden"><span style="position:absolute;left:0;right:0;top:{-0.0605*inner:.1f}px;'
            f'text-align:center;font:900 {1.4634*inner:.1f}px/1 BS;color:{col}">&amp;</span></div>')
def page(w, h, corps, fond_img=None, op=0.18):
    bg = (f'<div style="position:absolute;inset:-20px;background:url(\'file://{fond_img}\') center/cover;filter:grayscale(1) blur(6px);opacity:{op}"></div>' if fond_img else '')
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:BS;src:url('file://{POL}/BigShoulders-Black.ttf');font-weight:900}}
@font-face{{font-family:BS;src:url('file://{POL}/BigShoulders-Bold.ttf');font-weight:700}}
html,body{{margin:0}} p,h1{{margin:0;position:absolute}} .r{{font-weight:900;text-transform:uppercase;font-size:1.22em;color:{CLAIR}}}
</style></head><body><div id="c" style="position:relative;width:{w}px;height:{h}px;overflow:hidden;background:{BRUN};font-family:BS;color:{CLAIR}">{bg}{corps}</div></body></html>'''
def annee(a, css): return f'<p aria-hidden="true" style="{css};font-weight:900;line-height:.8;color:{BRUNM};white-space:nowrap">{e(a)}</p>'
def cadre(img, top):
    return f'<div style="position:absolute;left:0;top:{top}px;width:1080px;height:720px;background:url(\'file://{img}\') center/cover"></div>'
def build(a):
    img = os.path.abspath(a.image) if a.image else None
    if a.type == 'citation':
        c = annee(a.annee, 'right:-30px;bottom:-60px;font-size:560px')
        c += sym(54, CLAIR, 'left:72px;top:72px')
        c += f'<p style="left:72px;top:196px;font-weight:900;font-size:32px;line-height:1;text-transform:uppercase;color:{GREGE}">{e(a.auteur)}<br><span style="font-weight:700;text-transform:none;color:{GREGE2}">{e(typo(a.lieu_date))}</span></p>'
        c += f'<p id="fit" style="left:72px;right:72px;top:300px;font-weight:700;font-size:84px;line-height:1.04">{relief(a.texte)}</p>'
        return 1080, 1350, page(1080, 1350, c, img, 0.16), 760
    if a.type in ('couverture', 'story'):
        top = 560
        c = annee(a.annee, 'left:-24px;top:270px;font-size:580px')
        if a.type == 'story':
            c += f'<p style="left:72px;top:250px;font-weight:900;font-size:40px;line-height:1;text-transform:uppercase;color:{CLAIR}">Nouvelle vidéo</p>'
        c += f'<p style="left:72px;top:{top-150}px;font-weight:900;font-size:36px;line-height:1;text-transform:uppercase;color:{GREGE}">{e(typo(a.lieu_date))}</p>'
        c += cadre(img, top) if img else ''
        c += sym(60, CLAIR, f'left:72px;top:{top+28}px')
        c += f'<p id="fit" style="left:72px;right:72px;top:{top+760}px;font-weight:900;font-size:120px;line-height:.9;text-transform:uppercase;letter-spacing:.01em">{e(typo(a.titre))}</p>'
        if a.type == 'story':
            c += f'<p style="left:72px;top:1600px;font-weight:700;font-size:34px;line-height:1.2;color:{GREGE2}">Progrès &amp; Société, sur YouTube</p>'
        return 1080, 1920, page(1080, 1920, c, img, 0.2), 230
    if a.type == 'une':
        c = sym(150, CLAIR, 'left:440px;top:700px')
        c += f'<p style="left:0;right:0;top:900px;text-align:center;font-weight:900;font-size:110px;line-height:1;text-transform:uppercase">{e(a.mot)}</p>'
        return 1080, 1920, page(1080, 1920, c), None
    if a.type == 'profil':
        return 1080, 1080, page(1080, 1080, sym(510, CLAIR, 'left:200px;top:285px')), None
ap = argparse.ArgumentParser()
ap.add_argument('type', choices=['citation', 'couverture', 'story', 'une', 'profil'])
for o in ['texte', 'auteur', 'lieu-date', 'annee', 'titre', 'image', 'mot', 'sortie']: ap.add_argument('--'+o, default='')
a = ap.parse_args()
w, h, doc, maxh = build(a)
tmp = os.path.join(ICI, '_rendu.html'); open(tmp, 'w').write(doc)
with sync_playwright() as p:
    b = p.chromium.launch(args=['--allow-file-access-from-files']); pg = b.new_page(viewport={'width': w, 'height': h})
    pg.goto('file://'+tmp); pg.wait_for_timeout(500)
    if maxh:  # le texte principal rétrécit jusqu'à tenir dans sa zone
        pg.evaluate(f"""()=>{{const f=document.getElementById('fit');let s=parseFloat(getComputedStyle(f).fontSize);
        while(f.getBoundingClientRect().height>{maxh} && s>30){{s-=2;f.style.fontSize=s+'px'}}}}""")
    pg.screenshot(path=a.sortie or f'{a.type}.png', clip={'x': 0, 'y': 0, 'width': w, 'height': h}); b.close()
os.remove(tmp); print(a.sortie or f'{a.type}.png')

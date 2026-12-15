"""Éphémérides Progrès & Société : un post Instagram (1080 × 1350) par jour, « ce jour-là ».
Usage :
  python3 ephemeride.py --categorie institutions --date "15 décembre" --annee 1840 \
      --lieu "Paris" --titre "Le roi ramène *l'Empereur*" \
      --image invalides.jpg --credit "Anonyme, musée Carnavalet. Wikimedia Commons, domaine public" \
      --sortie 2026-12-15.png
  --planche : rend la même date dans toutes les catégories, pour comparer.
Le fond de couleur change selon la catégorie ; textes, grammaire et logo restent ceux de la DA."""
import argparse, os, re, datetime, html as H
from playwright.sync_api import sync_playwright
ICI = os.path.dirname(os.path.abspath(__file__)); POL = os.path.join(ICI, 'polices')
CLAIR, GREGE, GREGE2 = '#F5F1EC', '#E3D6CB', '#C9A994'
# catégorie : (étiquette, fond, décor de l'année)
CATS = {
    'institutions': ('Pouvoirs et régimes', '#4A2A1E', '#5E3A2C'),   # brun de la marque
    'luttes':       ('Luttes sociales',     '#561A1C', '#6E2729'),   # sang-de-bœuf
    'elections':    ('Élections',           '#1D2836', '#2B3A4E'),   # bleu encre
    'guerres':      ('Guerre et Résistance','#2A3024', '#3A4232'),   # vert-de-gris
    'droits':       ('Droits et libertés',  '#3A2232', '#4F3045'),   # prune
    'monde':        ('Le monde',            '#173236', '#234549'),   # pétrole
}
def e(s): return H.escape(s or '', quote=False)
def typo(s):
    s = s.replace("'", '’'); s = re.sub(r'\s*([!?:;»])', '\u00a0\\1', s); s = re.sub(r'«\s*', '«\u00a0', s)
    return re.sub(r'(\d) (\d{3})', '\\1\u00a0\\2', s)
def relief(s): return re.sub(r'\*(.+?)\*', lambda m: f'<span class="r">{m.group(1)}</span>', e(typo(s)))
def sym(h, col, extra):
    w = h*4/3; s = 0.075*h; inner = h-2*s
    return (f'<div style="position:absolute;{extra};width:{w:.1f}px;height:{h}px;box-sizing:border-box;border:{s:.1f}px solid {col};'
            f'border-radius:{0.2*h:.1f}px/{0.24*h:.1f}px;overflow:hidden"><span style="position:absolute;left:0;right:0;top:{-0.0605*inner:.1f}px;'
            f'text-align:center;font:900 {1.4634*inner:.1f}px/1 BS;color:{col}">&amp;</span></div>')
POLICES = {  # police du titre : (famille CSS, graisse, style, capitales, interligne, corps de base)
    'stencil': ("BSS", 900, 'normal', True, .86, 200),
    'gloock':  ("Gloock", 400, 'normal', False, .96, 190),
    'bodoni':  ("Bodoni", 900, 'italic', False, .92, 190),
    'bs':      ("BS", 900, 'normal', True, .86, 200),
}
def doc(a, cat, police):
    etiq, fond, deco = CATS[cat]; img = os.path.abspath(a.image)
    fam, gr, st, caps, lh, corps = POLICES[police]
    ref = int(a.publication[:4]) if a.publication else datetime.date.today().year
    ilya = a.ilya or (ref - int(a.annee))
    c = f'<div style="position:absolute;left:0;top:0;width:1080px;height:720px;background:url(\'file://{img}\') {a.pos}/cover"></div>'
    c += sym(52, CLAIR, 'left:48px;top:44px')
    c += (f'<p id="dt" style="left:72px;top:768px;font-weight:900;font-size:40px;line-height:1;text-transform:uppercase;color:{GREGE}">'
          f'{e(typo(a.date))} {e(typo(a.annee_affiche or a.annee))}<span style="font-weight:700;text-transform:none;color:{GREGE2}">, il y a {ilya}\u00a0ans</span></p>')
    tt = 'uppercase' if caps else 'none'
    c += (f'<div id="fit" style="position:absolute;left:{80 if st=='italic' else 66}px;right:50px;top:830px">'
          f'<p style="position:static;font-family:{fam};font-weight:{gr};font-style:{st};font-size:{corps}px;line-height:{lh};text-transform:{tt};letter-spacing:{".01em" if caps else "-.01em"}">{relief(a.titre)}</p>'
          f'<p style="position:static;margin:22px 0 0 {72-(80 if st=='italic' else 66)}px;font-weight:700;font-size:30px;line-height:1.2;color:{GREGE}">{e(typo(a.texte))}</p></div>')
    c += (f'<p style="left:72px;right:72px;bottom:40px;font-weight:700;font-size:21px;line-height:1.2;color:{GREGE2}">'
          f'<span style="color:{GREGE};font-weight:900;text-transform:uppercase">{e(etiq)}</span>&#8195;{e(typo(a.credit))}</p>')
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:BS;src:url('file://{POL}/BigShoulders-Black.ttf');font-weight:900}}
@font-face{{font-family:BS;src:url('file://{POL}/BigShoulders-Bold.ttf');font-weight:700}}
@font-face{{font-family:BSS;src:url('file://{POL}/BigShouldersStencil[opsz,wght].ttf');font-weight:100 900}}
@font-face{{font-family:Gloock;src:url('file://{POL}/Gloock-Regular.ttf')}}
@font-face{{font-family:Bodoni;src:url('file://{POL}/BodoniModa-Italic[opsz,wght].ttf');font-weight:400 900;font-style:italic}}
html,body{{margin:0}} p{{margin:0;position:absolute}} .r{{font-size:1.0em}}
</style></head><body><div style="position:relative;width:1080px;height:1350px;overflow:hidden;background:{fond};font-family:BS;color:{CLAIR}">{c}</div></body></html>'''
ap = argparse.ArgumentParser()
ap.add_argument('--pos', default='center')
ap.add_argument('--publication', default='', help='date de publication AAAA-MM-JJ, pour calculer « il y a N ans »')
ap.add_argument('--ilya', default='')
ap.add_argument('--annee-affiche', dest='annee_affiche', default='')
for o in ['categorie', 'date', 'annee', 'lieu', 'titre', 'texte', 'image', 'credit', 'sortie']: ap.add_argument('--'+o, default='')
ap.add_argument('--planche', action='store_true')
ap.add_argument('--police', default='stencil', choices=list(POLICES))
a = ap.parse_args()
cats = list(CATS) if a.planche else [a.categorie]
with sync_playwright() as p:
    b = p.chromium.launch(args=['--allow-file-access-from-files']); pg = b.new_page(viewport={'width': 1080, 'height': 1350})
    for cat in cats:
        tmp = os.path.join(ICI, '_eph.html'); open(tmp, 'w').write(doc(a, cat, a.police))
        pg.goto('file://'+tmp); pg.wait_for_timeout(400)
        pg.evaluate("""()=>{const f=document.getElementById('fit');const t=f.querySelector('p');let s=parseFloat(getComputedStyle(t).fontSize);
            while(f.getBoundingClientRect().bottom>1262 && s>60){s-=2;t.style.fontSize=s+'px'}
            const g=(1262-f.getBoundingClientRect().bottom)/2;f.style.top=(830+g)+'px';document.getElementById('dt').style.top=(768+g)+'px'}""")
        out = a.sortie if not a.planche else a.sortie.replace('.png', f'-{cat}.png')
        pg.screenshot(path=out); print(out)
    b.close(); os.remove(tmp)

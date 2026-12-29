# Reels du compte Canon (Roussel, archives, porte-paroles)

**Depuis le 29 décembre 2026, un seul outil : `reel.py`** (mode d'emploi en tête du fichier), et un seul fichier `serie.json` par émission.

- `reel.py soustitres x.json3 texte.txt` : sous-titres YouTube en texte compact, pour choisir les extraits.
- `reel.py mots serie.json` : transcription précise (large-v3-turbo) des seuls passages retenus.
- `reel.py monter serie.json [id]` : montage et contrôle automatique (`OK` ou `À REVOIR` avec les instants fautifs).
- `reel.py planches serie.json ctl.jpg` : planches de contrôle, 3 reels par image.

Modèle : `exemple-serie.json`. Journal des publications : `journal-horaires.md`.
Dépendances : ffmpeg, Pillow, opencv-python-headless, faster-whisper ; `yunet.onnx` (détection de visages, OpenCV Zoo) et `polices/` fournis.

Anciens outils, gardés pour rejouer les anciens `plan.json` : `monter.py`, `ajuster.py`, `plans.py`, `mots.py`, `controle.py`, `haar.xml`.

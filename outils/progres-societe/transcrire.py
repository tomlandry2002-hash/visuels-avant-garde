"""Transcription mot à mot (faster-whisper, modèle medium).
Usage : python3 transcrire.py source.mp4 transcription.jsonl ["noms propres, contexte"]
Une ligne JSON par segment : s, e, t, w = [[début, fin, mot], ...]."""
import sys, json, subprocess, numpy as np
from faster_whisper import WhisperModel
src, out = sys.argv[1], sys.argv[2]
prompt = sys.argv[3] if len(sys.argv) > 3 else None
raw = subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-i",src,"-vn","-f","f32le","-ac","1","-ar","16000","-"],capture_output=True).stdout
audio = np.frombuffer(raw, np.float32)  # on passe un tableau : av.open(fichier) plante avec cette version de PyAV
m = WhisperModel("medium", device="cpu", compute_type="int8", cpu_threads=2)
segs, _ = m.transcribe(audio, language="fr", word_timestamps=True, beam_size=5, initial_prompt=prompt)
with open(out, "w") as f:
    for s in segs:
        f.write(json.dumps({"s":s.start,"e":s.end,"t":s.text,"w":[[w.start,w.end,w.word] for w in s.words]},ensure_ascii=False)+"\n")
        print(f"{int(s.start//60)}:{s.start%60:05.2f} {s.text.strip()}", flush=True)

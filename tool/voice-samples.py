#!/usr/bin/env python3
"""Short Arabic samples of the khutbah opening in several Gemini TTS voices (same style, madd, speed, echo).
Usage: ./voice-samples.py [--voices Orus,Fenrir,...] [--send]   -> out/samples/<voice>.mp3"""
import argparse, importlib.machinery, importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ld = importlib.machinery.SourceFileLoader("kt", os.path.join(HERE, "khutbah-translate"))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("kt", ld)); ld.exec_module(k)
ap = argparse.ArgumentParser()
ap.add_argument("--voices", default="Orus,Fenrir,Iapetus,Algieba,Alnilam,Rasalgethi,Schedar,Sadaltager")
ap.add_argument("--speed", type=float, default=1.2)
ap.add_argument("--send", action="store_true", help="send each sample as a voice note, after a text with its name")
a = ap.parse_args()
rel, tag, _, _ = k.latest_khutbah()
txt, pdft = k.fetch_doc(rel, tag)
_, blocks = k.parse(txt, k.citations(pdft))
chunk = k.split_chunks([b for b in blocks if b[0] == "text"][0][1])[0]
out = os.path.join(k.OUT, "samples"); os.makedirs(out, exist_ok=True)
k.SPEED = a.speed
wk = os.environ.get("WAHA_API_KEY", "")
for i, v in enumerate([x.strip() for x in a.voices.split(",") if x.strip()], 1):
    k.VOICE = v; k.AR_FIRST[0] = True
    wav = os.path.join(out, v + ".wav"); mp3 = os.path.join(out, v + ".mp3")
    k.tts(chunk, "ar", wav)
    k.ff("-i", wav, "-q:a", "3", "-ar", "24000", "-ac", "1", mp3); os.remove(wav)
    k.add_echo(mp3, 1.0, fresh=True); os.remove(mp3[:-4] + "-noecho.mp3")
    k.log("sample %d: %s" % (i, mp3))
    if a.send:
        k.http("http://127.0.0.1:3000/api/sendText",
               json.dumps({"session": "default", "chatId": k.WA_CHAT, "text": "عينة صوت %d: %s" % (i, v)}).encode(),
               {"Content-Type": "application/json", "X-Api-Key": wk})
        k.send_voice(mp3)
k.log("est. cost $%.3f" % k.cost())

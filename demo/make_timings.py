#!/usr/bin/python3 -I
"""Sentence timings for an EXISTING khutbah mp3 (no API calls, no new audio).

Rebuilds the same block/chunk sequence khutbah-translate used, from its cache only:
cached TTS chunk wavs give exact chunk start/end; sentence boundaries inside a chunk
are estimated from text length and snapped to the nearest pause (ffmpeg silencedetect).

  ./make_timings.py --date 08-07-1448 --lang ar --voice Charon --uncited-verse 16:90
  ./make_timings.py --date 08-07-1448 --lang ur --voice Charon
Writes site/data/<date>-<lang>.json and copies the mp3 to site/audio/.
"""
import argparse, glob, importlib.machinery, importlib.util, json, os, re, shutil, subprocess, sys

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tool", "khutbah-translate")
HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("kt", TOOL)
spec = importlib.util.spec_from_loader("kt", loader)
kt = importlib.util.module_from_spec(spec); loader.exec_module(kt)


def _no_net(*a, **k):
    raise RuntimeError("make_timings: missing from cache (would need the network/API; refusing)")
kt.http = _no_net; kt.gemini = _no_net


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                capture_output=True, text=True).stdout.strip())


def pauses(wav, speed):
    r = subprocess.run(["ffmpeg", "-i", wav, "-af", "silencedetect=noise=-35dB:d=0.18", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r)]
    return [((a + b) / 2 / speed, (b - a) / speed) for a, b in zip(st, en)]


SENT = re.compile(r"(?<=[.!?؟۔।…:؛])\s+")


def _long(s, limit=170):
    """split a long sentence at commas into pieces of roughly 60..limit chars"""
    if len(s) <= limit:
        return [s]
    parts = re.split(r"(?<=[،,])\s+", s); out = [""]
    for x in parts:
        if out[-1] and len(out[-1]) + len(x) > limit and len(out[-1]) >= 60:
            out.append(x)
        else:
            out[-1] = (out[-1] + " " + x).strip()
    if len(out) > 1 and len(out[-1]) < 40:
        last = out.pop(); out[-1] += " " + last
    return out


def sentences(chunk):
    out = []
    for s in SENT.split(chunk):
        s = s.strip()
        if not s:
            continue
        if out and len(s) < 25:      # too short to be its own highlight
            out[-1] += " " + s
        else:
            out.append(s)
    return [x for s in out for x in _long(s)]


def tts_cache(text, lang, prompt_first):
    key = kt.TTS_MODEL + kt.VOICE + text
    if lang == "ar":
        t = kt.ar_madd(text)
        key = kt.TTS_MODEL + kt.VOICE + kt.AR_STYLE % (kt.AR_OPENING if prompt_first else kt.AR_MIDDLE) + t
    import hashlib
    return os.path.join(kt.CACHE, "tts-%s-%s.wav" % (lang, hashlib.sha1(key.encode()).hexdigest()[:16]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True); ap.add_argument("--lang", required=True)
    ap.add_argument("--voice", default=kt.VOICE); ap.add_argument("--model", default="flash")
    ap.add_argument("--speed", type=float); ap.add_argument("--uncited-verse"); ap.add_argument("--verse-map")
    ap.add_argument("--stop-after"); ap.add_argument("--mp3")
    ap.add_argument("--excerpt", action="store_true", help="mark as a partial recording")
    a = ap.parse_args()
    kt.VOICE = a.voice; kt.TTS_MODEL = kt.TTS_MODELS[a.model]
    lang = a.lang; speed = a.speed or (1.2 if lang == "ar" else 1.0)
    mp3 = a.mp3 or os.path.join(kt.OUT, "khutbah-%s-%s.mp3" % (a.date, lang))
    wd = os.path.join(kt.CACHE, "khutbah-" + a.date)
    txt = open(os.path.join(wd, a.date + ".txt"), encoding="utf-8-sig").read()
    pdft = subprocess.run(["pdftotext", "-layout", os.path.join(wd, a.date + ".pdf"), "-"], capture_output=True).stdout.decode("utf-8", "replace")
    kt.log = lambda *x: None
    title, blocks = kt.parse(txt, kt.citations(pdft), a.stop_after, False)
    if a.uncited_verse:
        us, ua = map(int, a.uncited_verse.split(":"))
        blocks = [(("verse", us, ua, ua, b[4]) if b[0] == "verse" and not b[1] else b) for b in blocks]
    if a.verse_map:
        blocks = kt.apply_verse_map(blocks, a.verse_map)

    t = 0.0; segs = []; para = 0; first = [True]

    def chunk_segs(ch, kind):
        nonlocal t
        p = tts_cache(ch, lang, first[0]); first[0] = False
        if not os.path.exists(p):
            sys.exit("not in cache (voice/model/speed wrong?): %s..." % ch[:40])
        d = dur(p) / speed
        ss = sentences(ch)
        if len(ss) > 1:
            ps = [x for x in pauses(p, speed) if 0.3 < x[0] < d - 0.3]
            total = sum(len(s) for s in ss); acc = 0; bounds = []
            for s in ss[:-1]:
                acc += len(s); est = d * acc / total
                cand = [x for x in ps if abs(x[0] - est) < max(2.5, d * 0.12) and (not bounds or x[0] > bounds[-1] + 0.5)]
                bounds.append(min(cand, key=lambda x: abs(x[0] - est) - 0.6 * x[1])[0] if cand else est)
            edges = [0.0] + bounds + [d]
        else:
            edges = [0.0, d]
        for i, s in enumerate(ss):
            segs.append({"t0": round(t + edges[i], 2), "t1": round(t + edges[i + 1], 2), "text": re.sub(r"\s*\[\d+\]", "", s).lstrip("،,:؛ "), "kind": kind, "p": para})
        t += d

    for b in blocks:
        if b[0] == "break":
            t += 2.5; para += 1; segs.append({"kind": "break", "p": para}); continue
        if b[0] == "text":
            tr = b[1] if lang == "ar" else kt.translate(b[1], lang)
            for ch in kt.split_chunks(tr):
                chunk_segs(ch, "text"); t += 0.5
            t += 0.5; para += 1; continue
        _, sura, a1, a2, ntok = b
        if not sura:
            continue
        t += 0.6; para += 1
        for aa in range(a1, a2 + 1):
            d = dur(kt.alafasy(sura, aa))
            qe = sorted(glob.glob(os.path.join(kt.CACHE, "qe-*-%d-%d.json" % (sura, aa))))
            ar_text = json.load(open(qe[0], encoding="utf-8"))["result"]["arabic_text"] if qe else ""
            segs.append({"t0": round(t, 2), "t1": round(t + d, 2), "text": ar_text or "﴿ … ﴾", "kind": "verse",
                         "ref": "%s %d" % (kt.SURAHS[sura - 1], aa), "p": para})
            t += d + 0.8
            if lang != "ar":
                meaning, _ = kt.quranenc(lang, sura, aa)
                for ch in kt.split_chunks(kt.LANGS[lang][3] + " " + meaning):
                    chunk_segs(ch, "meaning"); t += 0.5
        t += 0.6; para += 1
    real = dur(mp3)
    print("rebuilt %.1f s, mp3 %.1f s, %d segments" % (t, real, len(segs)))
    if abs(real - t) > 3:
        sys.exit("timeline does not match the mp3 (wrong voice/model/speed/options?)")
    k = real / t
    for s in segs:
        if "t0" in s:
            s["t0"] = round(s["t0"] * k, 2); s["t1"] = round(s["t1"] * k, 2)
    name = "%s-%s" % (a.date, lang)
    shutil.copy(mp3, os.path.join(HERE, "site", "audio", name + ".mp3"))
    out = {"date": a.date, "lang": lang, "title": kt.strip_diac(title).strip() if lang != "ar" else title.strip(),
           "audio": "audio/%s.mp3" % name, "duration": round(real, 1), "excerpt": a.excerpt, "segments": segs}
    json.dump(out, open(os.path.join(HERE, "site", "data", name + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("wrote", name)


if __name__ == "__main__":
    main()

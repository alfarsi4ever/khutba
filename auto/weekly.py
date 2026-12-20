#!/usr/bin/env python3
"""Weekly automatic khutbah: ministry site -> ar/en/bn/ur audio (Algieba) -> alfarsi4ever.com/khutbah -> WhatsApp.
Run by systemd khutbah-weekly.timer (every 20 min + 12:02 Muscat). Safe to run any time: it does nothing when there is
nothing new, and continues an unfinished khutbah from the tool's cache.
  ./weekly.py            normal run
  ./weekly.py --check    only fetch the ministry page and show what would be done (no audio, no publish, no WhatsApp)
State: state.json here. Log: weekly.log here; tool output per language in logs/. Docs: docs/SYSTEM.md"""
import argparse, datetime, fcntl, importlib.machinery, importlib.util, io, contextlib, json, os, subprocess, sys, time, traceback, urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL_DIR = os.path.join(HERE, "..", "tool")
DEMO = os.path.join(HERE, "..", "demo")
STATE = os.path.join(HERE, "state.json")
LOG = os.path.join(HERE, "weekly.log")
LANG_ORDER = ["ar", "en", "bn", "ur"]
VOICE = "Algieba"
SITE = os.environ.get("KHUTBAH_SITE_URL", "https://alfarsi4ever.com/khutbah/")   # where demo/publish.py publishes
WA_CHAT = os.environ.get("WA_CHAT_ID", "")   # WhatsApp notices (optional): WAHA_API_KEY + WA_CHAT_ID
MUSCAT = ZoneInfo("Asia/Muscat")
MAX_FAILS = 3          # non-quota failures per khutbah before giving up (WhatsApp sent then)
FETCH_ALERT = 18       # consecutive ministry-site fetch failures (~6 h) before a WhatsApp

sys.path.insert(0, HERE)
import verse_align as va

ld = importlib.machinery.SourceFileLoader("kt", os.path.join(TOOL_DIR, "khutbah-translate"))
kt = importlib.util.module_from_spec(importlib.util.spec_from_loader("kt", ld)); ld.exec_module(kt)


def log(*a):
    line = "%s  %s" % (datetime.datetime.now(MUSCAT).strftime("%Y-%m-%d %H:%M:%S"), " ".join(str(x) for x in a))
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    # first run: everything already on the site counts as done
    done = []
    try:
        done = [k["date"] for k in json.load(open(os.path.join(DEMO, "site/data/index.json")))["khutbahs"]]
    except Exception:
        pass
    return {"done": done, "jobs": {}, "quota_wait_until": 0, "fetch_fails": 0}


def save_state(st):
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


def hijri_key(tag):
    d, m, y = map(int, tag.split("-"))
    return (y, m, d)


def next_reset():
    """12:02 Muscat after now (Gemini daily quota resets at midnight Pacific = 12:00 Muscat)."""
    now = datetime.datetime.now(MUSCAT)
    t = now.replace(hour=12, minute=2, second=0, microsecond=0)
    if t <= now:
        t += datetime.timedelta(days=1)
    return t.timestamp()


def whatsapp(text):
    key = os.environ.get("WAHA_API_KEY", "")
    if not (key and WA_CHAT):
        log("WhatsApp not configured, message only logged:", text.split("\n")[0]); return
    body = json.dumps({"session": "default", "chatId": WA_CHAT, "text": text}).encode()
    try:
        kt.http("http://127.0.0.1:3000/api/sendText", body, {"Content-Type": "application/json", "X-Api-Key": key}, retries=3)
        log("WhatsApp sent:", text.split("\n")[0])
    except Exception as e:
        log("WhatsApp FAILED:", e)


def run(cmd, logfile, cwd):
    with open(logfile, "a") as f:
        f.write("\n===== %s  %s\n" % (datetime.datetime.now(MUSCAT).isoformat(timespec="seconds"), " ".join(cmd)))
        f.flush()
        r = subprocess.run(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT)
    tail = open(logfile, encoding="utf-8", errors="replace").read()[-3000:]
    return r.returncode, tail


def plan(tag, rel):
    """Fetch + parse + verse alignment -> (title, verse_map, notes, sure)."""
    with contextlib.redirect_stdout(io.StringIO()):
        txt, pdft = kt.fetch_doc(rel, tag)
        cites = kt.citations(pdft)
        title, blocks = kt.parse(txt, cites)
    m, notes, sure = va.align(kt, blocks, cites)
    if m is None:
        raise RuntimeError("verse alignment failed: " + "; ".join(notes))
    return kt.strip_diac(title), va.map_spec(m), notes, sure, len(m)


def live_check(tag):
    """The published site lists the khutbah with all 4 languages and serves each audio with byte ranges."""
    idx = json.load(urllib.request.urlopen(urllib.request.Request(SITE + "data/index.json?t=%d" % time.time(),
                                                                  headers=dict(kt.UA, **{"Cache-Control": "no-cache"})), timeout=60))
    k = next((x for x in idx["khutbahs"] if x["date"] == tag), None)
    if not k:
        return "khutbah not in the live index"
    missing = [l for l in LANG_ORDER if l not in k["langs"]]
    if missing:
        return "missing languages on the site: " + ",".join(missing)
    for l in LANG_ORDER:
        r = urllib.request.urlopen(urllib.request.Request(SITE + k["langs"][l]["audio"], headers=dict(kt.UA, Range="bytes=0-99")), timeout=60)
        if r.status != 206:
            return "audio %s answered %s instead of 206" % (l, r.status)
        json.load(urllib.request.urlopen(urllib.request.Request(SITE + k["langs"][l]["data"], headers=kt.UA), timeout=60))
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only fetch and show the plan")
    a = ap.parse_args()
    lockf = open(os.path.join(HERE, ".lock"), "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("another run is active"); return
    st = load_state()
    if not a.check and st.get("quota_wait_until", 0) > time.time():
        return   # quota exhausted earlier: wait for the reset quietly

    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rel, tag, _, _ = kt.latest_khutbah()
        st["fetch_fails"] = 0
    except BaseException as e:   # latest_khutbah uses sys.exit when no link is found
        st["fetch_fails"] = st.get("fetch_fails", 0) + 1
        log("ministry site fetch failed (%d in a row): %s" % (st["fetch_fails"], e))
        if not a.check:
            if st["fetch_fails"] == FETCH_ALERT:
                whatsapp("⚠️ خطبة الجمعة التلقائية: تعذّر قراءة موقع وزارة الأوقاف منذ نحو 6 ساعات.\n%s\nالسجل: %s" % (e, LOG))
            save_state(st)
        return

    if a.check:
        title, vmap, notes, sure, nv = plan(tag, rel)
        print("ministry newest khutbah:", tag, "|", title)
        print("already done:", tag in st["done"], "| done list:", st["done"])
        print("verses: %d, map: %s (%s)" % (nv, vmap, "sure" if sure else "UNSURE: uncertain verses left out"))
        for n in notes: print("  note:", n)
        print("job state:", st["jobs"].get(tag))
        return

    if tag in st["done"]:
        save_state(st); return
    if st["done"] and hijri_key(tag) < max(hijri_key(t) for t in st["done"]):
        return   # older than what we have: ignore
    job = st["jobs"].setdefault(tag, {"langs_done": [], "fails": 0, "gave_up": False})
    if job.get("gave_up"):
        return

    try:
        if "map" not in job:
            log("NEW khutbah on the ministry site:", tag)
            title, vmap, notes, sure, nv = plan(tag, rel)
            job.update(title=title, map=vmap, notes=notes, sure=sure, started=time.time())
            log("  title:", title, "| verse map:", vmap, "| sure" if sure else "| UNSURE")
            for n in notes: log("  note:", n)
            save_state(st)
        os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
        for lang in LANG_ORDER:
            if lang in job["langs_done"]:
                continue
            lf = os.path.join(HERE, "logs", "%s-%s.log" % (tag, lang))
            log("  making %s ..." % lang)
            cmd = ["./khutbah-translate", "--langs", lang, "--date", tag, "--verse-map", job["map"], "--tts-voice", VOICE]
            if lang == "ar":
                cmd.append("--echo")       # as the live Arabic: echo level 1, speed 1.2 (tool default for ar)
            rc, tail = run(cmd, lf, TOOL_DIR)
            if rc != 0:
                if "HTTP 429" in tail or "exceeded your current quota" in tail:
                    st["quota_wait_until"] = next_reset()
                    log("  Gemini quota used up during %s; continuing after %s" % (
                        lang, datetime.datetime.fromtimestamp(st["quota_wait_until"], MUSCAT).strftime("%Y-%m-%d %H:%M")))
                    save_state(st); return
                raise RuntimeError("khutbah-translate %s failed (exit %d); log %s\n%s" % (lang, rc, lf, tail[-600:]))
            # timings with the SAME options, then rebuild + publish
            for cmd2 in (["./make_timings.py", "--date", tag, "--lang", lang, "--voice", VOICE, "--verse-map", job["map"]],
                         ["./build_site.py", "--url", SITE],
                         ["python3", "-I", "publish.py"]):
                rc, tail = run(cmd2, lf, DEMO)
                if rc != 0:
                    raise RuntimeError("%s failed for %s (exit %d); log %s\n%s" % (cmd2[0], lang, rc, lf, tail[-600:]))
            job["langs_done"].append(lang); job["fails"] = 0
            log("  %s published" % lang)
            save_state(st)
        err = live_check(tag)
        if err:
            raise RuntimeError("live check: " + err)
        st["done"].append(tag); job["finished"] = time.time()
        save_state(st)
        log("DONE", tag, "all 4 languages live")
        extra = ""
        left = [n for n in job.get("notes", []) if "left out" in n]
        if left:
            extra = "\nملاحظة: %d من الآيات بلا حاشية مؤكدة فتُركت تلاوتها ومعناها (النص مكتمل)." % sum(1 for n in left if n.startswith("verse"))
        whatsapp("✅ خطبة الجمعة الجديدة جاهزة على الموقع:\n«%s» (%s)\nالعربية · English · বাংলা · اردو\n%s#%s/ar%s"
                 % (job.get("title", ""), tag, SITE, tag, extra))
    except Exception as e:
        job["fails"] = job.get("fails", 0) + 1
        log("  FAILED (%d/%d): %s" % (job["fails"], MAX_FAILS, str(e).split("\n")[0]))
        log(traceback.format_exc().strip().replace("\n", " | ")[-800:])
        if job["fails"] >= MAX_FAILS:
            job["gave_up"] = True
            whatsapp("⚠️ تعذّر تجهيز خطبة الجمعة %s تلقائيًا بعد %d محاولات.\nاللغات الجاهزة: %s\nالخطأ: %s\nالسجل: %s"
                     % (tag, MAX_FAILS, ", ".join(job["langs_done"]) or "لا شيء", str(e).split("\n")[0][:300], LOG))
        save_state(st)


if __name__ == "__main__":
    main()

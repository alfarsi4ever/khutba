#!/usr/bin/python3 -I
"""Rebuild site/data/index.json (list of khutbahs and their languages) and site/qr.svg.
  ./build_site.py --url https://alfarsi4ever.com/khutbah/
Every site/data/<date>-<lang>.json made by make_timings.py is listed; a khutbah's title comes
from its Arabic file (or any file). Languages with no file show as «قريبًا»."""
import argparse, glob, json, os, re, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "site")
MONTHS = "محرم صفر ربيع_الأول ربيع_الآخر جمادى_الأولى جمادى_الآخرة رجب شعبان رمضان شوال ذو_القعدة ذو_الحجة".split()

ap = argparse.ArgumentParser(); ap.add_argument("--url", default="https://alfarsi4ever.com/khutbah/")
ap.add_argument("--max", type=int, default=3, help="newest N khutbahs (default 3)")
a = ap.parse_args()
ks = {}
for f in sorted(glob.glob(os.path.join(SITE, "data", "*-*.json"))):
    if os.path.basename(f) == "index.json":
        continue
    d = json.load(open(f, encoding="utf-8"))
    k = ks.setdefault(d["date"], {"date": d["date"], "title": "", "langs": {}})
    if d["lang"] == "ar" or not k["title"]:
        k["title"] = d["title"]
    k["langs"][d["lang"]] = {"data": "data/" + os.path.basename(f), "audio": d["audio"],
                             "duration": d["duration"], "excerpt": d.get("excerpt", False)}
for k in ks.values():
    dd, mm, yy = map(int, k["date"].split("-"))
    k["hijri"] = "%d %s %dهـ" % (dd, MONTHS[mm - 1].replace("_", " "), yy)
order = sorted(ks.values(), key=lambda k: tuple(reversed([int(x) for x in k["date"].split("-")])), reverse=True)[: a.max]
json.dump({"url": a.url, "khutbahs": order}, open(os.path.join(SITE, "data", "index.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
svg = subprocess.run(["qrencode", "-t", "SVG", "-m", "1", "-l", "M", "-o", "-", a.url], capture_output=True, check=True).stdout.decode()
open(os.path.join(SITE, "qr.svg"), "w").write(svg)
print("%d khutbah(s): %s" % (len(order), ", ".join("%s [%s]" % (k["date"], ",".join(k["langs"])) for k in order)))
print("QR ->", a.url)

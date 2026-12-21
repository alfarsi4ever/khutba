# Friday khutbah service: the whole picture (alfarsi4ever.com/khutbah)

The main reference for anyone (human or AI) working on this. Written 2026-12-20 (public edition, generated from the live server's notes).
**No secrets are in this repo.** Keys come from environment variables (see README): `GEMINI_API_KEY`;
optional `WAHA_API_KEY` + `WA_CHAT_ID` (WhatsApp notices); `CF_ACCOUNT_ID`, `CF_ZONE_ID`, `CF_API_TOKEN` (publishing).

**Paths:** this document describes the reference server. In this repo:
`/opt/khutbah-translate` = `tool/`, `/opt/khutbah-demo` = `demo/`, `/opt/khutbah-auto` = `auto/` (plus example systemd units in `auto/systemd/`).
Audio, caches and logs are not in the repo: generate them with the tool.

Server time zone is CET (UTC+1). Muscat is UTC+4. Times below are Muscat unless marked otherwise.

---------------------------------------------------------------------------------------------------------------------

## 1. What it does

Every week the Omani Ministry of Awqaf publishes the Arabic text of the Friday khutbah, usually on Tuesday or Wednesday.
This service turns it into spoken audio in **Arabic, English, Bengali and Urdu**.
- All four languages use the Gemini TTS voice **Algieba** (flash model).
- Every Quran verse is **recited by Alafasy**, then, in the translated languages, its **meaning** is read from QuranEnc.

It publishes everything at **https://alfarsi4ever.com/khutbah/**. The page has:
- a khutbah list and language buttons;
- audio with **sentence-by-sentence highlighting**;
- tap a sentence to jump to it;
- a **speed slider (1x to 2x)** that never speeds up Quran recitation;
- a QR code.

Since 2026-12-20 this runs **automatically every week** (section 5), and the owner gets a WhatsApp when a new khutbah is live.

## 2. Architecture and data flow

```
mara.gov.om/jumaa/  ── newest DD-MM-YYYY.doc + .pdf (Hijri date)
        │  khutbah-translate: latest_khutbah(), fetch_doc()  (soffice .doc->txt, pdftotext for the footnotes)
        ▼
parse(): text blocks + Quran "glyph runs" (verses are written in a Quran glyph font, so the verse text itself
         is NOT readable; only the number of glyph words is known) + "----" breaks (between the two khutbah parts)
        │  citations(): footnotes like "(1) البقرة: 48" -> (sura, ayah)
        │  verse map: which footnote belongs to which glyph run (see 4)
        ▼
for each language:
   text  ─ ar: spoken as written (madd fixes, delivery-style prompt, speed 1.2, then echo)
         ─ en/bn/ur: translated by Gemini text model (gemini-3.5-flash), then spoken
   verse ─ Alafasy recitation mp3 from everyayah.com (always 1x)
         ─ en/bn/ur: + "Meaning:" + QuranEnc translation, spoken by TTS (never translated by the model)
   TTS   ─ Gemini gemini-2.5-flash-preview-tts, voice Algieba, chunks ≤ 650 chars, loudness-normalised, fixed silences
        ▼
out/khutbah-<date>-<lang>.mp3
        │  /opt/khutbah-demo/make_timings.py  (reads ONLY the cache, no network) -> site/data/<date>-<lang>.json + site/audio/
        │  build_site.py -> site/data/index.json (newest 3 khutbahs) + qr.svg
        │  publish.py -> Cloudflare Worker `khutbah` (static assets)
        ▼
alfarsi4ever.com/khutbah/
```

### Pieces in detail
- **Ministry fetch.** The source is `https://www.mara.gov.om/jumaa/`. The newest `images/jumaaYYYY/DD-MM-YYYY.doc` is chosen by Hijri date; its `.pdf` twin is used for the footnotes. The site publishes Arabic only (checked 2026-12); the tool logs a "Site check" line if that ever changes. The tag (e.g. `08-07-1448`) is the Hijri date of that Friday.
- **Translation.** Gemini text model `gemini-3.5-flash` (env `KHUTBAH_TEXT_MODEL` overrides it). This is machine translation, so it is a listening aid, not a ruling. Cached as `cache/tr-<lang>-<hash>.txt`.
- **TTS.**
  - Model: `gemini-2.5-flash-preview-tts` (`--model pro` = 2.5 pro TTS, not used: Ahmed prefers waiting for the flash quota).
  - Voice: **Algieba**, chosen by Ahmed 2026-12-18 (2nd choice Charon); he approved the en/bn/ur samples in `out/samples/Algieba-*.mp3`.
  - Cache: `cache/tts-<lang>-<sha1(model+voice+text)>.wav`. For ar the key includes the whole style prompt. Re-runs with the same options cost nothing.
  - Arabic only:
    - `ar_madd()` adds the hidden small alif (إلٰه، اللّٰه، هٰذا، ذٰلك، لٰكن، الرحمٰن).
    - The `AR_STYLE` prompt gives the delivery: calm opening, rising at admonition, softer at du'a, slower at verses.
    - `--speed` 1.2 (ffmpeg atempo, TTS only).
    - `--echo` adds a light mosque echo; the dry copy is kept as `*-noecho.mp3`.
  - Other languages: plain sermon prompt, speed 1.0, no echo.
  - Sporadic HTTP 400 "Model tried to generate text" (e.g. a line ending with ":") is retried up to 3 times with a stricter prompt.
- **Quran meanings (QuranEnc API).** Cached as `cache/qe-<translation>-<s>-<a>.json`.
  - en: Saheeh International (`english_saheeh`)
  - bn: Rowwad (`bengali_rwwad`)
  - ur: Junagarhi (`urdu_junagarhi`)
  - The Arabic ayah text shown on the page comes from these files too.
- **Recitation.** Alafasy from everyayah.com, cached as `cache/alafasy-SSSAAA.mp3`. If the khutbah quotes only part of an ayah, the **whole ayah** is recited.
- **Alignment and highlighting** (`make_timings.py`). It rebuilds the exact audio timeline from the cache (the TTS chunk wav lengths ÷ speed, the tool's fixed silences, the Alafasy ayah lengths) and compares it with the mp3: "does not match" means wrong options. Inside a chunk, sentence edges are estimated by text length and snapped to real pauses (ffmpeg silencedetect). Long Arabic sentences are split at commas (~170 chars). Output: `segments` with `t0/t1/text/kind (text|verse|meaning|break)/p`.
- **Speed slider** (in `site/index.html`). Range 1 to 2 in 0.1 steps, remembered in localStorage (`khutbah-speed`). On every animation frame and every `timeupdate`, if the play position is inside a `kind: "verse"` segment (t0..t1 ± 0.05 s), `playbackRate` is 1 and the note «الآية بسرعتها العادية» is shown; otherwise it is the chosen speed. Highlighting follows `audio.currentTime`, so it stays in sync at any speed. Tested 2026-12-20 in all 4 languages: measured ~2.0x for speech and ~1.0x for verses.

## 3. Paths and scripts

| Path | What |
|---|---|
| `/opt/khutbah-translate/khutbah-translate` | Main tool (Python). `--help` lists every option. |
| `/opt/khutbah-translate/README.md` | Tool notes: options, history of the voice/style/madd/echo changes. |
| `/opt/khutbah-translate/SYSTEM.md` | **This file.** |
| `/opt/khutbah-translate/cache/` (~400 MB) | All cached downloads, translations, TTS wavs, Alafasy, QuranEnc. **Never delete it**: the timings need it, and rebuilding costs quota. |
| `/opt/khutbah-translate/out/` | Finished mp3s (`khutbah-<date>-<lang>.mp3`), WhatsApp .ogg copies, `samples/` (voice samples). |
| `/opt/khutbah-translate/voice-samples.py` | ~40 s Arabic voice samples (`--voices A,B --send`). |
| `/opt/khutbah-translate/*.log` | Logs of manual runs (`full-*.log`). |
| `/opt/khutbah-translate/khutbah-translate.bak-before-*` | Backups before each change (most recent: `-versemap`, `-tts400`). |
| `/opt/khutbah-demo/` | The web page: `make_timings.py`, `build_site.py`, `publish.py`, `README.md`, tests `test_page.js`, `test_speed.js`. |
| `/opt/khutbah-demo/site/` | Exactly what gets published: `index.html`, `qr.svg`, `fonts/` (Amiri), `audio/*.mp3`, `data/*.json`, `data/index.json`. **Everything in here is uploaded**, so never put backups or keys here (backups live one level up: `index.html.bak-before-*`). |
| `/opt/khutbah-auto/` | Automatic weekly job: `weekly.py`, `verse_align.py`, `state.json`, `weekly.log`, `logs/<date>-<lang>.log`. |
| `/etc/systemd/system/khutbah-weekly.{service,timer}` | Schedule (section 5). |
| `/opt/khutbah-github/go/` | Worker `go`: short links (section 7). |
| `/opt/khutbah-github/cards/` | Printable A4 sheet of 10 business cards with QR codes for /k and /g (`render.js`, output `khutbah-cards-A4.pdf`). |

### Manual commands
```
cd /opt/khutbah-translate
./khutbah-translate --dry-run                                  # fetch + parse only: shows verses and footnotes, no API calls
./khutbah-translate --langs ar --date 08-07-1448 --verse-map 2:48,17:36,66:6,4:71,96:14,33:56,16:90 --tts-voice Algieba --echo
./khutbah-translate --langs en,bn,ur --date … --verse-map … --tts-voice Algieba
#   --send --voice  : also send each mp3 as a WhatsApp voice note (WAHA server; WAHA_API_KEY + WA_CHAT_ID)
#   --uncited-verse 16:90 : older, simpler way: give every footnote-less verse this ayah (the weekly job uses --verse-map)
cd /opt/khutbah-demo
./make_timings.py --date 08-07-1448 --lang en --voice Algieba --verse-map …   # SAME options as the mp3 (ar: no --speed needed, 1.2 default)
./build_site.py --url https://alfarsi4ever.com/khutbah/
python3 -I publish.py
# tests (headless Chromium in ~/.cache/ms-playwright, Playwright module from the lawfirmapp build):
NODE_PATH=/opt/lawfirmapp/build/node_modules node test_page.js
SHOTS=/tmp NODE_PATH=/opt/lawfirmapp/build/node_modules node test_speed.js        # add "local" to test site/index.html before publishing
```

## 4. Verse matching (important for correctness)

The footnote list and the glyph runs do not always pair one to one:
- **The closing verse has no footnote.** «عباد الله: إن الله يأمر بالعدل…» is always the last run, 19 glyph words, after «عباد الله:». It is **16:90**.
- **Some quoted verses have no footnote at all** (17-06-1448 has a 31-word verse with none). Pairing in plain order would then recite the wrong ayah for every verse after it.
- **Quotes are often partial**, e.g. 4:19 quoted as 4 words.

`/opt/khutbah-auto/verse_align.py` does this:
1. Adds 16:90 for the closing verse (rule above).
2. Aligns footnotes to runs **in order**. A run may be shorter than its ayah (partial quote) but never longer than ayah words + 3 (+2 tolerance); a near-equal length is preferred. Every footnote must be used.
3. If several best alignments exist, it keeps **only the pairs common to all of them**. The other verses are **left out** (no recitation and no meaning; the spoken text stays complete) and listed in the notes and the WhatsApp message. **A wrong verse is never recited.**

Results on the 6 khutbahs on the ministry site (2026-12-20):
- 4 sure (10-06, 17-06, 01-07, 08-07).
- 03-06 and 24-06 unsure: several short quotes left out.

The result is passed to the tool and to `make_timings.py` as `--verse-map S:A[,S:A-B|-,…]` (one entry per glyph run, `-` = leave out).

## 5. Automatic weekly schedule

- **Timer:** `khutbah-weekly.timer` runs `khutbah-weekly.service` (`python3 -I /opt/khutbah-auto/weekly.py`, oneshot, up to 6 h). It fires every 20 minutes (`*:00/20`) and also at **12:02 Muscat** (`OnCalendar=*-*-* 12:02:00 Asia/Muscat`), right after the Gemini daily quota resets. systemd never starts it twice at once, and a file lock (`.lock`) also guards against manual runs.
- **Each run:**
  1. If `quota_wait_until` (in `state.json`) is in the future, it does nothing.
  2. It reads the ministry page. If the newest khutbah is in `done`, or older than the newest done one, it stops. Light: one page fetch.
  3. **New khutbah:** it downloads the .doc/.pdf, parses, computes the verse map and records title, map and notes in `state.json` → `jobs[<date>]`.
  4. It makes the languages **in order ar → en → bn → ur**, one tool run each, with the same options as the live khutbahs:
     - all: `--tts-voice Algieba --verse-map …`
     - ar adds `--echo` (speed 1.2 is the ar default)
  5. After **each** language: `make_timings.py` → `build_site.py` → `publish.py`. The khutbah appears on the site at once, and languages not made yet show «قريبًا».
  6. When all 4 are done, a **live check** (the live `data/index.json` lists all 4; each audio answers a byte range with 206; each timings JSON loads) adds the date to `done` and sends the WhatsApp «✅ خطبة الجمعة الجديدة جاهزة …» with the link. If verses were left out, the message says so.
- **Quota logic:** the free/Tier-1 key allows ~100 TTS requests a day per model; one language needs ~30-40, so a khutbah needs ~130, more than one day. When the tool fails with HTTP 429 (it first retries 8 times over ~15 min), the job sets `quota_wait_until` to the next **12:02 Muscat** and stops quietly. The 12:02 run continues from the cache: nothing is redone or paid twice, and there is no WhatsApp for this normal case.
  - Published Tuesday → ready Wednesday afternoon at the latest.
  - Published Wednesday → ready Thursday afternoon at the latest.
- **Failures:** any other error (tool, timings, publish, live check) is retried on the next runs. After **3 failures in a row** for a khutbah, it sends a WhatsApp «⚠️ تعذّر تجهيز خطبة الجمعة …» with the error and log path, and gives up on that khutbah (`gave_up: true`). If the ministry site cannot be read for 18 runs in a row (~6 h), it sends one WhatsApp.
- **Logs:**
  - `/opt/khutbah-auto/weekly.log`: one line per event; quiet runs write nothing.
  - `/opt/khutbah-auto/logs/<date>-<lang>.log`: full output of the tool, timings, build and publish.
  - `journalctl -u khutbah-weekly`.
- **Manual controls:**
  ```
  python3 -I /opt/khutbah-auto/weekly.py --check          # fetch + show the plan, changes nothing
  systemctl start khutbah-weekly.service                    # run now
  systemctl list-timers khutbah-weekly.timer                # next run
  systemctl disable --now khutbah-weekly.timer             # STOP the automation (the site stays as it is)
  systemctl enable --now khutbah-weekly.timer              # start it again
  ```
  - **Retry after giving up:** fix the cause, then in `state.json` set `jobs.<date>.gave_up` to false and `fails` to 0 (or delete that job entry), then `systemctl start khutbah-weekly.service`. The cache keeps the finished parts.
  - **Skip a khutbah:** add its date to `done`.
  - **Remove the automation completely:** disable the timer, `rm /etc/systemd/system/khutbah-weekly.*`, `systemctl daemon-reload`. `/opt/khutbah-auto` can stay.
- **Tested 2026-12-20:**
  - The fetch against the live ministry page.
  - The quota and failure paths (simulated).
  - The full chain on the cached khutbah 08-07-1448 (all 4 languages rebuilt, timings byte-identical to the live ones, published, live check passed), with WhatsApp replaced by a log line.

## 6. The site and deploy

- Cloudflare Worker **`khutbah`**: static assets uploaded by `/opt/khutbah-demo/publish.py`. The Worker answers HTTP Range requests itself, because seeking, and iPhone in particular, needs them. It sends `X-Robots-Tag: noindex`.
- `publish.py` uploads **everything under `site/`** and replaces the previous upload. It only adds the `/khutbah` routes if they do not exist, so it leaves other routes alone.
- `build_site.py` lists the **newest 3** khutbahs that have data files.
- Page features:
  - Language buttons (missing = «قريبًا»).
  - Deep links `#<date>/<lang>`.
  - The text follows the audio, with a "↓ تابِع موضع القراءة" button after manual scrolling.
  - Space = play/pause.
  - Speed slider.
  - (live server only) a visit beacon.
- Interface languages (2026-12-21): the whole page (labels, buttons, dates, credits, khutbah title) is in the visitor's language.
  - One file per language in `site/i18n/<code>.json` (same keys as `ar.json`; `_name`, `_dir` rtl/ltr, `_lang`, `months`, `date`), listed in `site/i18n/languages.json`.
    Adding a language = add its file + its code in that list; the tests check that every file has every key.
  - First visit: a picker («اختر لغتك / Choose your language / …»); the choice is kept in the browser (`localStorage` key `khutbah-ui-lang`); the 🌐 button at the top changes it. `?lang=<code>` in a link chooses directly.
  - Translated khutbah titles (optional): `site/data/titles.json` `{"<date>": {"en": "...", ...}}`; a missing one shows the Arabic title.
  - Audio-language buttons always show each language's own name. Verse references (surah names) stay in Arabic, next to the Arabic verse.
  - Tests: `ship/tests/` (node:test + jsdom: language files, picker on first visit only, page fully in each language), `test_i18n.js` (real browser).
- ship pipeline (2026-12-21): the GitHub repo has a `ship.toml`, so every push to `main` is tested and deployed by `/opt/ship` to `https://khutbah.alfarsi4ever.com` (page only; audio is played from `alfarsi4ever.com/khutbah/`).
  `alfarsi4ever.com/khutbah/` itself is still published by `publish.py` (unchanged routes).
- Cloudflare blocks Python's default User-Agent with 403. Scripts use the tool's `UA` header ("Mozilla/5.0 (khutbah-translate)").

## 7. Short links: Worker `go`

- Source `/opt/khutbah-github/go/worker.js` (+ `page.html`).
- `alfarsi4ever.com/khutba` and `/k`: a small Arabic/English landing page with links to `/khutbah/` and to `/g`, plus a contact number.
- `/g`: 302 redirect to https://github.com/alfarsi4ever/khutba (public since 2026-12-20).
- Printed cards (QR codes for /k and /g): `/opt/khutbah-github/cards/`.

## 8. Other parts of the reference server (not in this repo)

The live server also runs a small privacy-preserving visit counter (the beacon is removed from this repo's page)
and an access gate in front of its other, private apps. `/khutbah/` and the short links stay public. Neither is needed to run this project.

## 9. This repository

Generated from the live code by a sanitising script: server paths -> repo-relative paths, keys -> environment variables,
personal phone number removed. Each replacement must match exactly once, so a change in the live code cannot slip through unsanitised.
Every push is scanned for keys and tokens first.

## 10. WhatsApp (WAHA, optional)

[WAHA](https://waha.devlike.pro) (WhatsApp HTTP API), session `default`, at `http://127.0.0.1:3000`.
The tool's `--send [--voice]` and the weekly job's notices go to `WA_CHAT_ID` (e.g. `9689xxxxxxx@c.us`) with `WAHA_API_KEY`.
Without them, the weekly job only logs the messages.

## 11. Known issues and limits

- **Quota:** ~100 TTS requests a day per model (Tier 1), reset at 12:00 Muscat. One language needs ~30-40 requests, a full khutbah in 4 languages ~130, so two days. Retries ("no audio returned", the 400 retries) also count. Manual runs share the same quota: avoid big manual runs on Tuesday or Wednesday while a new khutbah is in progress.
- **Verses with no certain footnote are left out** (section 4). The text is complete, but that recitation and meaning are missing. A human can fix it: run the tool and `make_timings.py` again with a corrected `--verse-map`, then `build_site.py` and `publish.py`. Only the new verse audio is fetched; TTS stays cached.
- **Translation** is machine translation (Gemini): a listening aid. A native speaker should review it if it matters.
- **TTS** occasionally returns no audio or answers with text. The tool retries; persistent cases end in a failure WhatsApp.
- **Ministry site:** changes to its HTML (link pattern `images/jumaaYYYY/DD-MM-YYYY.doc`) or to the footnote format will break the fetch or the citations, and produce a WhatsApp after 3 failures or after ~6 h without a fetch. Check with `./khutbah-translate --dry-run` and `weekly.py --check`.
- **Cost:** about $0.05-0.35 per language (estimate printed at the end of each tool log). The real figure is on the Google AI Studio usage page.
- **Disk:** the cache grows ~100 MB per khutbah. It is safe to delete the `work-*` folders, never the `tts-*`, `tr-*`, `qe-*` or `alafasy-*` files of khutbahs that are still on the site.
- **Older khutbahs:** the site shows the newest 3 with data. Making an older one is manual (use `--date`).
- **Sync accuracy:** chunk edges are exact; edges between sentences inside a chunk are estimated and snapped to pauses, so a highlight can occasionally be a fraction of a second early or late.

## 12. History (short)

- 2026-12-17: tool created (ur/bn/ml, Charon).
- 2026-12-18: Arabic mode, style, madd, echo, voice samples → Algieba. Demo page live for the AI Builders meetup (21 Dec).
- 2026-12-19: Arabic and Urdu in Algieba.
- 2026-12-20:
  - English and Bengali in Algieba (generated right after the 12:01 quota reset), all 4 languages live.
  - Speed slider; cards, short links, visit counter, PIN gate; GitHub copy pushed.
  - Weekly automation with verse alignment (`--verse-map`).
- 2026-12-21: page fully in the visitor's language (ar/en/bn/ur language files, first-visit picker); repo joined the ship pipeline (khutbah.alfarsi4ever.com).

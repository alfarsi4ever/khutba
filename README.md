# khutbah-translate: the Friday khutbah in your language

Takes the latest Friday khutbah published by the Omani Ministry of Awqaf (mara.gov.om/jumaa) and turns it into spoken audio in other languages:
Arabic (as written), English, Bengali, Urdu and more. Every Quran verse is recited by Alafasy, followed by its meaning in the listener's language.

Live: https://alfarsi4ever.com/khutbah/ (Arabic, English, Bengali, Urdu; new khutbahs are added automatically every week).
Full technical reference: [docs/SYSTEM.md](docs/SYSTEM.md).

Built for the AI Builders meetup, Innovation Park Muscat, 21 Dec 2026.

## Needs a Gemini API key (to generate the audio)
Text translation and speech both use the Gemini API, so you need a key from https://aistudio.google.com/apikey. The key is never stored in this repo.

    export GEMINI_API_KEY=your-key-here
    # or put one line in tool/keys.env (git-ignored):  GEMINI_API_KEY=your-key-here

Note: TTS has daily request limits on the free and Tier 1 plans (about 100 requests per TTS model per day); a full khutbah in one language needs roughly 30-40.
Also needed on the machine: `python3`, `ffmpeg`, `pdftotext` (poppler-utils) and `soffice` (LibreOffice).

## Use
    cd tool
    ./khutbah-translate --dry-run                       # show how the khutbah is parsed, no API calls
    ./khutbah-translate --langs en,bn,ur                # full khutbah, one mp3 per language in out/
    ./khutbah-translate --langs ar --uncited-verse 16:90 --tts-voice Algieba --echo
Languages: ar ur bn ml en hi ta fr id tr tl fa ps. `--verse-map 2:48,17:36,-,16:90` sets the ayah for each Quran passage in order (`-` = leave out). Options: `--date`, `--model flash|pro`, `--speed`, `--echo`, `--voice`, `--stop-after`.
`--send` (optional) posts the result to WhatsApp through a WAHA server: set `WAHA_API_KEY` and `WA_CHAT_ID`.

## How it works
1. Downloads the newest khutbah (.doc), converts it, and reads the Quran footnotes from the PDF.
2. Text parts are translated by Gemini (machine translation: have a speaker review it).
3. Quran verses are never translated by the model: recitation from everyayah.com, meaning from the QuranEnc translations (ur Junagarhi, bn Rowwad, ml Kunhi, ...).
4. Gemini TTS reads the text in chunks; ffmpeg normalises loudness, adds pauses and an optional light mosque echo.
5. Everything is cached in `tool/cache/`, so re-runs cost almost nothing.

## The web page (`demo/`)
Static page with the khutbah list, language buttons, audio that highlights the text sentence by sentence, and a QR code.
`make_timings.py` computes the sentence timings from the tool's cache (no API calls), `build_site.py` rebuilds the page, `publish.py` uploads it to a Cloudflare Worker (set `CF_ACCOUNT_ID`, `CF_ZONE_ID`, `CF_API_TOKEN`). Audio files are not in the repo; generate them with the tool.

The whole page is in the visitor's language (Arabic, English, Bengali, Urdu): on the first visit they pick it, and the choice is remembered
(change it with the 🌐 button, or link with `?lang=en`). Interface text lives in `demo/site/i18n/<code>.json`, one file per language,
listed in `demo/site/i18n/languages.json`; to add a language, add its file and its code there. Optional translated khutbah titles: `demo/site/data/titles.json`.

## Tests and deploy
`npm ci && npm test` checks the language files (every language has every key) and runs the page in jsdom: the picker appears on the first
visit only and every label switches language. `demo/test_i18n.js` repeats it in a real browser with audio (Playwright).
`ship.toml` connects the repo to a deploy pipeline: each push to `main` runs the tests and, if they pass, publishes `demo/site`.

## Verse matching
Verses in the khutbah file are in a Quran glyph font, so only their length (in words) is known; the ayah comes from the footnotes.
Footnotes are sometimes missing (the closing «إن الله يأمر بالعدل…» never has one) and quotes are often partial, so pairing them in order
can recite the wrong ayah. `auto/verse_align.py` aligns footnotes to passages by length (a quote may be shorter than its ayah, never longer),
adds 16:90 for the closing verse, and when the pairing is ambiguous it leaves that verse out rather than risk a wrong one.

## Weekly automation (`auto/`)
`auto/weekly.py` (run by `auto/systemd/khutbah-weekly.timer`: every 20 min and at 12:02 Muscat) checks the ministry site; for a new khutbah it
makes ar, en, bn, ur one by one, publishes each as soon as it is ready, and when the Gemini daily TTS quota runs out (HTTP 429) it waits for the
reset (12:00 Muscat) and continues from the cache. Optional WhatsApp notice when the khutbah is fully live or if it fails 3 times.
`python3 -I auto/weekly.py --check` shows what it would do without changing anything. Stop: `systemctl disable --now khutbah-weekly.timer`.

## Page features
Sentence-by-sentence highlighting, tap a sentence to jump, and a speed slider (1x-2x) that speeds up the speech only:
Quran recitations always play at 1x, then the chosen speed resumes. Tests: `demo/test_page.js`, `demo/test_speed.js` (Playwright).

## Notes
- Machine translation and AI voices can make mistakes: this is a listening aid, not a religious ruling.
- The khutbah text belongs to the Ministry of Awqaf and Religious Affairs, Oman; Quran recitation by Mishary Alafasy via everyayah.com.

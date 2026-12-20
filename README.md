# khutbah-translate: the Friday khutbah in your language

Takes the latest Friday khutbah published by the Omani Ministry of Awqaf (mara.gov.om/jumaa) and turns it into spoken audio in other languages:
Arabic (as written), English, Bengali, Urdu and more. Every Quran verse is recited by Alafasy, followed by its meaning in the listener's language.

Live demo (Arabic and Urdu now, English and Bengali coming): https://alfarsi4ever.com/khutbah/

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
Languages: ar ur bn ml en hi ta fr id tr tl fa ps. Options: `--date`, `--model flash|pro`, `--speed`, `--echo`, `--voice`, `--stop-after`.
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

## Notes
- Machine translation and AI voices can make mistakes: this is a listening aid, not a religious ruling.
- The khutbah text belongs to the Ministry of Awqaf and Religious Affairs, Oman; Quran recitation by Mishary Alafasy via everyayah.com.

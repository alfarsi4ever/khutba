// Real-browser test of the language picker + full-page translation + playback.
// node test_i18n.js [local]   local = serve /khutbah/ page files from ./site (audio still from the live site)
// NODE_PATH=/opt/lawfirmapp/build/node_modules SHOTS=/tmp node test_i18n.js local
const { chromium, devices } = require('playwright');
const fs = require('fs'), path = require('path');
const U = 'https://alfarsi4ever.com/khutbah/', SP = (process.env.SHOTS || '/tmp') + '/', LOCAL = process.argv[2] === 'local';
const T = { html: 'text/html; charset=utf-8', json: 'application/json; charset=utf-8', svg: 'image/svg+xml', ttf: 'font/ttf' };
const fail = []; const ok = (c, m) => { if (!c) fail.push(m); console.log((c ? 'ok   ' : 'FAIL ') + m); };
(async () => {
  const b = await chromium.launch({args: ['--autoplay-policy=no-user-gesture-required']});
  const ctx = await b.newContext({...devices['iPhone 13'], userAgent: undefined});
  const p = await ctx.newPage();
  const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
  if (LOCAL) await p.route(u => u.pathname.startsWith('/khutbah/') && !u.pathname.startsWith('/khutbah/audio/'), r => {
    let rel = new URL(r.request().url()).pathname.slice('/khutbah/'.length) || 'index.html';
    const f = path.join(__dirname, 'site', rel);
    if (!fs.existsSync(f)) return r.fulfill({status: 404, body: 'nf'});
    r.fulfill({contentType: T[path.extname(f).slice(1)] || 'application/octet-stream', body: fs.readFileSync(f)});
  });
  await p.route(u => u.pathname === '/visits/hit', r => r.fulfill({status: 204, body: ''}));   // do not count test visits
  await p.goto(U, {waitUntil: 'networkidle'});
  ok(await p.isVisible('#picker'), 'first visit: picker shown');
  const names = await p.$$eval('#plangs .pl', bs => bs.map(b => b.textContent));
  ok(names.join('|') === 'العربية|English|বাংলা|اردو', 'picker languages: ' + names.join(' | '));
  await p.screenshot({path: SP + 'i18n-picker.png'});
  await p.click('#plangs .pl[data-c="en"]');
  ok(!(await p.isVisible('#picker')), 'picker closed after choice');
  ok(await p.evaluate(() => document.documentElement.dir === 'ltr' && document.documentElement.lang === 'en'), 'page is en, ltr');
  ok((await p.textContent('h1')) === 'Friday Khutbah in Your Language', 'h1 in English');
  ok((await p.textContent('#list .k h2')).includes('Awareness'), 'khutbah title in English');
  ok((await p.textContent('#list .k .date')).includes('Rajab'), 'date in English');
  await p.screenshot({path: SP + 'i18n-home-en.png'});
  await p.reload({waitUntil: 'networkidle'});
  ok(!(await p.isVisible('#picker')), 'reload: no picker again');
  ok((await p.textContent('h1')) === 'Friday Khutbah in Your Language', 'reload: still English');
  // play English audio, check the highlight follows and seeking works
  await p.click('.lang[data-l="en"]');
  await p.waitForFunction(() => document.querySelectorAll('#text .s').length > 0 && !document.getElementById('audio').paused && document.getElementById('audio').currentTime > 1.5, null, {timeout: 30000});
  const r = await p.evaluate(async () => { const a = document.getElementById('audio'); a.currentTime = 300; await new Promise(r => setTimeout(r, 2500));
    const n = document.querySelector('#text .s.now'); return {t: a.currentTime, playing: !a.paused, now: !!n, src: a.currentSrc}; });
  ok(r.playing && r.now && r.t > 300, 'en audio plays, highlight at 5:00 (t=' + r.t.toFixed(1) + ')');
  ok((await p.textContent('#back')) === '← Khutbahs' && (await p.textContent('label[for=speed]')) === 'Speed', 'player labels in English');
  ok((await p.textContent('#text .meta')).includes('Machine translation'), 'meta line in English');
  await p.screenshot({path: SP + 'i18n-play-en.png'});
  await p.click('#back');
  // change language to Urdu with the language button
  await p.click('#langbtn');
  ok(await p.waitForSelector('#pclose', {state: 'visible', timeout: 5000}).then(() => true, () => false), 'language button opens picker with close');
  await p.click('#plangs .pl[data-c="ur"]');
  ok(await p.evaluate(() => document.documentElement.dir === 'rtl' && document.documentElement.lang === 'ur'), 'page is ur, rtl');
  ok((await p.textContent('h1')) === 'جمعہ کا خطبہ آپ کی زبان میں', 'h1 in Urdu');
  await p.screenshot({path: SP + 'i18n-home-ur.png'});
  await p.click('#langbtn'); await p.click('#plangs .pl[data-c="bn"]');
  ok((await p.textContent('h1')) === 'আপনার ভাষায় জুমার খুতবা', 'h1 in Bengali');
  await p.screenshot({path: SP + 'i18n-home-bn.png'});
  await p.click('#langbtn'); await p.click('#plangs .pl[data-c="ar"]');
  ok((await p.textContent('h1')) === 'خطبة الجمعة بلغتك' && await p.evaluate(() => document.documentElement.dir === 'rtl'), 'back to Arabic');
  // Arabic audio + speed slider still fine
  await p.click('.lang[data-l="ar"]');
  await p.waitForFunction(() => !document.getElementById('audio').paused && document.getElementById('audio').currentTime > 1, null, {timeout: 30000});
  await p.$eval('#speed', s => { s.value = 1.5; s.dispatchEvent(new Event('input')); });
  const rate = await p.evaluate(() => document.getElementById('audio').playbackRate);
  ok(Math.abs(rate - 1.5) < 0.01, 'speed slider sets 1.5x on speech');
  ok(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.join(' / ') : ''));
  await b.close();
  console.log(fail.length ? `\n${fail.length} FAILED` : '\nALL OK');
  process.exit(fail.length ? 1 : 0);
})();

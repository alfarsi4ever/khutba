// Speed test: node test_speed.js [local]  (local = serve site/index.html in place of the live one)
const { chromium, devices } = require('playwright');
const fs = require('fs');
const U = 'https://alfarsi4ever.com/khutbah/';
const OUT = process.env.SHOTS || '/tmp';
(async () => {
  const b = await chromium.launch({args:['--autoplay-policy=no-user-gesture-required']});
  const ctx = await b.newContext({...devices['iPhone 13'], userAgent: undefined});
  // returning visitor: skip the first-visit language picker (tested in test_i18n.js), page in Arabic
  await ctx.addInitScript(() => { if (!localStorage.getItem('khutbah-ui-lang')) localStorage.setItem('khutbah-ui-lang', 'ar'); });
  const p = await ctx.newPage();
  if (process.argv[2] === 'local') await p.route(u => u.pathname === '/khutbah/', r => r.fulfill({contentType:'text/html; charset=utf-8', body: fs.readFileSync(__dirname + '/site/index.html')}));
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(U, {waitUntil:'networkidle'});
  let ok = true;
  for (const l of ['ar','en','bn','ur']) {
    await p.click(`.lang[data-l="${l}"]`);
    await p.waitForFunction(() => document.querySelectorAll('#text .s').length && !document.getElementById('audio').paused && document.getElementById('audio').currentTime > 0.5, null, {timeout:30000});
    const r = await p.evaluate(async () => {
      const a = document.getElementById('audio'), sl = document.getElementById('speed');
      sl.value = 2; sl.dispatchEvent(new Event('input'));
      const segs = (await (await fetch('data/' + location.hash.slice(1).replace('/','-') + '.json')).json()).segments.filter(s => s.kind !== 'break');
      const vi = segs.findIndex((s, i) => s.kind === 'verse' && i > 3), v = segs[vi];
      const wait = ms => new Promise(r => setTimeout(r, ms));
      // real speed = media seconds per wall second, measured only while data is buffered (best of 3 short windows)
      const measure = async ms => { let best = 0; for (let k = 0; k < 3; k++) { while (a.readyState < 4) await wait(50);
        const t0 = a.currentTime, w0 = performance.now(); await wait(ms / 3); best = Math.max(best, (a.currentTime - t0) / ((performance.now() - w0) / 1000)); } return best; };
      const nowOk = () => { const e = document.querySelector('#text .s.now'), t = a.currentTime; if (!e) return false; const s = segs[+e.dataset.i];
        const nx = segs[+e.dataset.i + 1]; return s.t0 <= t + 0.05 && (!nx || t < nx.t0 + 0.05); };
      const res = {};
      // speech before the verse
      a.currentTime = v.t0 - 9; await wait(400);
      res.speechRate = a.playbackRate; res.speechSpeed = +(await measure(2000)).toFixed(2); res.speechSync = nowOk();
      // wait until playback crosses into the verse at 2x
      while (a.currentTime < v.t0 + 0.3) await wait(50);
      res.verseRate = a.playbackRate; res.verseSpeed = +(await measure(2000)).toFixed(2);
      res.verseHl = document.querySelector('#text .s.now')?.classList.contains('verse'); res.note = document.getElementById('vnote').classList.contains('show');
      // near the verse end: speed must come back after it
      a.currentTime = v.t1 - 1; await wait(300);
      res.endRate = a.playbackRate;
      while (a.currentTime < v.t1 + 0.4) await wait(50);
      res.afterRate = a.playbackRate; res.afterSpeed = +(await measure(2000)).toFixed(2); res.afterSync = nowOk();
      // jump directly into the middle of a verse at 2x (seek), and later back to speech
      a.currentTime = (v.t0 + v.t1) / 2; await wait(300); res.seekIntoVerse = a.playbackRate;
      a.currentTime = segs[2].t0 + 0.2; await wait(300); res.seekToSpeech = a.playbackRate; res.seekSync = nowOk();
      res.label = document.getElementById('rate').textContent; res.verse = v.t0.toFixed(1) + '-' + v.t1.toFixed(1);
      return res;
    });
    const good = r.speechRate === 2 && r.speechSpeed > 1.8 && r.verseRate === 1 && r.verseSpeed > 0.85 && r.verseSpeed < 1.15 && r.verseHl && r.note &&
                 r.endRate === 1 && r.afterRate === 2 && r.afterSpeed > 1.8 && r.speechSync && r.afterSync && r.seekIntoVerse === 1 && r.seekToSpeech === 2 && r.seekSync;
    ok = ok && good;
    console.log(l, good ? 'PASS' : 'FAIL', JSON.stringify(r));
    await p.screenshot({path: `${OUT}/speed-${l}.png`});
    await p.click('#back');
  }
  await p.reload({waitUntil:'networkidle'});
  console.log('slider remembered after reload:', await p.$eval('#speed', e => e.value), await p.$eval('#rate', e => e.textContent));
  console.log('errors:', errs.length ? errs : 'none'); console.log(ok ? 'ALL PASS' : 'SOME FAILED');
  await b.close();
})();

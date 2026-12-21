const { chromium, devices } = require('playwright');
const U = 'https://alfarsi4ever.com/khutbah/';
const SP = (process.env.SHOTS || '/tmp') + '/';
(async () => {
  const b = await chromium.launch({args:['--autoplay-policy=no-user-gesture-required']});
  const ctx = await b.newContext({...devices['iPhone 13'], userAgent: undefined});
  // returning visitor: skip the first-visit language picker (tested in test_i18n.js), page in Arabic
  await ctx.addInitScript(() => { if (!localStorage.getItem('khutbah-ui-lang')) localStorage.setItem('khutbah-ui-lang', 'ar'); });
  const p = await ctx.newPage();
  const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type()==='error' && errs.push(m.text()));
  await p.goto(U + '?t=' + Date.now(), {waitUntil:'networkidle'});
  const btns = await p.$$eval('.lang', bs => bs.map(b => b.textContent.trim() + (b.disabled ? ' [disabled]' : '')));
  console.log('buttons:', btns.join(' | '));
  await p.screenshot({path: SP + 'home.png'});
  const langs = await p.$$eval('.lang[data-k]', bs => bs.map(b => [b.dataset.k, b.dataset.l]));
  for (const [k, l] of langs) {
    await p.click(`.lang[data-k="${k}"][data-l="${l}"]`);
    await p.waitForFunction(() => document.querySelectorAll('#text .s').length > 0 && !document.getElementById('audio').paused && document.getElementById('audio').currentTime > 1.5, null, {timeout: 30000});
    const r = await p.evaluate(async () => {
      const a = document.getElementById('audio');
      const dur = a.duration, n = document.querySelectorAll('#text .s').length;
      const now1 = document.querySelector('#text .s.now')?.dataset.i;
      a.currentTime = dur * 0.6; await new Promise(r => setTimeout(r, 2500));
      const nowEl = document.querySelector('#text .s.now');
      const segs = await (await fetch(location.pathname + 'data/' + location.hash.slice(1).replace('/', '-') + '.json')).json();
      const s = segs.segments.filter(x => x.kind !== 'break');
      const last = s[s.length - 1];
      return {dur: dur.toFixed(1), lastEnd: (last.t1 ?? last.t0).toFixed ? (last.t1 ?? last.t0).toFixed(1) : last.t1, n, now1, t: a.currentTime.toFixed(1), playing: !a.paused,
        now: nowEl && nowEl.dataset.i, nowT0: nowEl && s[+nowEl.dataset.i].t0, text: nowEl && nowEl.textContent.slice(0, 70), visible: nowEl && (() => { const q = nowEl.getBoundingClientRect(); return q.top >= 0 && q.bottom <= innerHeight; })()};
    });
    console.log(l, JSON.stringify(r));
    await p.screenshot({path: SP + `play-${l}.png`});
    await p.click('#back').catch(() => p.goBack());
    await p.waitForTimeout(500);
  }
  const range = await p.evaluate(async () => { const r = await fetch('audio/' + document.querySelector('.lang[data-k]').dataset.k + '-ur.mp3', {headers:{Range:'bytes=1000-1999'}}); return r.status + ' ' + r.headers.get('content-range') + ' ' + (await r.arrayBuffer()).byteLength; });
  console.log('range ur:', range);
  console.log('errors:', errs.length ? errs : 'none');
  await b.close();
})();

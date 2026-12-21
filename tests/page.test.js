// The page in a simulated browser (jsdom): first-visit language picker, remembered choice, whole page in each language.
const test = require("node:test");
const assert = require("node:assert/strict");
const { openPage, lang, languages, settle } = require("./site");

const KEY = "khutbah-ui-lang";
const { languages: codes, default: def } = languages();

test("first visit: the language picker is shown, with every language", async () => {
  const { d, w, errors } = await openPage();
  const picker = d.getElementById("picker");
  assert.equal(picker.hidden, false, "picker visible on first visit");
  const btns = [...d.querySelectorAll("#plangs .pl")].map(b => b.dataset.c);
  assert.deepEqual(btns, codes, "one button per language");
  for (const c of codes) assert.ok(d.getElementById("pickTitle").textContent.includes(lang(c).choose_language), c + " heading");
  assert.equal(d.getElementById("pclose").hidden, true, "no close button before a choice");
  d.getElementById("picker").dispatchEvent(new w.MouseEvent("click", { bubbles: true }));
  assert.equal(picker.hidden, false, "cannot be dismissed without choosing");
  assert.equal(w.localStorage.getItem(KEY), null, "nothing saved yet");
  assert.deepEqual(errors, []);
  w.close();
});

test("choosing a language saves it, closes the picker and switches the page", async () => {
  const { d, w, errors } = await openPage();
  const target = codes.find(c => c !== def);
  d.querySelector(`#plangs .pl[data-c="${target}"]`).click();
  await settle();
  assert.equal(w.localStorage.getItem(KEY), target, "choice saved");
  assert.equal(d.getElementById("picker").hidden, true, "picker closed");
  assert.equal(d.documentElement.lang, target);
  assert.equal(d.querySelector("h1").textContent, lang(target).site_title);
  assert.deepEqual(errors, []);
  w.close();
});

test("returning visitor: no picker, page opens in the saved language", async () => {
  for (const c of codes) {
    const { d, w, errors } = await openPage({ storage: { [KEY]: c } });
    assert.equal(d.getElementById("picker").hidden, true, c + ": picker not shown again");
    assert.equal(d.documentElement.lang, c, c + ": html lang");
    assert.deepEqual(errors, [], c);
    w.close();
  }
});

for (const c of codes) {
  test(`whole page in ${c}: every label, direction, date, title`, async () => {
    const S = lang(c), R = lang(def);
    const { d, w, errors } = await openPage({ storage: { [KEY]: c } });
    const h = d.documentElement;
    assert.equal(h.dir, S._dir, "direction");
    assert.equal(d.title, S.page_title, "tab title");
    for (const e of d.querySelectorAll("[data-i18n]")) assert.equal(e.textContent, S[e.dataset.i18n], "text of " + e.dataset.i18n);
    for (const e of d.querySelectorAll("[data-i18n-aria]")) assert.equal(e.getAttribute("aria-label"), S[e.dataset.i18nAria], "aria " + e.dataset.i18nAria);
    assert.equal(d.getElementById("langname").textContent, S._name, "language button");
    const card = d.querySelector("#list .k");
    assert.ok(card, "khutbah list drawn");
    const date = card.querySelector(".date").textContent;
    assert.ok(S.months.some(m => date.includes(m)), "date uses this language's month names: " + date);
    assert.equal(card.querySelector(".listen").textContent, S.listen);
    for (const s of card.querySelectorAll(".lang[disabled] small")) assert.equal(s.textContent, S.soon);
    // no Arabic interface text left over in another language (khutbah content and language names excepted)
    if (c !== def) {
      const ui = [...d.querySelectorAll("[data-i18n]")].map(e => e.textContent).join("\n");
      for (const k of Object.keys(R).filter(k => !k.startsWith("_") && typeof R[k] === "string" && R[k].length > 6))
        assert.ok(!ui.includes(R[k]), `${def} text "${k}" still shown`);
    }
    assert.deepEqual(errors, []);
    w.close();
  });
}

test("the language button reopens the picker, and it can be closed", async () => {
  const { d, w } = await openPage({ storage: { [KEY]: def } });
  d.getElementById("langbtn").click();
  await settle();
  assert.equal(d.getElementById("picker").hidden, false, "opened");
  assert.equal(d.getElementById("pclose").hidden, false, "close button shown");
  assert.ok(d.querySelector(`#plangs .pl.on[data-c="${def}"]`), "current language marked");
  d.getElementById("pclose").click();
  assert.equal(d.getElementById("picker").hidden, true, "closed");
  assert.equal(w.localStorage.getItem(KEY), def, "choice unchanged");
  w.close();
});

test("switching language while the khutbah is open updates the player labels", async () => {
  const { d, w } = await openPage({ storage: { [KEY]: def } });
  const btn = d.querySelector("#list .lang[data-k]");
  assert.ok(btn, "a language with audio");
  btn.click();
  await settle(120);
  assert.ok(d.body.classList.contains("playing"), "player open");
  const target = codes.find(c => c !== def), S = lang(target);
  d.getElementById("langbtn").click(); await settle();
  d.querySelector(`#plangs .pl[data-c="${target}"]`).click(); await settle();
  assert.equal(d.getElementById("back").textContent, S.back);
  assert.equal(d.querySelector("label[for=speed]").textContent, S.speed);
  const meta = d.querySelector("#text .meta").textContent;
  assert.ok(meta.includes(S.note_original) || meta.includes(S.note_translation), "meta line translated: " + meta);
  w.close();
});

test("?lang= in the link chooses the language directly", async () => {
  const target = codes[codes.length - 1];
  const { d, w } = await openPage({ query: "?lang=" + target });
  assert.equal(d.getElementById("picker").hidden, true);
  assert.equal(d.documentElement.lang, target);
  assert.equal(w.localStorage.getItem(KEY), target);
  w.close();
});

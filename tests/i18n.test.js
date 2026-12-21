// Language files: every language has every key, in the same shape, and the page uses only keys that exist.
// Adding a language = add i18n/<code>.json and its code in i18n/languages.json; these tests then check it.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { SITE } = require("./site");

const I18N = path.join(SITE, "i18n");
const list = JSON.parse(fs.readFileSync(path.join(I18N, "languages.json"), "utf8"));
const codes = list.languages;
const ref = list.default;
const load = c => JSON.parse(fs.readFileSync(path.join(I18N, c + ".json"), "utf8"));
const vars = s => (String(s).match(/\{\w+\}/g) || []).sort().join(",");

test("languages.json lists real files, and every file is listed", () => {
  assert.ok(Array.isArray(codes) && codes.length >= 2, "at least two languages");
  assert.ok(codes.includes(ref), "the default language is in the list");
  assert.equal(new Set(codes).size, codes.length, "no duplicate codes");
  for (const c of codes) assert.match(c, /^[a-z]{2,3}(-[A-Za-z]+)?$/, "code " + c);
  const files = fs.readdirSync(I18N).filter(f => f.endsWith(".json") && f !== "languages.json").map(f => f.slice(0, -5)).sort();
  assert.deepEqual(files, [...codes].sort(), "i18n/*.json files == languages.json");
});

for (const c of codes) {
  test(`${c}.json has exactly the keys of ${ref}.json, all filled in`, () => {
    const R = load(ref), S = load(c);
    assert.deepEqual(Object.keys(S).sort(), Object.keys(R).sort(), "same keys");
    for (const [k, v] of Object.entries(R)) {
      const w = S[k];
      if (Array.isArray(v)) {
        assert.ok(Array.isArray(w) && w.length === v.length, `${k}: list of ${v.length}`);
        w.forEach((x, i) => assert.ok(typeof x === "string" && x.trim(), `${k}[${i}] empty`));
      } else {
        assert.equal(typeof w, "string", k);
        assert.ok(w.trim(), `${k} is empty`);
        assert.equal(vars(w), vars(v), `${k}: same {placeholders} as ${ref}`);
      }
    }
    assert.ok(["rtl", "ltr"].includes(S._dir), "_dir is rtl or ltr");
    assert.equal(S._lang, c, "_lang matches the file name");
    assert.equal(S.months.length, 12, "12 Hijri months");
    if (c !== ref) {
      const same = Object.keys(R).filter(k => !k.startsWith("_") && typeof R[k] === "string" && R[k] === S[k]);
      assert.deepEqual(same, [], "not translated (identical to " + ref + "): " + same.join(", "));
    }
  });
}

test("Arabic and Urdu are right-to-left, English and Bengali left-to-right", () => {
  const want = { ar: "rtl", ur: "rtl", en: "ltr", bn: "ltr" };
  for (const [c, d] of Object.entries(want)) if (codes.includes(c)) assert.equal(load(c)._dir, d, c);
});

test("every key the page uses exists in the language files", () => {
  const html = fs.readFileSync(path.join(SITE, "index.html"), "utf8");
  const used = new Set();
  for (const m of html.matchAll(/data-i18n(?:-aria)?="([\w]+)"/g)) used.add(m[1]);
  for (const m of html.matchAll(/\bt\("([\w]+)"/g)) used.add(m[1]);
  assert.ok(used.size >= 15, "found the keys in index.html");
  const R = load(ref);
  const missing = [...used].filter(k => !(k in R));
  assert.deepEqual(missing, [], "keys used in index.html but missing from " + ref + ".json");
});

test("titles.json (optional translated titles) only uses known languages", () => {
  const p = path.join(SITE, "data", "titles.json");
  if (!fs.existsSync(p)) return;
  const T = JSON.parse(fs.readFileSync(p, "utf8"));
  for (const [date, m] of Object.entries(T)) {
    assert.match(date, /^\d\d-\d\d-\d{4}$/, date);
    for (const [c, s] of Object.entries(m)) {
      assert.ok(codes.includes(c), `${date}: ${c} is not a page language`);
      assert.ok(typeof s === "string" && s.trim(), `${date}/${c} empty`);
    }
  }
});

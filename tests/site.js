// Shared helpers: where the page is, and a jsdom loader that serves the site's own files to fetch().
const fs = require("node:fs");
const path = require("node:path");

// repo layout: tests/ next to demo/site ; server layout (/opt/khutbah-demo/ship/tests): ../../site
const SITE = [path.join(__dirname, "..", "demo", "site"), path.join(__dirname, "..", "..", "site")]
  .find(p => fs.existsSync(path.join(p, "index.html")));
if (!SITE) throw new Error("page not found (demo/site/index.html)");

// Opens index.html in jsdom with its scripts running. `storage` pre-fills localStorage (a returning visitor);
// `query` is the page's ?query. Resolves once the page has finished loading its language and list.
async function openPage({ storage = {}, query = "", navLang = "ar" } = {}) {
  const { JSDOM, VirtualConsole } = require("jsdom");
  const errors = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", e => { if (!/Not implemented/.test(e.message)) errors.push(e.message); });
  vc.on("error", e => errors.push(String(e)));
  const html = fs.readFileSync(path.join(SITE, "index.html"), "utf8")
    .replace(/<script>try\{fetch\("\/visits\/hit".*?<\/script>\n?/, "");   // live-only visit beacon
  const dom = new JSDOM(html, {
    url: "https://khutbah.example/" + query, runScripts: "dangerously", pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(w) {
      for (const [k, v] of Object.entries(storage)) w.localStorage.setItem(k, v);
      Object.defineProperty(w.navigator, "language", { value: navLang, configurable: true });
      w.scrollTo = () => {};
      w.HTMLMediaElement.prototype.play = function () { return Promise.resolve(); };
      w.HTMLMediaElement.prototype.pause = function () {};
      w.fetch = async (u) => {
        const rel = decodeURIComponent(new URL(u, "https://khutbah.example/").pathname).replace(/^\/+/, "");
        const p = path.join(SITE, rel);
        if (!p.startsWith(SITE) || !fs.existsSync(p)) return { ok: false, status: 404, json: async () => { throw new Error("404 " + rel); } };
        const body = fs.readFileSync(p, "utf8");
        return { ok: true, status: 200, json: async () => JSON.parse(body), text: async () => body };
      };
    },
  });
  const w = dom.window, d = w.document;
  // ready = the list is drawn (or an error shown) and the hide-until-translated class is gone
  for (let i = 0; i < 200; i++) {
    if (!d.documentElement.classList.contains("i18n-wait") && d.querySelector("#list .k, #list .err")) break;
    await new Promise(r => setTimeout(r, 20));
  }
  return { dom, w, d, errors };
}

const lang = c => JSON.parse(fs.readFileSync(path.join(SITE, "i18n", c + ".json"), "utf8"));
const languages = () => JSON.parse(fs.readFileSync(path.join(SITE, "i18n", "languages.json"), "utf8"));
const settle = (ms = 60) => new Promise(r => setTimeout(r, ms));

module.exports = { SITE, openPage, lang, languages, settle };

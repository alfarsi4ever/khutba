"""Publish site/ as Worker `khutbah` at alfarsi4ever.com/khutbah/ (static files). Usage: python3 -I publish.py
Run make_timings.py / build_site.py first when audio changes."""
import base64, hashlib, json, os, secrets, socket, sys, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ACC, ZONE = os.environ["CF_ACCOUNT_ID"], os.environ["CF_ZONE_ID"]  # your Cloudflare account / zone
NAME = "khutbah"
_gai = socket.getaddrinfo                      # the token refuses IPv6
socket.getaddrinfo = lambda h, p, f=0, *a: _gai(h, p, socket.AF_INET, *a)
TOKEN = os.environ["CF_API_TOKEN"]


def call(method, path, body=None, ctype="application/json", auth=TOKEN):
    if body is not None and not isinstance(body, bytes):
        body = json.dumps(body).encode()
    req = urllib.request.Request("https://api.cloudflare.com/client/v4" + path, data=body, method=method,
                                 headers={"Authorization": "Bearer " + auth, "Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path}: {e.code} {e.read()[:400]}")
    if not d["success"]:
        sys.exit(f"{method} {path}: {d['errors']}")
    return d["result"]


def multipart(parts):
    b = uuid.uuid4().hex
    out = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{n}"; filename="{n}"\r\nContent-Type: {t}\r\n\r\n'.encode() + d + b"\r\n"
                   for n, t, d in parts)
    return out + f"--{b}--\r\n".encode(), "multipart/form-data; boundary=" + b


files, manifest = {}, {}
for root, _, names in os.walk(HERE + "/site"):
    for n in names:
        p = os.path.join(root, n)
        rel = "/" + os.path.relpath(p, HERE + "/site")
        data = open(p, "rb").read()
        h = hashlib.sha256(data + rel.encode()).hexdigest()[:32]
        files[h] = (rel, data)
        manifest[rel] = {"hash": h, "size": len(data)}
s = call("POST", f"/accounts/{ACC}/workers/scripts/{NAME}/assets-upload-session", {"manifest": manifest})
TYPES = {".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".json": "application/json; charset=utf-8",
         ".mp3": "audio/mpeg", ".ttf": "font/ttf"}
final = None if s.get("buckets") else s["jwt"]
for bucket in s.get("buckets") or []:
    parts = [(h, TYPES.get(os.path.splitext(files[h][0])[1], "application/octet-stream"), base64.b64encode(files[h][1])) for h in bucket]
    r = call("POST", f"/accounts/{ACC}/workers/assets/upload?base64=true", *multipart(parts), auth=s["jwt"])
    final = r.get("jwt") or final

worker = """// Khutbah demo page at /khutbah/ (static files; Range headers passed through so audio can seek).
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === '/khutbah') return Response.redirect(url.origin + '/khutbah/' + url.search, 301);
    if (!url.pathname.startsWith('/khutbah/') || !['GET', 'HEAD'].includes(request.method)) return new Response('Not found', {status: 404});
    let path = url.pathname.slice('/khutbah'.length);
    if (path === '/') path = '/index.html';
    const res = await env.ASSETS.fetch(new URL(path, url));
    let out = new Response(res.body, res);
    if (res.ok && path.startsWith('/audio/')) {
      out.headers.set('Accept-Ranges', 'bytes');
      const m = /^bytes=(\\d*)-(\\d*)$/.exec(request.headers.get('Range') || '');
      if (m) {
        const buf = await res.arrayBuffer(), size = buf.byteLength;
        let a, b;
        if (m[1] === '') { a = Math.max(0, size - Number(m[2])); b = size - 1; }
        else { a = Number(m[1]); b = m[2] === '' ? size - 1 : Math.min(Number(m[2]), size - 1); }
        if (a >= size || a > b) return new Response(null, {status: 416, headers: {'Content-Range': `bytes */${size}`}});
        const h = new Headers(res.headers);
        h.set('Content-Range', `bytes ${a}-${b}/${size}`); h.set('Content-Length', String(b - a + 1)); h.set('Accept-Ranges', 'bytes');
        out = new Response(request.method === 'HEAD' ? null : buf.slice(a, b + 1), {status: 206, headers: h});
      }
    }
    if (path === '/index.html' || path.startsWith('/data/')) out.headers.set('Cache-Control', 'no-cache');
    out.headers.set('X-Content-Type-Options', 'nosniff');
    out.headers.set('Referrer-Policy', 'same-origin');
    out.headers.set('X-Robots-Tag', 'noindex');
    return out;
  }
};
"""
meta = {"main_module": "worker.js", "compatibility_date": "2026-12-01", "bindings": [{"type": "assets", "name": "ASSETS"}],
        "assets": {"jwt": final, "config": {"run_worker_first": True, "html_handling": "none", "not_found_handling": "none"}}}
call("PUT", f"/accounts/{ACC}/workers/scripts/{NAME}", *multipart([("metadata", "application/json", json.dumps(meta).encode()),
                                                                  ("worker.js", "application/javascript+module", worker.encode())]))
have = {r["pattern"] for r in call("GET", f"/zones/{ZONE}/workers/routes")}
for pat in ["alfarsi4ever.com/khutbah", "alfarsi4ever.com/khutbah/*"]:
    if pat not in have:
        call("POST", f"/zones/{ZONE}/workers/routes", {"pattern": pat, "script": NAME})
print("published", len(manifest), "files -> https://alfarsi4ever.com/khutbah/")

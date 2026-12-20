"""Match a khutbah's footnote citations to its Quran glyph runs (verses) without assuming one footnote per verse.
Rules: order kept; a quote may be part of an ayah (glyphs <= words+3+2) but never longer; near-equal length preferred.
The closing «عباد الله: إن الله يأمر بالعدل...» has no footnote: last verse, after «عباد الله», ~19 glyphs -> 16:90."""
import re
CLOSING = (16, 90, 90)

def norm(s):
    return re.sub(r"[ً-ْٰـ]", "", s)

def expected(k, sura, a1, a2):
    n = 0
    for a in range(a1, a2 + 1):
        _, ar = k.quranenc("en", sura, a)
        n += sum(1 for w in ar.split() if re.search(r"[ء-يٱ]", w))
    return n + 3

def align(k, blocks, cites):
    """-> (mapping list per verse run: (sura,a1,a2) or None, notes list, sure bool)"""
    vidx = [i for i, b in enumerate(blocks) if b[0] == "verse"]
    toks = [blocks[i][4] for i in vidx]
    notes, cites = [], list(cites)
    # closing verse rule
    if vidx:
        prev = next((b[1] for b in reversed(blocks[:vidx[-1]]) if b[0] == "text"), "")
        if 16 <= toks[-1] <= 22 and norm(prev).rstrip().endswith("عباد الله:") and (not cites or cites[-1] != CLOSING):
            cites.append(CLOSING); notes.append("closing verse without footnote -> 16:90")
    exp = [expected(k, *c) for c in cites]
    V, C = len(toks), len(cites)
    INF = 10 ** 9
    def cost(v, c):
        if toks[v] > exp[c] + 2: return None          # a quote cannot be longer than the ayah
        return 0 if abs(toks[v] - exp[c]) <= 2 else 1  # 1 = partial quote
    # dp[v][c] = (best cost, number of ways) using first v verses and first c cites, every cite matched
    dp = [[(INF, 0)] * (C + 1) for _ in range(V + 1)]
    dp[0][0] = (0, 1)
    for v in range(V + 1):
        for c in range(C + 1):
            cur = dp[v][c]
            if cur[0] == INF: continue
            for nv, nc, add in ((v + 1, c, 2), (v + 1, c + 1, None)):   # skip verse (cost 2) or match
                if nv > V or nc > C: continue
                if add is None:
                    a = cost(v, c)
                    if a is None: continue
                else: a = add
                val = cur[0] + a; old = dp[nv][nc]
                if val < old[0]: dp[nv][nc] = (val, cur[1])
                elif val == old[0]: dp[nv][nc] = (val, old[1] + cur[1])
    best, ways = dp[V][C]
    if best == INF:
        return None, notes + ["footnotes cannot be matched to the verses"], False
    # every optimal alignment (capped); keep only the verse->footnote pairs they all share
    paths = []
    def walk(v, c, acc):
        if len(paths) >= 500: return
        if v == 0:
            if c == 0: paths.append(dict(acc))
            return
        here = dp[v][c][0]
        if dp[v - 1][c][0] != INF and dp[v - 1][c][0] + 2 == here:
            walk(v - 1, c, acc)
        if c > 0 and dp[v - 1][c - 1][0] != INF:
            a = cost(v - 1, c - 1)
            if a is not None and dp[v - 1][c - 1][0] + a == here:
                acc[v - 1] = c - 1; walk(v - 1, c - 1, acc); del acc[v - 1]
    walk(V, C, {})
    common = set(paths[0].items())
    for p_ in paths[1:]: common &= set(p_.items())
    m = [None] * V
    for v, c in common: m[v] = cites[c]
    sure = len(paths) == 1
    dropped = [cites[c] for c in range(C) if c not in {cc for _, cc in common}]
    for c in dropped: notes.append("footnote %d:%d could match more than one verse: left out" % (c[0], c[1]))
    for i, t in enumerate(toks):
        if m[i] is None: notes.append("verse %d (%d glyph words) left out (no certain footnote)" % (i + 1, t))
    return m, notes, sure

def map_spec(m):
    return ",".join("-" if x is None else ("%d:%d" % (x[0], x[1]) if x[1] == x[2] else "%d:%d-%d" % x) for x in m)

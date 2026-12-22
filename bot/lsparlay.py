"""Long-shot parlays (user 2026-11-13; +5000 on 2026-11-23; 2026-12-04 user: FanDuel lines only, and each parlay stays in ONE league — NHL and NBA built separately).
Usage: python3 lsparlay.py feed.json rows.json <YYYY-MM-DD> > /dev/null   (writes lsparlays.json)
feed.json = parlay_lines.py output ({prices: {"player|Market|line": {books: {Book: over_price}}}}).
A leg = an over at a line FanDuel prices, with the bot's chance at that exact line (the row's main line or a ladder / curve line).
Legs: price -250..+1500, bot chance >= 25%, one per player. Parlays: 2-5 legs from different games of the SAME league, combined odds +300..+5000,
kept only when the bot's combined chance x payout >= 1, then ranked most-likely-to-hit first. Up to 7 per league, a leg in at most 2 of them.
Each parlay has sport = NHL or NBA. Overs only. Long shots for small stakes, never bot bets."""
import json, sys, re, unicodedata
from itertools import combinations
feed = json.load(open(sys.argv[1])); rows = json.load(open(sys.argv[2])); D = sys.argv[3]
rows = rows.get('rows', rows) if isinstance(rows, dict) else rows
OK = ('FanDuel',); AB = {'FanDuel': 'FD'}
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or '')
    n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n)
    return re.sub(r'\s+', ' ', n).strip()
dec = lambda o: 1 + (o/100 if o > 0 else 100/-o)
amer = lambda d: round((d - 1)*100) if d >= 2 else round(-100/(d - 1))
P = feed.get('prices', {})
legs = {}
for r in rows:
    if r.get('date') != D or r.get('side', 'Over') != 'Over' or r.get('info_only') or r.get('market') in ('Saves',): continue
    lines = {float(r['line']): r.get('model_pct')}
    lad = r.get('ladder') or []
    if isinstance(lad, str):
        try: lad = json.loads(lad)
        except Exception: lad = []
    for x in lad:
        if isinstance(x, dict) and x.get('line') is not None and x.get('pct') is not None: lines.setdefault(float(x['line']), x['pct'])
    cv = r.get('curve') or {}
    if isinstance(cv, str):
        try: cv = json.loads(cv)
        except Exception: cv = {}
    for k_, v_ in (cv.items() if isinstance(cv, dict) else []):
        try: lines.setdefault(float(k_), float(v_))
        except Exception: pass
    for L, p in lines.items():
        if p is None or p < .25: continue
        bk = (P.get(f"{norm(r['player'])}|{r['market']}|{L}") or {}).get('books', {})
        best = max(((b, int(o)) for b, o in bk.items() if b in OK and o is not None and -250 <= int(o) <= 1500), key=lambda t: dec(t[1]), default=None)
        if not best: continue
        k = (r['player'], r['market'], L)
        cand = dict(player=r['player'], team=r.get('team'), game=r.get('game'), sport=r.get('sport', 'NHL'), market=r['market'], line=L, p=float(p), book=best[0], price=best[1], key=r.get('key'))
        if k not in legs or dec(cand['price'])*cand['p'] > dec(legs[k]['price'])*legs[k]['p']: legs[k] = cand
TIERS = [(300, 599), (600, 999), (1000, 1499), (1500, 2499), (2500, 3499), (3500, 5000)]
out_all, nlegs = [], {}
for SP in ('NHL', 'NBA'):
    L_ = sorted((x for x in legs.values() if x['sport'] == SP), key=lambda x: -x['p']*dec(x['price'])); nlegs[SP] = len(L_)
    pool3, pool4, pool5 = L_[:40], L_[:25], L_[:18]
    cands = []
    for n, pool in ((2, pool3), (3, pool3), (4, pool4), (5, pool5)):
        for c in combinations(pool, n):
            if len({x['game'] for x in c}) < n or len({x['player'] for x in c}) < n: continue
            d = 1; pc = 1
            for x in c: d *= dec(x['price']); pc *= x['p']
            o = amer(d)
            if 300 <= o <= 5000: cands.append((pc*d, pc, o, c))
    cands = [t for t in cands if t[0] >= 1.0] or cands
    cands.sort(key=lambda t: (-t[1], -t[0]))
    out, use = [], {}
    def take(c, val, pc, o):
        ids = [(x['player'], x['market'], x['line']) for x in c]
        if any(use.get(i, 0) >= 2 for i in ids): return False
        for i in ids: use[i] = use.get(i, 0) + 1
        out.append(dict(sport=SP, odds=o, p=round(pc, 3), needs=round(1/dec(o), 3), ret=round(val, 2),
                        legs=[dict(player=x['player'], team=x['team'], sport=x['sport'], market=x['market'], line=x['line'], book=x['book'], price=x['price'], p=round(x['p'], 3), key=x['key']) for x in c]))
        return True
    for lo, hi in TIERS:
        for val, pc, o, c in cands:
            if lo <= o <= hi and take(c, val, pc, o): break
    for val, pc, o, c in cands:
        if len(out) >= 7: break
        if not any(x['odds'] == o and x['p'] == round(pc, 3) for x in out): take(c, val, pc, o)
    out.sort(key=lambda x: x['odds']); out_all += out
json.dump(dict(date=D, books=list(OK), parlays=out_all, legs_found=sum(nlegs.values()), legs_by_sport=nlegs), open('lsparlays.json', 'w'))
print(f"Long-shot parlays (FanDuel only, one league each): NHL {sum(1 for x in out_all if x['sport']=='NHL')} · NBA {sum(1 for x in out_all if x['sport']=='NBA')} (legs NHL {nlegs['NHL']} / NBA {nlegs['NBA']})")
for x in out_all:
    print(f"  {x['sport']} {len(x['legs'])}-leg +{x['odds']} · bot {x['p']:.0%} (needs {x['needs']:.0%}): " + ' + '.join(f"{l['player']} o{l['line']} {l['market']} FD {l['price']:+d}" for l in x['legs']))

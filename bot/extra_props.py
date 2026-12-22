"""Extra props + more long shots (user 2026-11-27). Run right after the builders (step 4), before adjust.py.
Usage: python3 extra_props.py <parlay_lines output json> nba_season_logs.txt extra_logs.json out_v6.json out_nba.json <YYYY-MM-DD>
Adds rows (overs only) for players already on tonight's list:
  NBA combos  PR (Pts+Reb), PA (Pts+Ast), RA (Reb+Ast) — from this season's NBA game logs + the book's main line
  NHL         Blocks (blocked shots), PPP (power-play points) — from extra_logs.json {"Player|Blocks": [{d, h, opp, v}], "Player|PPP": [...]}
  LONG SHOTS  every alternate line a book prices at +150..+1500 above a player's main line (any market), with the bot's chance at that line;
              kept when the chance is within 3 pts of what the price needs (ls_cover = it beats the price). Max 2 per player-market, 80 total.
Chance = negative binomial on recency-weighted games (0.88^age), shrunk toward the player's average with the weight of 4 games.
New rows carry the same team / opponent / venue / game fields as the player's existing row, so context.py and edge.py treat them like any other."""
import json, sys, math, re, unicodedata
ffeed, flogs, fextra, f6, fnba, D = sys.argv[1:7]
def load(f):
    try: return json.load(open(f))
    except Exception: return None
feed, extra, o6, onba = load(ffeed) or {}, load(fextra) or {}, load(f6), load(fnba)
def rows_of(o): return (o.get('rows') if isinstance(o, dict) else o) if o is not None else []
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or '')
    n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return re.sub(r'\s+', ' ', n).strip()
impl = lambda o: 100/(o + 100) if o > 0 else -o/(-o + 100)
dec = lambda o: 1 + (o/100 if o > 0 else 100/-o)
amer = lambda p: round(-100*p/(1 - p)) if p >= .5 else round(100*(1 - p)/p)
P, MAIN = feed.get('prices', {}), feed.get('main', {})
def books(player, mkt, L): return ((P.get(f"{norm(player)}|{mkt}|{float(L)}") or {}).get('books') or {})
def best(bk, lo=-250, hi=1500):
    xs = [(b, int(o)) for b, o in bk.items() if o is not None and lo <= int(o) <= hi]
    return max(xs, key=lambda t: dec(t[1])) if xs else None
def nb_over(vals, L):
    if len(vals) < 5: return None, None
    w = [.88**i for i in range(len(vals))]; sw = sum(w); m = sum(a*b for a, b in zip(w, vals))/sw; avg = sum(vals)/len(vals)
    mu = (sw*m + 4*avg)/(sw + 4); var = max(sum(a*(b - m)**2 for a, b in zip(w, vals))/sw, mu, .01); k = int(math.floor(L)); mu = max(mu, .01)
    if var <= mu*1.05: s = sum(math.exp(-mu + i*math.log(mu) - math.lgamma(i + 1)) for i in range(k + 1))
    else:
        r = mu*mu/(var - mu); p = r/(r + mu); pm = p**r; s = 0.0
        for i in range(k + 1): s += pm; pm *= (i + r)/(i + 1)*(1 - p)
    return max(.01, min(.99, 1 - s)), mu
# NBA season logs: {norm: [(date, H|R, OPP, min, pts, reb, ast, tpm)]} most recent first
LOGS, cur = {}, None
try:
    for ln in open(flogs, encoding='utf-8'):
        ln = ln.strip()
        if not ln or ln.startswith('# '): continue
        if ln.startswith('#'): cur = norm(ln[1:]); LOGS.setdefault(cur, []); continue
        p = ln.split(',')
        if cur and len(p) >= 8:
            try: LOGS[cur].append((p[0], p[1], p[2], float(p[3]), float(p[4]), float(p[5]), float(p[6]), float(p[7])))
            except ValueError: pass
except Exception: pass
COMBO = {'PR': (4, 5), 'PA': (4, 6), 'RA': (5, 6)}
def mkrow(base, mkt, L, p, mu, rec, bk, ladder=False):
    b = best(bk); o = b[1] if b else None
    r = {k: base.get(k) for k in ('date', 'sport', 'player', 'player_id', 'team', 'opp', 'game', 'home', 'away', 'start', 'venue', 'core', 'dvp_pos', 'dvp_rank', 'b2b', 'tough',
                                     'min_l5', 'min_season', 'min_l3', 'stats', 'pp1', 'role_up', 'new_starter', 'mins_down', 'blowout_risk', 'questionable', 'tier') if base.get(k) is not None}
    vs = [q['v'] for q in rec]; l10, l5, ty = vs[:10], vs[:5], [q['v'] for q in rec if not q.get('ly')]
    r.update(market=mkt, line=L, side='Over', model_pct=round(p, 3), p_over=round(p, 3), p_under=round(1 - p, 3), fair_odds=amer(p), proj=round(mu, 2), recent=rec[:20],
             l10_hits=sum(v > L for v in l10), l10_n=len(l10), last5_hits=sum(v > L for v in l5), last5_n=len(l5), ty_hits=sum(v > L for v in ty), ty_n=len(ty),
             key=f"{D}_{base['player']}_{mkt}_{L}".replace(' ', '_'), line_source='book', extra=True)
    if o is not None:
        r.update(price_used=o, best_book=b[0], n_books=len(bk), price_source='book'); r['edge_score'] = round(p - impl(o), 3)
        r['skip'] = p <= impl(o); r['band'] = 'Steady' if o <= -111 else 'Value'
    r['confidence'] = 'High' if p >= .62 else 'Medium' if p >= .55 else 'Low'
    if ladder: r.update(ladder_option=True, long_shot=True, ls_cover=bool(o is not None and p >= impl(o)))
    return r
new6, newn, cnt = [], [], dict(combo=0, nhl=0, longshot=0)
base_by = {}
for r in rows_of(o6) + rows_of(onba):
    if r.get('date') == D and r.get('side', 'Over') == 'Over' and not r.get('ladder_option'): base_by.setdefault((r.get('sport') or 'NHL', r['player']), r)
# NBA combos
for (sp, pl), base in base_by.items():
    if sp != 'NBA': continue
    lg = LOGS.get(norm(pl)) or []
    for mkt, (i, j) in COMBO.items():
        L = MAIN.get(f"{norm(pl)}|{mkt}")
        if L is None: continue
        rec = [{'v': x[i] + x[j], 'd': x[0], 'h': 1 if x[1] == 'H' else 0, 'opp': x[2]} for x in lg[:20]]
        p, mu = nb_over([q['v'] for q in rec], float(L))
        if p is None: continue
        newn.append(mkrow(base, mkt, float(L), p, mu, rec, books(pl, mkt, L))); cnt['combo'] += 1
# NHL blocks / power-play points
for (sp, pl), base in base_by.items():
    if sp != 'NHL': continue
    for mkt in ('Blocks', 'PPP'):
        L = MAIN.get(f"{norm(pl)}|{mkt}")
        if L is None:   # NHL books often post only one side: take the most common priced line
            ks = [float(k.split('|')[2]) for k in P if k.startswith(f"{norm(pl)}|{mkt}|")]
            L = min(ks) if ks else None
        if L is None: continue
        rec = [q for q in (extra.get(f"{pl}|{mkt}") or []) if isinstance(q, dict) and q.get('v') is not None]
        p, mu = nb_over([float(q['v']) for q in rec], float(L))
        if p is None: continue
        new6.append(mkrow(base, mkt, float(L), p, mu, rec, books(pl, mkt, L))); cnt['nhl'] += 1
# Long shots: priced alternate lines above every main / extra row
allrows = [r for r in rows_of(o6) + rows_of(onba) + new6 + newn if r.get('date') == D and r.get('side', 'Over') == 'Over' and not r.get('ladder_option') and r.get('market') != 'Saves']
have = {(r['player'], r['market'], float(r['line'])) for r in rows_of(o6) + rows_of(onba) + new6 + newn}
ls = []
for r in allrows:
    rc = r.get('recent') or []
    if isinstance(rc, str):
        try: rc = json.loads(rc)
        except Exception: rc = []
    rec = [q for q in rc if isinstance(q, dict) and q.get('v') is not None]
    vals = [float(q['v']) for q in rec]
    if len(vals) < 5: continue
    pre = f"{norm(r['player'])}|{r['market']}|"; L0 = float(r['line']); got = []
    for k in P:
        if not k.startswith(pre): continue
        try: L = float(k.split('|')[2])
        except Exception: continue
        if L <= L0 or (r['player'], r['market'], L) in have: continue
        b = best((P[k] or {}).get('books') or {}, 150, 1500)
        if not b: continue
        p, mu = nb_over(vals, L)
        if p is None or p < impl(b[1]) - .03 or p < .07: continue
        got.append((p - impl(b[1]), L, p, mu))
    for e, L, p, mu in sorted(got, reverse=True)[:2]:
        row = mkrow(r, r['market'], L, p, mu, rec, books(r['player'], r['market'], L), ladder=True)
        ls.append((e, r.get('sport') or 'NHL', row))
ls.sort(key=lambda t: -t[0])
for e, sp, row in ls[:80]:
    (newn if sp == 'NBA' else new6).append(row); cnt['longshot'] += 1
def put(o, f, xs):
    if o is None: return
    if isinstance(o, dict): o.setdefault('rows', []); o['rows'] += xs
    else: o += xs
    json.dump(o, open(f, 'w'))
put(o6, f6, new6); put(onba, fnba, newn)
print(f"extra props: NBA combos {cnt['combo']} · NHL blocks/PPP {cnt['nhl']} · long-shot alt lines {cnt['longshot']} (+150..+1500)")

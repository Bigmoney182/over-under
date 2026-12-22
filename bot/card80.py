"""80% Card (user 2026-11-05). Usage: python3 card80.py rows_tagged.json rows_out.json <YYYY-MM-DD> [results.json]
Floor-based picks: for each player/market, the HIGHEST line (main line or a ladder line) he cleared in >=85% of his last 8-20 games
(Laplace-adjusted chance >=80%), his 2nd-worst game above the line, minutes-safe, tonight's home/road and arena split shown at that line.
Tags rows with card80 = {line, h, n, p, price, real, home: [h, n], arena: [h, n], venue}; best 6 per night (one per player, max 2 per game).
Also writes prune.json: prop types (sport|market) under break-even after 50+ graded real-priced picks -> never bot bets (#6)."""
import json, sys
from collections import defaultdict
rows = json.load(open(sys.argv[1])); D = sys.argv[3]
amer = lambda p: round(-100*p/(1-p)) if p >= .5 else round(100*(1-p)/p)
impl = lambda o: 100/(o+100) if o > 0 else -o/(-o+100)

def safe(r):   # #2 minutes-safe
    if r.get('questionable') or r.get('blowout_risk') or r.get('mins_down') or r.get('rest_risk'): return False
    if r.get('sport') == 'NBA':   # user 2026-11-05: back-to-backs OK for heavy-minutes players (NBA 30+ min L5, NHL 18+ TOI)
        m5, ms = r.get('min_l5'), r.get('min_season')
        return bool(m5 and m5 >= (30 if r.get('b2b') else 24) and (not ms or abs(m5 - ms) <= 4))
    t = r.get('min_l3') or (r.get('stats') or {}).get('toi_avg') or 0
    return t >= (18 if r.get('b2b') else 15) and r.get('tier') != 'depth'

def lines_for(r):
    out = {float(r['line']): (r.get('price_used') if r.get('best_book') else None)}
    for x in r.get('ladder') or []:
        if x.get('line') is not None and float(x['line']) <= float(r['line']) + 2: out.setdefault(float(x['line']), x.get('book'))
    return out

cands = []
for r in rows:
    if r.get('date') != D or r.get('side', 'Over') != 'Over' or r.get('ladder_option') or r.get('market') in ('Goals', 'Saves'): continue
    if not safe(r): continue
    g = [x for x in (r.get('recent') or []) if x.get('v') is not None][:20]
    if len(g) < 8: continue
    home = r.get('venue') == 'Home'
    best = None
    for L, bk in sorted(lines_for(r).items(), reverse=True):
        vals = [x['v'] for x in g]; h = sum(v > L for v in vals); n = len(vals)
        p = (h + 1)/(n + 2)
        if h/n < .85 or p < .8 or sorted(vals)[1] <= L: continue
        hv = [x['v'] for x in g if bool(x.get('h')) == home]; ar = [x['v'] for x in g if (x.get('h') if home else (not x.get('h') and x.get('opp') == r.get('opp')))]
        real = bk is not None and abs(bk) >= 100
        if not real or not (-110 <= bk <= -100 or 100 <= bk <= 400): continue   # user 2026-11-05: only real book prices -110..+400
        best = dict(line=L, h=h, n=n, p=round(p, 3), price=(int(bk) if real else amer(p)), real=real, venue=('Home' if home else 'Road'),
                    home=[sum(v > L for v in hv), len(hv)], arena=[sum(v > L for v in ar), len(ar)])
        break
    if best and not (best['home'][1] >= 3 and best['home'][0]/best['home'][1] < .67): cands.append((r, best))   # weak at tonight's venue -> out

cands.sort(key=lambda c: (-c[1]['p'], -c[1]['n'], -(c[0].get('model_pct') or 0)))
seen, per_game, card = set(), defaultdict(int), []
for r, b in cands:
    if r['player'] in seen or per_game[r.get('game')] >= 2: continue
    seen.add(r['player']); per_game[r.get('game')] += 1; card.append((r, b))
    if len(card) >= 6: break
keys = {r['key']: b for r, b in card}
for r in rows:
    if r.get('date') == D: r.pop('card80', None)
    if r['key'] in keys: r['card80'] = keys[r['key']]

prune = {}
if len(sys.argv) > 4:   # #6 auto-prune from graded results
    G = defaultdict(list); GL = defaultdict(lambda: defaultdict(list))
    for x in json.load(open(sys.argv[4])):
        if x.get('result') not in ('Hit', 'Miss') or x.get('side', 'Over') != 'Over' or x.get('ladder_option'): continue
        o = x.get('fanduel_odds') or x.get('novig_odds') or (x.get('price_used') if x.get('best_book') else None)
        if o and abs(o) >= 100 and o <= 1500:
            kk = (x.get('sport') or 'NHL') + '|' + x['market']; G[kk].append((x['result'] == 'Hit', impl(o))); GL[kk][float(x['line'])].append((x['result'] == 'Hit', impl(o)))
    for k, v in G.items():
        if len(v) >= 50:
            hr = sum(a for a, _ in v)/len(v); be = sum(b for _, b in v)/len(v)
            if hr < be:
                # user 2026-11-09: keep winning LINES inside a losing type (e.g. NBA Rebounds 5.5) - 30+ picks at or above break-even
                ex = sorted(L for L, w in GL[k].items() if len(w) >= 30 and sum(a for a, _ in w)/len(w) >= sum(b for _, b in w)/len(w))
                prune[k] = dict(hit=round(hr, 3), needs=round(be, 3), n=len(v), exempt_lines=ex)
json.dump(prune, open('prune.json', 'w'))
# user 2026-11-09: tag tonight's rows in losing (pruned) prop types so the page keeps them out of Best + Cards (still browsable in Games)
for r in rows:
    if r.get('date') != D: continue
    k = (r.get('sport') or 'NHL') + '|' + r.get('market', '')
    if k in prune and float(r.get('line') or 0) not in prune[k].get('exempt_lines', []) and not (k == 'NHL|SOG' and float(r.get('line') or 0) >= 2.5): r['pruned'] = True
    else: r.pop('pruned', None)
json.dump(rows, open(sys.argv[2], 'w'))
# #4 parlays: 2 and 3 legs from DIFFERENT games, best combined chance
from itertools import combinations
dec = lambda o: 1 + (o/100 if o > 0 else 100/-o)
pars = []
for k in (2, 3):
    best = None
    for c in combinations(card, k):
        if len({r.get('game') for r, _ in c}) < k: continue
        pc = 1
        for _, b in c: pc *= b['p']
        if not best or pc > best[0]: best = (pc, c)
    if best:
        d_ = 1
        for _, b in best[1]: d_ *= dec(b['price'])
        pars.append(dict(legs=[f"{r['player']} {r['market']} over {b['line']}" for r, b in best[1]], keys=[r['key'] for r, _ in best[1]], p=round(best[0], 3),
                         odds=round((d_ - 1)*100) if d_ >= 2 else round(-100/(d_ - 1)), real=all(b['real'] for _, b in best[1])))
lab = lambda r: {'Points': 'PTS', 'Assists': 'AST', 'SOG': 'SOG', 'Rebounds': 'REB', 'Threes': '3PM', 'PRA': 'PRA', 'Goals': 'G'}.get(r['market'], r['market'])
json.dump(dict(lines=[f"{r['player']} O{b['line']} {lab(r)} · {b['h']}/{b['n']} · {b['venue'].lower()} {b['home'][0]}/{b['home'][1]} · arena {b['arena'][0]}/{b['arena'][1] or '–'} · {('FD ' if b['real'] else 'fair ')}{b['price']:+d}" for r, b in card],
               parlays=[f"{len(x['legs'])}-leg: " + ' + '.join(x['legs']) + f" · {x['p']:.0%} · {'' if x['real'] else 'fair '}{x['odds']:+d}" for x in pars]), open('card80.json', 'w'))
print(f"80% Card: {len(card)} picks · pruned types: {', '.join(k + ('' if not v['exempt_lines'] else ' (kept lines ' + ', '.join(str(x) for x in v['exempt_lines']) + ')') for k, v in prune.items()) or 'none'}")
for r, b in card:
    print(f"  {r['player']} ({r['team']}) {r['market']} over {b['line']} · {b['h']}/{b['n']} · {b['venue'].lower()} {b['home'][0]}/{b['home'][1]} · arena {b['arena'][0]}/{b['arena'][1]} · {'FD ' if b['real'] else 'fair '}{b['price']:+d}")

"""Top players from the results tracker (user 2026-11-30): the 15 players per sport most on the plus side (10+ graded overs, $1 profit > 0 on real prices, most profit first),
same idea as the results page Players tab "Most profit", both sports. The props page shows the ones playing tonight with their props.
Usage: python3 toppl.py results_current.json toppl.json <YYYY-MM-DD>"""
import json, sys
rows = json.load(open(sys.argv[1])); rows = rows.get('rows', rows) if isinstance(rows, dict) else rows
D = sys.argv[3] if len(sys.argv) > 3 else ''
def priced(r):
    o = r.get('fanduel_odds') if r.get('fanduel_odds') is not None else r.get('novig_odds') if r.get('novig_odds') is not None else r.get('price_used')
    real = r.get('fanduel_odds') is not None or r.get('novig_odds') is not None or (r.get('best_book') and r.get('best_book') not in ('Polymarket', 'Kalshi'))
    try: o = float(o)
    except (TypeError, ValueError): return None
    return o if real and abs(o) >= 100 and o <= 1500 else None
P = {}
for r in rows:
    if r.get('side', 'Over') != 'Over' or r.get('result') not in ('Hit', 'Miss'): continue
    k = (r.get('sport') or 'NHL', r['player']); p = P.setdefault(k, {'h': 0, 'm': 0, 'pr': 0.0, 'team': r.get('team'), 'last': '', 'mk': {}})
    hit = r['result'] == 'Hit'; p['h'] += hit; p['m'] += not hit
    if r.get('date', '') >= p['last']: p['last'], p['team'] = r.get('date', ''), r.get('team') or p['team']
    o = priced(r)
    if o is not None: p['pr'] += (o / 100 if o > 0 else 100 / -o) if hit else -1
    q = p['mk'].setdefault(r['market'], [0, 0]); q[0] += hit; q[1] += 1
out = []
for (sp, pl), p in P.items():
    n = p['h'] + p['m']
    if n < 10: continue
    mk = sorted([(m, h, t) for m, (h, t) in p['mk'].items() if t >= 4], key=lambda x: (-x[1] / x[2], -x[2]))
    out.append({'player': pl, 'sport': sp, 'team': p['team'], 'h': p['h'], 'm': p['m'], 'hr': round(p['h'] / n, 3), 'profit': round(p['pr'], 2),
                'best': [{'market': m, 'h': h, 'n': t} for m, h, t in mk[:3]]})
out = [x for x in out if x['profit'] > 0]   # 2026-11-30 (user): only players on the plus side ($1 profit on real prices)
out.sort(key=lambda x: (-x['profit'], -x['hr']))
top = []   # 2026-11-30 (user): top 15 per sport (NHL + NBA)
for sp in ('NHL', 'NBA'):
    xs = [x for x in out if x['sport'] == sp][:15]
    for i, x in enumerate(xs): x['rank'] = i + 1
    top += xs
json.dump({'date': D, 'players': top, 'pool': len(out)}, open(sys.argv[2], 'w'))
print("toppl: " + " · ".join(f"{sp} top {sum(x['sport'] == sp for x in top)} of {sum(x['sport'] == sp for x in out)} on the plus side (#1 " + next((f"{x['player']} {x['h']}-{x['m']} +${x['profit']}" for x in top if x['sport'] == sp), '—') + ")" for sp in ('NHL', 'NBA')))

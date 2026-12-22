"""Tag tonight's rows cons_tag=True (Consistent tab: per team the 3-4 best repeat hitters) and card65=True (styles that hit 65%+ for the bot).
Same rules as the page's Consistent tab (user 2026-10-30). Usage: python3 consistent.py rows_in.json rows_out.json DATE
2026-11-12 (user): NHL only — NBA Consistent hit 49%, so NBA rows are no longer tagged."""
import json, sys
rows = json.load(open(sys.argv[1])); D = sys.argv[3]
def rate(h, n): return (h or 0)/n if n else None
def role(r): return ((r.get('stats') or {}).get('toi_avg') or 0) >= 18 or bool(r.get('pp1')) if r.get('sport', 'NHL') == 'NHL' else r.get('core') is not False
def card65(r):
    if r.get('sport', 'NHL') != 'NHL' or (r.get('model_pct') or 0) < .6: return False
    l10 = rate(r.get('l10_hits'), r.get('l10_n')) or 0
    return ((r['market'] == 'Points' and r['line'] == .5 and role(r) and (r['venue'] == 'Home' or l10 >= .7)) or
            (r['market'] == 'SOG' and r['line'] == 1.5 and r['venue'] == 'Home' and float(r.get('proj') or 0) >= 2.8 and l10 >= .6) or
            (r['venue'] == 'Home' and l10 >= .6 and r['market'] in ('Points', 'SOG')))
def score(r):
    l10, l5, sz = rate(r.get('l10_hits'), r.get('l10_n')), rate(r.get('last5_hits'), r.get('last5_n')), rate(r.get('ty_hits'), r.get('ty_n'))
    a = l10 if l10 is not None else (l5 or 0); b = l5 if l5 is not None else (l10 or 0); c = sz if sz is not None else (l10 or 0)
    return .4*a + .25*b + .15*c + .2*(r.get('model_pct') or 0) + (.05 if card65(r) else 0) - (.06 if r.get('sport', 'NHL') == 'NHL' and r['market'] == 'SOG' and r['venue'] == 'Road' else 0)
MK = {'NHL': ('Points', 'SOG', 'Assists'), 'NBA': ('Points', 'Rebounds', 'Assists', 'PRA', 'Threes')}
best = {}
for r in rows:
    r.pop('cons_tag', None); r.pop('card65', None)
    if r.get('cons') is True: r.pop('cons')   # old tag; cons is the red-flags list
    if r.get('date') != D: continue
    sp = r.get('sport', 'NHL'); n = r.get('l10_n') or r.get('last5_n') or 0
    if sp == 'NBA': continue   # 2026-11-12 (user): Consistent is NHL only for now (NBA 49%)
    hr = rate(r.get('l10_hits'), r.get('l10_n')); hr = hr if hr is not None else rate(r.get('last5_hits'), r.get('last5_n'))
    if r.get('side', 'Over') != 'Over' or r.get('ladder_option') or r.get('info_only') or r.get('result') == 'Void' or r['market'] not in MK[sp] or not role(r): continue
    if n < 5 or (hr or 0) < .6 or (r.get('model_pct') or 0) < .5: continue
    if not (r.get('best_book') or r.get('line_source') == 'book' or (sp == 'NHL' and ((r['market'] in ('Points', 'Assists') and r['line'] == .5) or (r['market'] == 'SOG' and r['line'] == 1.5)))): continue
    k = (sp, r['player'])
    if k not in best or score(r) > score(best[k]): best[k] = r
team = {}
for r in best.values(): team.setdefault((r.get('sport', 'NHL'), r['team']), []).append(r)
n = c = 0
for xs in team.values():
    for r in sorted(xs, key=score, reverse=True)[:6]:   # user 2026-10-30: up to 5-6 per team
        r['cons_tag'] = True; n += 1
        if card65(r): r['card65'] = True; c += 1
json.dump(rows, open(sys.argv[2], 'w')); print(n, 'consistent;', c, 'on the 65% Card')

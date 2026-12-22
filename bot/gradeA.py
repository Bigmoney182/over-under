"""Grade A self-check (user 2026-11-12 #6). Usage: python3 gradeA.py results.json rows_80.json <YYYY-MM-DD>
Re-grades every graded real-priced over: A = bot >= MIN and beats the price by 5+ pts. If Grade A has 50+ picks and hits under 65%,
MIN goes up by 0.03 per 2 points short (max 0.80). Writes ga.json {min, hit, n} and stamps tonight's rows gradeA_min (the page uses it)."""
import json, sys
R = json.load(open(sys.argv[1])); rows = json.load(open(sys.argv[2])); D = sys.argv[3]
impl = lambda o: 100/(o + 100) if o > 0 else -o/(-o + 100)
def price(x):
    o = x.get('fanduel_odds') or x.get('novig_odds') or (x.get('price_used') if x.get('best_book') else None)
    return o if o and abs(o) >= 100 and o <= 1500 else None
A = [x for x in R if x.get('result') in ('Hit', 'Miss') and x.get('side', 'Over') == 'Over' and price(x) and (x.get('model_pct') or 0) >= .65 and (x.get('model_pct') or 0) - impl(price(x)) >= .05]
n = len(A); hit = sum(x['result'] == 'Hit' for x in A)/n if n else None
mn = .65
if n >= 50 and hit < .65: mn = min(.80, .65 + .03*round((.65 - hit)/.02 + .5))
json.dump(dict(min=round(mn, 3), hit=round(hit, 3) if hit is not None else None, n=n), open('ga.json', 'w'))
for r in rows:
    if r.get('date') == D: r['gradeA_min'] = round(mn, 3)
json.dump(rows, open(sys.argv[2], 'w'))
print(f"Grade A: {hit if hit is None else round(hit*100)}% over {n} picks -> A needs {mn:.0%}")

"""List cut (user 2026-11-27, #6): prop types that keep missing drop off the list, not just out of bets.
Usage: python3 listprune.py results_current.json rows_80.json <YYYY-MM-DD>
A sport|market (overs, main lines — ladder long shots excluded) with 40+ graded picks hitting under 55% is cut: tonight's rows of that type get list_cut=true
(the page hides them everywhere except the player's own chart and search). It comes back on its own once it climbs to 55%+.
New prop types (fewer than 40 graded picks) are never cut. Prints the cut list."""
import json, sys
fr, frows, D = sys.argv[1:4]
res = json.load(open(fr)); res = (res.get('rows') if isinstance(res, dict) else res) or []
rows = json.load(open(frows)); lst = (rows.get('rows') if isinstance(rows, dict) else rows) or []
st = {}
for r in res:
    if r.get('result') not in ('Hit', 'Miss') or r.get('side', 'Over') != 'Over' or r.get('ladder_option'): continue
    k = (r.get('sport') or 'NHL') + '|' + r.get('market', '')
    h, n = st.get(k, (0, 0)); st[k] = (h + (r['result'] == 'Hit'), n + 1)
cut = {k: (h, n) for k, (h, n) in st.items() if n >= 40 and h/n < .55}
c = 0
for r in lst:
    if r.get('date') != D: continue
    k = (r.get('sport') or 'NHL') + '|' + r.get('market', '')
    if k in cut and not r.get('ladder_option'): r['list_cut'] = True; c += 1
    elif 'list_cut' in r: r.pop('list_cut')
json.dump(rows, open(frows, 'w'))
print(f"list cut: {c} rows hidden · " + ("; ".join(f"{k} {h}/{n} ({h/n:.0%})" for k, (h, n) in sorted(cut.items())) or "no prop type under 55% after 40 picks"))

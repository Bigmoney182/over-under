"""Weekly auto-calibration (user 2026-10-27 "change all ideas"). Run in the Thursday results run.
Usage: python3 calibrate.py results.json calib.json
For each sport|market|line-group, compare graded overs' hit rate with their average model chance (rows from the current models only:
NHL model >= v12, NBA model nba-v5 or newer). shift = (hit - expected) * n/(n+100), clipped to +-0.08; groups with < 30 graded picks get 0.
Line groups: NHL Points/Assists/Goals "0.5"/"1.5+", SOG "1.5"/"2.5+"; NBA every market "all". The builders add the group shift.
2026-11-12 (user #6): also "fine" shifts per sport|market|line|venue (40+ graded picks): the miss left over after the group shift,
scaled n/(n+150), clipped +-0.05 — applied by adjust.py after the builders. Fix: NBA models nba-v7.x now count (they were skipped).
"""
import json, sys
from collections import defaultdict
rows = json.load(open(sys.argv[1])); rows = rows if isinstance(rows, list) else rows.get('rows', rows)
def cur(r):
    m = str(r.get('model') or '')
    if r.get('sport') == 'NBA':
        try: return float(m.replace('nba-v', '').split('.')[0]) >= 5
        except ValueError: return False
    try: return float(m.lstrip('v')) >= 12
    except ValueError: return False
def grp(r):
    sp = r.get('sport') or 'NHL'; m = r['market']; L = float(r['line'])
    if sp == 'NBA': return f"NBA|{m}|all"
    if m == 'SOG': return f"NHL|SOG|{'1.5' if L <= 1.5 else '2.5+'}"
    return f"NHL|{m}|{'0.5' if L <= .5 else '1.5+'}"
G = defaultdict(list); F = defaultdict(list)
for r in rows:
    if r.get('side', 'Over') != 'Over' or r.get('result') not in ('Hit', 'Miss') or r.get('market') == 'Saves' or not cur(r): continue
    G[grp(r)].append(r); F[f"{r.get('sport') or 'NHL'}|{r['market']}|{float(r['line'])}|{r.get('venue')}"].append(r)
out = {"_note": "shift added to model chance per group; fine = per line + venue, applied by adjust.py; refit every Thursday", "groups": {}, "fine": {}}
for g, rs in sorted(G.items()):
    n = len(rs); hit = sum(r['result'] == 'Hit' for r in rs)/n; exp = sum(float(r['model_pct']) for r in rs)/n
    sh = 0.0 if n < 30 else max(-.08, min(.08, (hit - exp)*n/(n + 100)))
    out["groups"][g] = dict(n=n, hit=round(hit, 3), expected=round(exp, 3), shift=round(sh, 3))
for k, rs in sorted(F.items()):
    n = len(rs)
    if n < 40: continue
    sp, m, L, v = k.split('|'); gs = out["groups"].get(grp(dict(sport=sp, market=m, line=L)), {}).get('shift', 0)
    hit = sum(r['result'] == 'Hit' for r in rs)/n; exp = sum(float(r['model_pct']) for r in rs)/n
    sh = max(-.05, min(.05, ((hit - exp) - gs)*n/(n + 150)))
    if abs(sh) >= .005: out["fine"][k] = dict(n=n, hit=round(hit, 3), expected=round(exp, 3), shift=round(sh, 3))
json.dump(out, open(sys.argv[2], 'w'), indent=1)
for g, v in out["groups"].items(): print(f"{g}: n{v['n']} hit {v['hit']:.0%} exp {v['expected']:.0%} shift {v['shift']:+.3f}")
print(f"fine (line + venue) shifts: {len(out['fine'])}")

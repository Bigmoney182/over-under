"""TOP 4 PER TEAM (user 2026-12-10): keep only each team's 4 best players on tonight's list.
  python3 top4.py out_v6.json out_nba.json [alerts.json] [toppl.json] [N=4]
"Best" = a mix (user's pick): rank by ROLE (usual minutes / ice time, PP1, core, starter), then if a
proven TOP PLAYER (row top_player=true or in toppl.json) on that team is outside the 4, he replaces
the 4th. Teammates flagged in alerts.json (key player out -> teammate steps up) are ADDED on top.
Every prop row of a kept player stays; all other rows are dropped. Edits both files in place.
Run after otherbooks.py (5e2) and before unders.py (5f), so unders, tags, cards, parlays and bets
all come from the same short list."""
import json, sys

def load(p):
    d = json.load(open(p)); return d, (d['rows'] if isinstance(d, dict) else d)

def num(v):
    try: return float(v)
    except (TypeError, ValueError): return 0.0

def role(rs):
    """Role + production: NHL = 20 x points per game + 0.3 x usual TOI (+3 PP1); NBA = points per game + 0.5 x
    usual minutes (+3 starter). +2 core. A player with only extra (more_option) rows loses 5."""
    r = max(rs, key=lambda x: num(x.get('min_usual')) or num(x.get('min_proj')) or num(x.get('min_l3')))
    m = num(r.get('min_usual')) or num(r.get('min_proj')) or num(r.get('min_l3'))
    pts = max([num(x.get('avg')) for x in rs if x.get('market') == 'Points'] or [0])
    nhl = (rs[0].get('sport') or 'NHL') == 'NHL'
    sc = (20 * pts + 0.3 * m + (3 if any(x.get('pp1') for x in rs) else 0)) if nhl else \
         (pts + 0.5 * m + (3 if any(x.get('starter') or x.get('new_starter') for x in rs) else 0))
    return sc + (2 if any(x.get('core') for x in rs) else 0) - (5 if all(x.get('more_option') for x in rs) else 0)

def main():
    a = sys.argv[1:]
    files = [p for p in a[:2]]
    alerts = a[2] if len(a) > 2 and a[2] != '-' else None
    toppl = a[3] if len(a) > 3 and a[3] != '-' else None
    N = int(a[4]) if len(a) > 4 else 4
    names = lambda s: s.strip().lower()
    stepup, tops = set(), set()
    if alerts:
        try:
            for al in json.load(open(alerts)).get('alerts', []):
                for t in al.get('teammates', []): stepup.add(names(t.get('player', '')))
        except Exception: pass
    if toppl:
        try:
            tp = json.load(open(toppl)); tp = tp.get('rows', tp) if isinstance(tp, dict) else tp
            for x in (tp if isinstance(tp, list) else []):
                tops.add(names(x.get('player', '') if isinstance(x, dict) else str(x)))
        except Exception: pass
    out = []
    for p in files:
        d, rows = load(p)
        teams = {}
        for r in rows:
            teams.setdefault((r.get('sport'), r.get('team')), {}).setdefault(r['player'], []).append(r)
        keep = set()
        for (sp, tm), pl in teams.items():
            ranked = sorted(pl, key=lambda n: -role(pl[n]))
            k = ranked[:N]
            star = [n for n in ranked[N:] if names(n) in tops or any(x.get('top_player') for x in pl[n])]
            if star and len(k) == N: k[-1] = star[0]
            keep.update(k)
            keep.update(n for n in pl if names(n) in stepup)
        new = [r for r in rows if r['player'] in keep]
        for r in new: r['top4'] = True
        if isinstance(d, dict): d['rows'] = new
        else: d = new
        json.dump(d, open(p, 'w'))
        out.append('%s: %d -> %d rows, %d -> %d players' % (p, len(rows), len(new), len({r['player'] for r in rows}), len(keep)))
    print('top4 (best %d per team + step-up teammates): ' % N + ' · '.join(out))

if __name__ == '__main__':
    main()

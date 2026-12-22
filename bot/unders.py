"""Unders (user 2026-12-04: "add an under section, keep it separate ... cover both sides"). FanDuel lines only.
Usage: python3 unders.py out_v6.json out_nba.json sgo_nhl_fd_unders.json sgo_nba_fd_unders.json <YYYY-MM-DD>   -> unders.json
Run after sanity.py. For every main-line over row with a FanDuel under price at the SAME line:
  under chance = 1 - the bot's over chance (already pulled toward FanDuel's over price by sanity.py),
  then the same market sanity cap vs FanDuel's under price (core +20 pts max, thin data +10).
  Hit counts are flipped (under = stat below the line). Reasons explain the under side.
Writes a separate list (never mixed with the overs, never bot bets yet): {date, rows:[...]} with side "Under", key "<over key>_U".
Keeps rows within 8 pts of FanDuel's price or better, best edge first, max 120 per sport."""
import json, sys, re, unicodedata
f6, fnba, fu_nhl, fu_nba, D = sys.argv[1:6]
def load(f, d=None):
    try: return json.load(open(f))
    except Exception: return d
def rows_of(o): return (o.get('rows') if isinstance(o, dict) else o) or []
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or '')
    n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n)
    return re.sub(r'\s+', ' ', n).strip()
MK = {'player_points': 'Points', 'player_rebounds': 'Rebounds', 'player_assists': 'Assists', 'player_threes': 'Threes', 'player_pts_rebs_asts': 'PRA',
      'player_points_rebounds': 'PR', 'player_points_assists': 'PA', 'player_rebounds_assists': 'RA', 'player_goals': 'Goals', 'player_shots_on_goal': 'SOG'}
impl = lambda o: 100 / (o + 100) if o > 0 else -o / (-o + 100)
amer = lambda p: round(-100 * p / (1 - p)) if p >= .5 else round(100 * (1 - p) / p)
U = {}
for sp, f in (('NHL', fu_nhl), ('NBA', fu_nba)):
    for x in load(f, []) or []:
        m = MK.get(x.get('market_key'))
        if m and x.get('under') is not None and x.get('line') is not None: U[(sp, norm(x['player']), m, float(x['line']))] = (int(x['under']), x.get('over'))
J = lambda v, d: (json.loads(v) if isinstance(v, str) else v) if v not in (None, '') else d
out = {'NHL': [], 'NBA': []}
for r in rows_of(load(f6, [])) + rows_of(load(fnba, [])):
    sp = r.get('sport') or 'NHL'
    if r.get('side', 'Over') != 'Over' or r.get('ladder_option') or r.get('info_only') or r.get('market') == 'Saves' or r.get('model_pct') is None: continue
    try: L = float(r['line'])
    except (TypeError, ValueError): continue
    hit = U.get((sp, norm(r.get('player')), r.get('market'), L))
    if not hit: continue
    uo, oo = hit
    if abs(uo) < 100: continue
    try: rc = [q for q in (J(r.get('recent'), []) or []) if isinstance(q, dict) and q.get('v') is not None]
    except Exception: rc = []
    p = 1 - float(r['model_pct']); im = impl(uo); gap = p - im
    thin = bool(r.get('more_option')) or len(rc) < 10
    soft, hard = (.06, .10) if thin else (.12, .20)
    capped = False
    if gap > soft: p = im + min(hard, soft + (gap - soft) * .25); gap = p - im; capped = True
    if gap < -.08: continue
    cnt = lambda xs: (sum(1 for q in xs if q['v'] < L), len(xs))
    l10h, l10n = cnt(rc[:10]); l5h, l5n = cnt(rc[:5]); tyh, tyn = cnt([q for q in rc if not q.get('ly')])
    hm = r.get('venue') == 'Home'; vh, vn = cnt([q for q in rc if bool(q.get('h')) == hm]); ph, pn = cnt([q for q in rc if q.get('opp') == r.get('opp')])
    why = []
    if l10n >= 5: why.append(f"Under {L} in {l10h} of his last {l10n}")
    pj = r.get('proj2') or r.get('proj')
    try:
        pj = float(pj)
        if pj < L: why.append(f"Projection {pj:.1f} is under the line")
    except (TypeError, ValueError): pass
    med = r.get('median')
    try:
        if med is not None and float(med) < L: why.append(f"Typical night (median) {float(med):g} is under {L}")
    except (TypeError, ValueError): pass
    vp = J(r.get('vs_pos'), None) if r.get('vs_pos') else None
    if isinstance(vp, dict) and vp.get('tier') == 'tough': why.append(f"{r.get('opp')} is tough vs {vp.get('grp')} ({vp.get('pct'):+d}% allowed)")
    if r.get('mins_down'): why.append('Minutes down lately')
    if r.get('blowout_risk'): why.append('Blowout risk — may sit late')
    if r.get('b2b'): why.append('Back-to-back')
    if vn >= 3 and vh / vn >= .6: why.append(f"{'Home' if hm else 'Road'}: under in {vh} of {vn}")
    ctx = []
    for c in (J(r.get('ctx'), []) or []):
        if isinstance(c, dict):
            c2 = dict(c); c2['d'] = {'up': 'down', 'down': 'up'}.get(c.get('d'), c.get('d'))
            if isinstance(c.get('x'), (int, float)): c2['x'] = -c['x']
            ctx.append(c2)
    u = {k: r.get(k) for k in ('date', 'sport', 'player', 'player_id', 'team', 'opp', 'game', 'home', 'away', 'start', 'venue', 'market', 'line', 'proj', 'proj2', 'median', 'avg',
                                'pos', 'dvp_pos', 'vs_pos', 'min_l5', 'min_l3', 'min_season', 'mins_down', 'b2b', 'blowout_risk', 'questionable', 'more_option', 'core', 'ver') if r.get(k) is not None}
    u.update(key=(r.get('key') or f"{r.get('player')}|{r.get('market')}|{L}") + '_U', side='Under', model_pct=round(p, 3), p_over=round(1 - p, 3), price_used=uo, fanduel_odds=uo,
             over_price=oo, best_book='FanDuel', fair_odds=amer(p), edge=round(gap, 3), mkt_cap=capped or None, skip=gap <= 0, bet=False, result='Pending',
             l10_hits=l10h, l10_n=l10n, last5_hits=l5h, last5_n=l5n, ty_hits=tyh, ty_n=tyn, venue_hits=vh, venue_n=vn, vs_hits=ph, vs_n=pn,
             recent=rc[:20], why=why[:4], ctx=ctx[:6], over_key=r.get('key'))
    out[sp].append({k: v for k, v in u.items() if v is not None})
rows = []
for sp in out: rows += sorted(out[sp], key=lambda x: -x['edge'])[:120]
json.dump({'date': D, 'rows': rows}, open('unders.json', 'w'), separators=(',', ':'))
n = lambda sp: [x for x in rows if x['sport'] == sp]
print(f"Unders (FanDuel): NHL {len(n('NHL'))} · NBA {len(n('NBA'))} · beating FanDuel's price: NHL {sum(1 for x in n('NHL') if x['edge'] > 0)} / NBA {sum(1 for x in n('NBA') if x['edge'] > 0)} · FanDuel under prices found {len(U)}")

"""Post-model adjustments (user 2026-11-12, ideas #1 #3 #4 #6). Run after the builders + price check, before tagging.
Usage: python3 adjust.py out_v6.json out_nba.json calib.json career.json <props files from the feed...>
For every Over row it changes model_pct (and p_over / p_under / fair_odds) in place:
  #6 fine calibration: calib.json "fine" shift for sport|market|line|venue (refit Thursdays by calibrate.py)
  #3 past seasons: players with < 20 games this season lean on their last-3-season per-game baseline (career.json), weight up to 25%
  #4 NBA blowout risk: big favorites' scoring props -0.03 (rebounds -0.02) on top of the builder's minutes cut
  #1 Pinnacle no-vig: where Pinnacle posts the same line both sides, chance = 55% bot + 45% Pinnacle's no-vig chance;
     rows get pin_fair / pin_odds / pin_gap (Pinnacle's true chance minus the chance implied by our best price; > 0 = our price is good)
A real-priced row whose new chance no longer beats its price becomes Skip. Every change is listed in row['adj']."""
import json, sys, re, math, unicodedata
from collections import defaultdict
f6, fnba, fcal, fcar = sys.argv[1:5]; props = sys.argv[5:]
def load(f):
    try: return json.load(open(f))
    except Exception: return None
o6, onba, cal, car = load(f6), load(fnba), load(fcal) or {}, load(fcar) or {}
def rows_of(o): return (o.get('rows') if isinstance(o, dict) else o) or []
MK = {'player_points': 'Points', 'player_rebounds': 'Rebounds', 'player_assists': 'Assists', 'player_threes': 'Threes', 'player_threes_made': 'Threes',
      'player_points_rebounds_assists': 'PRA', 'player_points_rebounds': 'PR', 'player_points_assists': 'PA', 'player_rebounds_assists': 'RA', 'player_blocked_shots': 'Blocks', 'player_power_play_points': 'PPP', 'player_pts_rebs_asts': 'PRA', 'player_shots_on_goal': 'SOG', 'player_goals': 'Goals'}
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or '')
    n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n)
    return re.sub(r'\s+', ' ', n).strip()
impl = lambda o: 100/(o + 100) if o > 0 else -o/(-o + 100)
amer = lambda p: round(-100*p/(1 - p)) if p >= .5 else round(100*(1 - p)/p)
# --- Pinnacle no-vig over chance per player|market|line ---
PIN = {}
for f in props:
    d = load(f) or []
    for r in d if isinstance(d, list) else []:
        if r.get('bookmaker') != 'pinnacle' or r.get('period', 'FULL') != 'FULL': continue
        m = MK.get(r.get('market_key')); o, u, L = r.get('over_price'), r.get('under_price'), r.get('line')
        if not m or o is None or u is None or L is None or (float(L) % 1) != .5: continue
        io, iu = impl(int(o)), impl(int(u))
        if io + iu <= 0: continue
        PIN[f"{norm(r.get('player'))}|{m}|{float(L)}"] = io/(io + iu)
FINE = (cal.get('fine') or {})
def pois_over(lam, L):   # P(X > L) for a count stat
    k = int(math.floor(L)); s = sum(math.exp(-lam)*lam**i/math.factorial(i) for i in range(k + 1)); return 1 - s
def norm_over(mu, sd, L): return 0.5*math.erfc((L - mu)/(sd*math.sqrt(2)))
def career_p(r):
    c = car.get(r['player']);
    if not c or not c.get('seasons'): return None
    nba = r.get('sport') == 'NBA'; m = r['market']; L = float(r['line']); vals = []
    for s in c['seasons'][:3]:
        gp = float(s.get('gp') or 0)
        if gp < 10: continue
        if nba:
            v = (float(s.get('pts', 0)) + float(s.get('reb', 0)) + float(s.get('ast', 0))) if m == 'PRA' else float(s.get({'Points': 'pts', 'Rebounds': 'reb', 'Assists': 'ast', 'Threes': 'tpm'}.get(m, 'x'), 'nan'))
        else:
            v = float(s.get({'Points': 'p', 'Goals': 'g', 'Assists': 'a', 'SOG': 'sog'}.get(m, 'x'), 'nan'))/gp
        if v == v: vals.append((gp, v))
    if not vals: return None
    cv = sum(g*v for g, v in vals)/sum(g for g, _ in vals)
    if not nba or m == 'Threes': return pois_over(cv, L) if cv > 0 else None
    sd = max(1.5, .35*cv) if m in ('Points', 'PRA') else max(1.2, .45*cv)
    return norm_over(cv, sd, L)
def games_this_season(r):
    rc = r.get('recent') or []
    if isinstance(rc, str):
        try: rc = json.loads(rc)
        except Exception: rc = []
    return sum(1 for q in rc if isinstance(q, dict) and q.get('v') is not None and not q.get('ly'))
n_pin = n_car = n_fine = n_blow = n_skip = 0
for r in rows_of(o6) + rows_of(onba):
    if r.get('side', 'Over') != 'Over' or r.get('model_pct') is None or r.get('market') == 'Saves': continue
    p = float(r['model_pct']); notes = []; sp = r.get('sport') or 'NHL'; L = float(r['line'])
    fk = f"{sp}|{r['market']}|{L}|{r.get('venue')}"
    if fk in FINE and FINE[fk].get('shift'): p += FINE[fk]['shift']; notes.append(f"calib {FINE[fk]['shift']:+.2f}"); n_fine += 1
    nty = games_this_season(r); pc = career_p(r)
    if pc is not None and nty < 20:
        w = .25*(1 - nty/20); p = (1 - w)*p + w*pc; notes.append(f"past seasons {pc:.0%} (w {w:.2f})"); n_car += 1
    if sp == 'NBA' and r.get('blowout_risk') and r['market'] in ('Points', 'PRA', 'Threes', 'Assists', 'Rebounds'):
        d = .02 if r['market'] == 'Rebounds' else .03; p -= d; notes.append(f"blowout -{d:.2f}"); n_blow += 1
    pin = PIN.get(f"{norm(r['player'])}|{r['market']}|{L}")
    if pin is not None:
        p = .55*p + .45*pin; r['pin_fair'] = round(pin, 3); r['pin_odds'] = amer(min(.97, max(.03, pin))); notes.append(f"Pinnacle {pin:.0%}"); n_pin += 1
        if r.get('best_book') and r.get('price_used'): r['pin_gap'] = round(pin - impl(int(r['price_used'])), 3)
    p = min(.97, max(.03, p))
    if notes:
        r['model_pct'] = round(p, 3); r['p_over'] = round(p, 3); r['p_under'] = round(1 - p, 3); r['fair_odds'] = amer(p); r['adj'] = notes
        if r.get('best_book') and r.get('price_used') and p <= impl(int(r['price_used'])) and not r.get('skip'):
            r['skip'] = True; n_skip += 1
            if isinstance(r.get('cons'), list): r['cons'].insert(0, "After the Pinnacle / past-season check the bot no longer beats this price — skip.")
json.dump(o6, open(f6, 'w')) if o6 is not None else None
json.dump(onba, open(fnba, 'w')) if onba is not None else None
print(f"adjust: Pinnacle {n_pin} rows ({len(PIN)} lines) · past seasons {n_car} · fine calib {n_fine} · blowout {n_blow} · new skips {n_skip}")

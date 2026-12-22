"""The bot's bet rules (from props_message.py v25): max 3 a night, Grade A at FanDuel's price, 3 of 4 signals, 7+ points over the price.
Usage: python3 bets.py out_v6.json out_nba.json   -> bets.json [{key, signals}]"""
import sys
from common import *
nhl, nba = rows_of(load(sys.argv[1], [])), rows_of(load(sys.argv[2], []))
AB = {'Goals', 'Assists', 'Points', 'SOG', 'Rebounds', 'Threes', 'PRA'}
PRUNE = load('prune.json', {}) or {}; GA = float((load('ga.json') or {}).get('min') or .65)
WIN = lambda o: o is not None and (-110 <= o <= -100 or 100 <= o <= 400)
WIN250 = lambda o: o is not None and (-250 <= o <= -100 or 100 <= o <= 400)
imp = lambda o: 100/(o + 100) if o > 0 else -o/(-o + 100)
def games_of(r): return [q for q in (r.get('recent') or []) if isinstance(q, dict) and q.get('v') is not None]
def role(r): return ((r.get('stats') or {}).get('toi_avg') or 0) >= 18 or bool(r.get('pp1'))
def cons_like(r):
    n = r.get('l10_n') or r.get('last5_n') or 0
    h = (r.get('l10_hits') or 0)/r['l10_n'] if r.get('l10_n') else ((r.get('last5_hits') or 0)/r['last5_n'] if r.get('last5_n') else 0)
    return n >= 5 and h >= .6 and (r.get('model_pct') or 0) >= .5 and r['market'] in ('Points', 'SOG', 'Assists')
def ok(r, is_nhl):
    k = ('NHL' if is_nhl else 'NBA') + '|' + r['market']; L = float(r['line']); o = r.get('price_used'); p = r.get('model_pct') or 0
    if r.get('best_book') != 'FanDuel' or r.get('skip') or r.get('no_bet') or r.get('bet') is False or r.get('info_only') or r.get('ladder_option') or r.get('extra') or r['market'] not in AB: return False
    if not (WIN250 if is_nhl else WIN)(o) or p < GA or p - imp(o) < .07: return False
    if k in PRUNE and L not in PRUNE[k].get('exempt_lines', []) and not (is_nhl and r['market'] == 'SOG' and L >= 2.5): return False
    if is_nhl:
        return r['market'] != 'Goals' and role(r) and r.get('tier') != 'depth' and not (r['market'] == 'SOG' and L == 1.5 and o < -140) and \
               ((r['market'] == 'Points' and L == .5) or cons_like(r) or (r['market'] == 'SOG' and L >= 2.5 and WIN(o)))
    return bool(r.get('core') and not r.get('more_option') and not r.get('b2b') and not r.get('venue_weak') and r.get('form_ok') and not r.get('questionable')
                and ((r['market'] == 'Rebounds' and 4.5 <= L <= 6.5) or (r['market'] == 'PRA' and r.get('dvp_pos') in ('C', 'PF'))) and len(games_of(r)) >= 8)
def signals(r):
    L = float(r['line']); s = []; hm = r.get('venue') == 'Home'
    if (r.get('l10_n') or 0) >= 5 and (r.get('l10_hits') or 0)/r['l10_n'] >= .6: s.append('6+ of last 10')
    v = [q for q in games_of(r) if bool(q.get('h')) == hm]
    if len(v) >= 3 and sum(q['v'] > L for q in v)/len(v) >= .6: s.append('good at home' if hm else 'good on the road')
    if not r.get('tough') and not (r.get('dvp_rank') and r['dvp_rank'] >= 21): s.append('matchup OK')
    if float(r.get('proj') or 0) >= L*1.1 > 0: s.append('projected well over')
    return s
c = [r for r in nhl if ok(r, True)] + [r for r in nba if ok(r, False)]
c = sorted((r for r in c if len(signals(r)) >= 3), key=lambda r: -(r['model_pct'] - imp(r['price_used'])))
out, seen, pg = [], set(), {}
for r in c:
    if r['player'] in seen or pg.get(r['game'], 0) >= 2: continue
    seen.add(r['player']); pg[r['game']] = pg.get(r['game'], 0) + 1; out.append(dict(key=r['key'], signals=signals(r)))
    if len(out) == 3: break
save('bets.json', out); print(f'bets: {len(out)}')

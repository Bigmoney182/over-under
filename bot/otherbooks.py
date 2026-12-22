"""Other books' prices on every pick (user 2026-12-09: "keep a list of each" book, FanDuel stays the only book for grades, bets and the results page).
Run right after sanity.py (step 5e). Usage: python3 otherbooks.py out_v6.json out_nba.json sgo_nba_props.json sgo_nhl_props.json [ParlayAPI props files ...]
Adds to each over row:  books = [{b, o}] other books' over prices at the SAME line, best price first (FanDuel left out),
                        best_other = {b, o} (the best of them).
Changes nothing else: model_pct, price_used, best_book, grade, skip, bet stay as sanity.py left them (FanDuel only).
A row FanDuel hasn't posted (no_fd) keeps no_fd/skip and can never be a bet; the page shows its other-book prices so the user still sees the prop."""
import json, sys, re, unicodedata
f6, fnba, *srcs = sys.argv[1:]
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or ''); n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return re.sub(r'\s+', ' ', n).strip()
def load(f):
    try: return json.load(open(f))
    except Exception: return None
def rows_of(o): return (o.get('rows') if isinstance(o, dict) else o) or []
MK = {'basketball_nba': {'player_points': 'Points', 'player_rebounds': 'Rebounds', 'player_assists': 'Assists', 'player_threes': 'Threes', 'player_pts_rebs_asts': 'PRA',
                         'player_points_rebounds_assists': 'PRA', 'player_points_rebounds': 'PR', 'player_points_assists': 'PA', 'player_rebounds_assists': 'RA'},
      'icehockey_nhl': {'player_points': 'Points', 'player_goals': 'Goals', 'player_assists': 'Assists', 'player_shots_on_goal': 'SOG', 'player_anytime_goalscorer': 'Goals',
                        'player_blocked_shots': 'Blocks', 'player_power_play_points': 'PPP'}}
SP = {'basketball_nba': 'NBA', 'icehockey_nhl': 'NHL'}
LAB = {'draftkings': 'DK', 'betmgm': 'MGM', 'caesars': 'CZR', 'williamhill_us': 'CZR', 'espnbet': 'ESPN', 'bovada': 'BOV', 'pinnacle': 'PIN', 'novig': 'NV',
       'kalshi': 'Kalshi', 'polymarket': 'Poly', 'fanatics': 'FAN', 'betrivers': 'BR', 'hardrockbet': 'HR'}
P = {}
for f in srcs:
    d = load(f); d = d if isinstance(d, list) else (d or {}).get('data') or (d or {}).get('props') or []
    for x in d:
        if not isinstance(x, dict): continue
        bk = str(x.get('bookmaker') or x.get('book') or '').lower()
        if not bk or bk == 'fanduel': continue
        sk = x.get('sport_key') or ''; m = (MK.get(sk) or {}).get(x.get('market_key'))
        if not m: continue
        L = x.get('line', x.get('point'))
        if x.get('market_key') == 'player_anytime_goalscorer': L = .5
        try: L = float(L); o = int(float(x.get('over_price', x.get('price'))))
        except (TypeError, ValueError): continue
        if abs(o) < 100 or o > 1500: continue
        k = (SP[sk], norm(x.get('player')), m, L); b = LAB.get(bk, bk.title())
        if b not in P.setdefault(k, {}) or o > P[k][b]: P[k][b] = o
o6, onba = load(f6), load(fnba); n = got = nofd_got = 0
for r in rows_of(o6) + rows_of(onba):
    if r.get('side', 'Over') != 'Over': continue
    n += 1
    try: k = (r.get('sport') or 'NHL', norm(r.get('player')), r.get('market'), float(r.get('line')))
    except (TypeError, ValueError): continue
    bs = P.get(k)
    if not bs: continue
    lst = sorted(({'b': b, 'o': o} for b, o in bs.items()), key=lambda z: -z['o'])
    r['books'] = lst; r['best_other'] = lst[0]; got += 1
    if r.get('no_fd'): nofd_got += 1
json.dump(o6, open(f6, 'w')) if o6 is not None else None
json.dump(onba, open(fnba, 'w')) if onba is not None else None
print(f"Other books: {got} of {n} picks have other-book prices ({nofd_got} of them not on FanDuel yet) · FanDuel still the only book for grades, bets and results")

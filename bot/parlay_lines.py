"""ParlayAPI -> real book lines (user 2026-10-28). Usage: python3 parlay_lines.py out.json nba_dk.json nba_pin.json nba_bov.json nba_fd.json nhl_pinbov.json nhl_fd.json
Output: {"main": {"Player|Market": line}, "prices": {"Player|Market|line": {"books": {Book: over}}}}  (player names normalized)
Main line = most common O/U line (rows with both over and under prices) across DraftKings / Pinnacle / Bovada; ties -> Pinnacle, then DraftKings.
FanDuel only posts N+ ladders in this feed: "N+ Points" at X = FanDuel over (N-0.5) at X; "Anytime Goal" = Goals over 0.5.
2026-11-13 (user): the FanDuel calls also carry Novig, Kalshi and Polymarket (same 3 credits). Their prices go into `prices`
(every line they post, alt lines included) for the long-shot parlays; they never vote on the main line."""
# 2026-11-27 (user): SportsGameOdds rows (sgo_feed.py) add DraftKings, Bovada, BetMGM, Caesars, ESPN BET, FanDuel; BetMGM/Caesars/ESPN BET are real prices but do not vote on the main line.
# 2026-11-27 (user, §5l): NBA combos (PR / PA / RA) + alternate lines, NHL blocked shots / power-play points.
import json, sys, re, unicodedata, collections
MK = {'player_points': 'Points', 'player_rebounds': 'Rebounds', 'player_assists': 'Assists', 'player_threes': 'Threes', 'player_threes_made': 'Threes',
      'player_pts_rebs_asts': 'PRA', 'player_shots_on_goal': 'SOG', 'player_goals': 'Goals', 'player_anytime_goal': 'Goals', 'player_anytime_goalscorer': 'Goals',
      'player_points_rebounds_assists': 'PRA', 'player_points_rebounds': 'PR', 'player_points_assists': 'PA', 'player_rebounds_assists': 'RA',
      'player_points_alternate': 'Points', 'player_rebounds_alternate': 'Rebounds', 'player_assists_alternate': 'Assists', 'player_threes_alternate': 'Threes',
      'player_blocked_shots': 'Blocks', 'player_power_play_points': 'PPP'}
BK = {'draftkings': 'DraftKings', 'pinnacle': 'Pinnacle', 'bovada': 'Bovada', 'fanduel': 'FanDuel', 'novig': 'Novig', 'kalshi': 'Kalshi', 'polymarket': 'Polymarket', 'betmgm': 'BetMGM', 'caesars': 'Caesars', 'espnbet': 'ESPN BET'}
VOTERS = ('DraftKings', 'Pinnacle', 'Bovada')
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or '')
    n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n)
    return re.sub(r'\s+', ' ', n).strip()
def sport_of(r): return 'NHL' if r.get('sport_key', '').startswith('icehockey') else 'NBA'
def main_():
    votes = collections.defaultdict(collections.Counter); prices = collections.defaultdict(dict)
    for f in sys.argv[2:]:
        d = json.load(open(f)); d = d if isinstance(d, list) else d.get('data', [])
        for r in d:
            if r.get('period', 'FULL') != 'FULL': continue
            m = MK.get(r.get('market_key')); b = BK.get(r.get('bookmaker')); p = norm(r.get('player'))
            if not m or not b or not p or r.get('over_price') is None: continue
            line = r.get('line')
            if b == 'FanDuel' or not line:   # ladder: "N+ Stat" or anytime goal
                mm = re.match(r'(\d+)\+', r.get('market') or '')
                if mm: line = int(mm.group(1)) - .5
                elif m == 'Goals' and (b == 'FanDuel' or 'anytime' in (r.get('market') or '').lower()): line = .5   # only a true anytime-goal market is Goals 0.5
                else: continue
            else:
                if (float(line) % 1) != .5: continue
                o, u = int(r['over_price']), r.get('under_price')
                if b in VOTERS and u is not None and not str(r.get('market_key', '')).endswith('_alternate') and -175 <= o <= 155 and -175 <= int(u) <= 155: votes[f"{p}|{m}"][(float(line), b)] += 1   # balanced two-sided price = a main line (alternates never vote)
            key = f"{p}|{m}|{float(line)}"
            prices[key][b] = max(int(r['over_price']), prices[key].get(b, -10**6))
    main = {}
    for k, c in votes.items():
        lines = collections.Counter(l for (l, b) in c)
        top = max(lines.values()); cands = [l for l, n in lines.items() if n == top]
        if len(cands) > 1:
            for pref in ('Pinnacle', 'DraftKings', 'Bovada'):
                pl = [l for (l, b) in c if b == pref and l in cands]
                if pl: cands = pl[:1]; break
        main[k] = cands[0]
    json.dump({'main': main, 'prices': {k: {'books': v} for k, v in prices.items()}}, open(sys.argv[1], 'w'))
    print(len(main), 'main lines;', len(prices), 'priced lines')

if __name__ == '__main__': main_()

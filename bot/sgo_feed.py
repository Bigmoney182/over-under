"""SportsGameOdds -> ParlayAPI-shaped files (user 2026-11-27: second free odds source).
Usage: python3 sgo_feed.py <SGO_KEY> <YYYY-MM-DD>
Writes sgo_nba_props.json, sgo_nhl_props.json (rows like ParlayAPI props: player, market_key, bookmaker, line, over_price, under_price, period, sport_key, event_id)
and sgo_nba_odds.json, sgo_nhl_odds.json (The Odds API v4 shape for feed_inputs.py). Free Amateur tier: 2,500 events a month; 1 event = 1 entity, ~26 a night.
Books: fanduel, draftkings, bovada, betmgm, caesars, espnbet (+ others it posts). FanDuel O/U rows are written as "N+" ladder rows so parlay_lines.py
keeps treating FanDuel as a ladder book (same line: over N-0.5). NHL statIDs: points = Goals, goals+assists = Points, assists, shots_onGoal; yn points = anytime goal.
2026-12-04: also sgo_nba_fd_unders.json / sgo_nhl_fd_unders.json = FanDuel O/U rows with both prices [{player, market_key, line, over, under}] for unders.py.
Prints events, prop rows and the month's entities used / left."""
import json, sys, subprocess, urllib.parse, datetime as dt
KEY, D = sys.argv[1], sys.argv[2]
BASE = 'https://api.sportsgameodds.com/v2'
def get(path, **q):
    out = subprocess.run(['curl', '-s', '--max-time', '60', '-H', f'x-api-key: {KEY}', f"{BASE}{path}?" + urllib.parse.urlencode(q)], capture_output=True, text=True).stdout
    return json.loads(out or '{}')
day0 = dt.datetime.fromisoformat(D + 'T10:00:00+00:00'); day1 = day0 + dt.timedelta(hours=24)   # 5 AM ET -> 5 AM ET next day
MK = {'NBA': {'points': 'player_points', 'rebounds': 'player_rebounds', 'assists': 'player_assists', 'threePointersMade': 'player_threes', 'points+rebounds+assists': 'player_pts_rebs_asts',
             'points+rebounds': 'player_points_rebounds', 'points+assists': 'player_points_assists', 'rebounds+assists': 'player_rebounds_assists'},   # 2026-11-27 §5l combos
      'NHL': {'points': 'player_goals', 'goals+assists': 'player_points', 'assists': 'player_assists', 'shots_onGoal': 'player_shots_on_goal'}}
LAB = {'player_points': 'Points', 'player_rebounds': 'Rebounds', 'player_assists': 'Assists', 'player_threes': 'Threes', 'player_pts_rebs_asts': 'Points + Rebounds + Assists',
       'player_goals': 'Goals', 'player_shots_on_goal': 'Shots On Goal', 'player_points_rebounds': 'Points + Rebounds', 'player_points_assists': 'Points + Assists', 'player_rebounds_assists': 'Rebounds + Assists'}
SK = {'NBA': 'basketball_nba', 'NHL': 'icehockey_nhl'}
num = lambda x: int(float(x)) if x not in (None, '') else None
for lg in ('NBA', 'NHL'):
    evs, cur = [], None
    for _ in range(4):
        q = dict(leagueID=lg, oddsAvailable='true', startsAfter=day0.isoformat().replace('+00:00', 'Z'), startsBefore=day1.isoformat().replace('+00:00', 'Z'), limit=30)
        if cur: q['cursor'] = cur
        d = get('/events', **q)
        if not d.get('success'): print(lg, 'error:', d.get('error') or d); break
        evs += d.get('data') or []; cur = d.get('nextCursor')
        if not cur: break
    props, games, fdu = [], [], []
    for e in evs:
        o = e.get('odds') or {}; P = e.get('players') or {}; eid = e.get('eventID')
        home, away = e['teams']['home']['names']['long'], e['teams']['away']['names']['long']
        for k, v in o.items():
            if v.get('periodID') != 'game' or not v.get('playerID') or v.get('sideID') not in ('over', 'yes'): continue
            name = (P.get(v['playerID']) or {}).get('name'); mk = MK[lg].get(v.get('statID'))
            if not name or not mk: continue
            opp = o.get(v.get('opposingOddID')) or {}
            for b, x in (v.get('byBookmaker') or {}).items():
                if not x.get('available', True) or x.get('odds') in (None, ''): continue
                if v['betTypeID'] == 'yn':   # anytime goal (NHL) only
                    if lg != 'NHL' or v['statID'] != 'points': continue
                    props.append(dict(player=name, market_key='player_anytime_goalscorer', market='Anytime Goal', bookmaker=b, line=None, over_price=num(x['odds']), under_price=None, period='FULL', sport_key=SK[lg], event_id=eid)); continue
                if v['betTypeID'] != 'ou' or x.get('overUnder') in (None, ''): continue
                L = float(x['overUnder']); ux = ((opp.get('byBookmaker') or {}).get(b) or {})
                up = num(ux.get('odds')) if ux.get('available', True) and str(ux.get('overUnder')) == str(x['overUnder']) else None
                row = dict(player=name, market_key=mk, market=LAB[mk], bookmaker=b, line=L, over_price=num(x['odds']), under_price=up, period='FULL', sport_key=SK[lg], event_id=eid)
                if b == 'fanduel':
                    if L % 1 != .5: continue
                    if up is not None: fdu.append(dict(player=name, market_key=mk, line=L, over=num(x['odds']), under=up))   # 2026-12-04 (user): FanDuel unders
                    row.update(market=f"{int(L + .5)}+ {LAB[mk]}", line=None, under_price=None)
                props.append(row)
        bms = {}
        def add(b, key, outs):
            bm = bms.setdefault(b, dict(key=b, markets=[])); bm['markets'].append(dict(key=key, outcomes=outs))
        tot_o, tot_u = o.get('points-all-game-ou-over') or {}, o.get('points-all-game-ou-under') or {}
        for b, x in (tot_o.get('byBookmaker') or {}).items():
            y = (tot_u.get('byBookmaker') or {}).get(b) or {}
            if x.get('overUnder') and y.get('odds') and str(y.get('overUnder')) == str(x['overUnder']):
                add(b, 'totals', [dict(name='Over', price=num(x['odds']), point=float(x['overUnder'])), dict(name='Under', price=num(y['odds']), point=float(x['overUnder']))])
        sh, sa = o.get('points-home-game-sp-home') or {}, o.get('points-away-game-sp-away') or {}
        for b, x in (sh.get('byBookmaker') or {}).items():
            y = (sa.get('byBookmaker') or {}).get(b) or {}
            if x.get('spread') not in (None, '') and y.get('spread') not in (None, ''):
                add(b, 'spreads', [dict(name=home, price=num(x['odds']), point=float(x['spread'])), dict(name=away, price=num(y['odds']), point=float(y['spread']))])
        mh, ma = o.get('points-home-game-ml-home') or {}, o.get('points-away-game-ml-away') or {}
        for b, x in (mh.get('byBookmaker') or {}).items():
            y = (ma.get('byBookmaker') or {}).get(b) or {}
            if x.get('odds') and y.get('odds'): add(b, 'h2h', [dict(name=home, price=num(x['odds'])), dict(name=away, price=num(y['odds']))])
        games.append(dict(id=eid, home_team=home, away_team=away, commence_time=e.get('status', {}).get('startsAt'), bookmakers=list(bms.values())))
    sp = lg.lower()
    json.dump(props, open(f'sgo_{sp}_props.json', 'w')); json.dump(fdu, open(f'sgo_{sp}_fd_unders.json', 'w')); json.dump(games, open(f'sgo_{sp}_odds.json', 'w'))
    print(f"SGO {lg}: {len(evs)} events · {len(props)} prop rows · books {sorted({p['bookmaker'] for p in props})} · FanDuel unders {len(fdu)}")
u = (((get('/account/usage').get('data') or {}).get('rateLimits') or {}).get('per-month') or {})
print(f"SGO month: {u.get('current-entities')} of {u.get('max-entities')} events used")

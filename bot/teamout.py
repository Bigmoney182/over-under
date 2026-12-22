"""Key-player-out info (user 2026-12-04 idea #5; 2026-12-09: "if a main role player is out, show if other players score more, rebound more or assist more").
Usage: python3 teamout.py <YYYY-MM-DD> <since ISO, e.g. 2026-12-09T19:40Z> nba_season_logs.txt nhl-lines.json sgo_nba_fd_unders.json sgo_nhl_fd_unders.json sgo_nba_odds.json sgo_nhl_odds.json  -> alerts.json
Runs in the 2:42 PM daily list AND the 4:47 PM late check (same command, since = <today>T19:40Z).
1. ESPN league injury feeds (NBA + NHL): every player listed Out / Doubtful on a team that plays tonight. new=true when the news is dated after <since> (a late scratch).
2. Only players who matter: NBA 20+ minutes a game over his last 10 played; NHL top-6 forward / top-4 D / PP1 (claude/nhl-lines.json).
3. For each, every teammate's numbers in games the star MISSED vs games he played this season:
   NBA Points, Rebounds, Assists, Threes · NHL Points, Goals, Assists, SOG. Each stat gets avg with / without and, when FanDuel has a line tonight,
   the line, the over price and how often he cleared it without the star. Up to 5 teammates, biggest jump first (min 2 games without, 3 with).
   long_out=true when the star already missed his team's last 3+ games (books have usually priced it in).
Writes {date, checked_at, since, alerts:[{sport, team, opp, player, status, news, pos, new, long_out, missed, teammates:[{player, market, line, over, avg_with, avg_without, n_without, jump, l_cleared,
         stats:[{m, w, wo, d, line, over, cl}]}]}]}.  market/line/... = his biggest jump that has a FanDuel line (or the biggest jump)."""
import json, sys, re, unicodedata, subprocess, datetime as dt
D, SINCE, f_logs, f_lines, fu_nba, fu_nhl, fo_nba, fo_nhl = sys.argv[1:9]
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or ''); n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return re.sub(r'\s+', ' ', n).strip()
def get(u):
    o = subprocess.run(['curl', '-s', '--max-time', '25', u], capture_output=True, text=True).stdout
    try: return json.loads(o)
    except Exception: return {}
def load(f, d):
    try: return json.load(open(f))
    except Exception: return d
NHLAB = {'Anaheim Ducks':'ANA','Boston Bruins':'BOS','Buffalo Sabres':'BUF','Calgary Flames':'CGY','Carolina Hurricanes':'CAR','Chicago Blackhawks':'CHI','Colorado Avalanche':'COL','Columbus Blue Jackets':'CBJ','Dallas Stars':'DAL','Detroit Red Wings':'DET','Edmonton Oilers':'EDM','Florida Panthers':'FLA','Los Angeles Kings':'LAK','Minnesota Wild':'MIN','Montreal Canadiens':'MTL','Montréal Canadiens':'MTL','Nashville Predators':'NSH','New Jersey Devils':'NJD','New York Islanders':'NYI','New York Rangers':'NYR','Ottawa Senators':'OTT','Philadelphia Flyers':'PHI','Pittsburgh Penguins':'PIT','San Jose Sharks':'SJS','Seattle Kraken':'SEA','St. Louis Blues':'STL','St Louis Blues':'STL','Tampa Bay Lightning':'TBL','Toronto Maple Leafs':'TOR','Utah Mammoth':'UTA','Utah Hockey Club':'UTA','Vancouver Canucks':'VAN','Vegas Golden Knights':'VGK','Washington Capitals':'WSH','Winnipeg Jets':'WPG'}
NBAAB = {'Atlanta Hawks':'ATL','Boston Celtics':'BOS','Brooklyn Nets':'BKN','Charlotte Hornets':'CHA','Chicago Bulls':'CHI','Cleveland Cavaliers':'CLE','Dallas Mavericks':'DAL','Denver Nuggets':'DEN','Detroit Pistons':'DET','Golden State Warriors':'GSW','Houston Rockets':'HOU','Indiana Pacers':'IND','LA Clippers':'LAC','Los Angeles Clippers':'LAC','Los Angeles Lakers':'LAL','Memphis Grizzlies':'MEM','Miami Heat':'MIA','Milwaukee Bucks':'MIL','Minnesota Timberwolves':'MIN','New Orleans Pelicans':'NOP','New York Knicks':'NYK','Oklahoma City Thunder':'OKC','Orlando Magic':'ORL','Philadelphia 76ers':'PHI','Phoenix Suns':'PHX','Portland Trail Blazers':'POR','Sacramento Kings':'SAC','San Antonio Spurs':'SAS','Toronto Raptors':'TOR','Utah Jazz':'UTA','Washington Wizards':'WAS'}
ESPN_NBA = {'GSW': 'gs', 'NOP': 'no', 'NYK': 'ny', 'SAS': 'sa', 'UTA': 'utah', 'WAS': 'wsh', 'PHX': 'phx', 'BKN': 'bkn'}
games = {}
for sp, f, AB in (('NBA', fo_nba, NBAAB), ('NHL', fo_nhl, NHLAB)):
    for g in load(f, []):
        h, a = AB.get(g.get('home_team')), AB.get(g.get('away_team'))
        if h and a: games[(sp, h)] = a; games[(sp, a)] = h
MK = {'player_points':'Points','player_rebounds':'Rebounds','player_assists':'Assists','player_threes':'Threes','player_pts_rebs_asts':'PRA','player_points_rebounds':'PR','player_points_assists':'PA','player_rebounds_assists':'RA','player_goals':'Goals','player_shots_on_goal':'SOG'}
FD = {}
for sp, f in (('NBA', fu_nba), ('NHL', fu_nhl)):
    for x in load(f, []):
        m = MK.get(x.get('market_key'))
        if m: FD.setdefault((sp, norm(x['player'])), {})[m] = (float(x['line']), x.get('over'))
STATS = {'NBA': ['Points', 'Rebounds', 'Assists', 'Threes'], 'NHL': ['Points', 'Goals', 'Assists', 'SOG']}
MINJ = {'Points': 1.5, 'Rebounds': 1.0, 'Assists': 1.0, 'Threes': .5, 'Goals': .1, 'SOG': .4}   # NHL Points/Assists use .15 (set below)
logs, cur = {}, None
try:
    for ln in open(f_logs):
        ln = ln.strip()
        if ln.startswith('#') and ',' not in ln: cur = norm(ln[1:]); logs[cur] = {}; continue
        if cur and ln and not ln.startswith('#'):
            p = ln.split(',')
            try: logs[cur][p[0]] = dict(min=float(p[3]), Points=float(p[4]), Rebounds=float(p[5]), Assists=float(p[6]), Threes=float(p[7]))
            except Exception: pass
except Exception: pass
nl = load(f_lines, {})
import os
LY = load(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nba-ly-box.json'), {}) or {}
since = dt.datetime.fromisoformat(SINCE.replace('Z', '+00:00'))
alerts = []
def mates_split(sp, tm_games, star_dates, lines, name):
    w = {k: v for k, v in tm_games.items() if k in star_dates}; wo = {k: v for k, v in tm_games.items() if k not in star_dates}
    if len(wo) < 2 or len(w) < 3: return None
    out = []
    for m in STATS[sp]:
        aw = sum(g.get(m, 0) for g in w.values()) / len(w); awo = sum(g.get(m, 0) for g in wo.values()) / len(wo)
        L, ov = lines.get(m, (None, None))
        out.append(dict(m=m, w=round(aw, 2 if sp == 'NHL' else 1), wo=round(awo, 2 if sp == 'NHL' else 1), d=round(awo - aw, 2 if sp == 'NHL' else 1), line=L, over=ov,
                        cl=(f"{sum(1 for g in wo.values() if g.get(m, 0) > L)}/{len(wo)}" if L is not None else None)))
    thr = lambda m: (.15 if sp == 'NHL' and m in ('Points', 'Assists') else MINJ[m])
    ups = [s for s in out if s['d'] >= thr(s['m'])]
    if not ups: return None
    rel = lambda s: s['d'] / max(.5 if sp == 'NHL' else 2, s['w'])
    top = max([s for s in ups if s['line'] is not None] or ups, key=rel)
    return dict(player=name, market=top['m'], line=top['line'], over=top['over'], avg_with=top['w'], avg_without=top['wo'], n_without=len(wo), jump=top['d'], l_cleared=top['cl'],
                stats=out, score=max(rel(s) for s in ups))
for sp, path in (('NBA', 'basketball/nba'), ('NHL', 'hockey/nhl')):
    _feed = get(f'https://site.api.espn.com/apis/site/v2/sports/{path}/injuries').get('injuries', [])
    inj_now = {norm((i.get('athlete') or {}).get('displayName')): i.get('status') for t in _feed for i in t.get('injuries', [])}
    for t in _feed:
        team = (NBAAB if sp == 'NBA' else NHLAB).get(t.get('displayName'))
        if not team or (sp, team) not in games: continue
        for i in t.get('injuries', []):
            st = i.get('status') or ''
            if st not in ('Out', 'Doubtful'): continue
            try: when = dt.datetime.fromisoformat(i['date'].replace('Z', '+00:00'))
            except Exception: when = None
            a = i.get('athlete') or {}; name = a.get('displayName'); n = norm(name)
            item = dict(sport=sp, team=team, opp=games[(sp, team)], player=name, status=st, news=(i.get('shortComment') or '')[:220], pos=(a.get('position') or {}).get('abbreviation'),
                        when=i.get('date'), new=bool(when and when >= since), long_out=False, missed=0, teammates=[])
            try:
                if sp == 'NBA':
                    sl = logs.get(n) or {}; played = sorted(d for d, g in sl.items() if g['min'] > 0); last10 = played[-10:]
                    if not last10 or sum(sl[d]['min'] for d in last10) / len(last10) < 20: continue
                    ros = get(f'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{ESPN_NBA.get(team, team.lower())}/roster').get('athletes', [])
                    star_dates = set(played); team_dates = set()
                    mates = []
                    for p in ros:
                        tn = norm(p['displayName'])
                        if tn == n or tn not in logs: continue
                        tg = {k: v for k, v in logs[tn].items() if k >= min(star_dates) and v['min'] > 0}
                        team_dates |= set(tg)
                        if len(tg) < 5 or sum(v['min'] for v in tg.values()) / len(tg) < 12: continue
                        s = mates_split('NBA', tg, star_dates, FD.get(('NBA', tn), {}), p['displayName'])
                        if s: mates.append(s)
                    if not mates:   # he has hardly missed a game: use last season's games without him (same team both years)
                        box = LY.get({'GSW': 'GS', 'NOP': 'NO', 'NYK': 'NY', 'SAS': 'SA', 'UTA': 'UTAH', 'WAS': 'WSH'}.get(team, team)) or []
                        ly = {}
                        for d_, pl in box:
                            for pn, z in pl.items(): ly.setdefault(norm(pn), {})[d_] = dict(min=z[0], Points=z[1], Rebounds=z[2], Assists=z[3], Threes=z[4])
                        sd = set(ly.get(n) or {})
                        if len(sd) >= 20:
                            for p in ros:
                                tn = norm(p['displayName'])
                                if tn == n or tn not in ly or tn not in logs or (inj_now.get(tn) in ('Out', 'Doubtful')): continue
                                s = mates_split('NBA', ly[tn], sd, FD.get(('NBA', tn), {}), p['displayName'])
                                if s and s['n_without'] >= 3: s['last_season'] = True; mates.append(s)
                    td = sorted(team_dates); item['missed'] = sum(1 for d in td if d > max(star_dates))
                else:
                    me = nl.get(name) or nl.get(n) or {}
                    if not ((me.get('line') or 9) <= 2 or me.get('pp') == 1 or (a.get('position') or {}).get('abbreviation') == 'D'): continue
                    ros = get(f'https://api-web.nhle.com/v1/roster/{team}/20262027'); ids = {}
                    for grp in ('forwards', 'defensemen'):
                        for p in ros.get(grp, []): ids[norm(p['firstName']['default'] + ' ' + p['lastName']['default'])] = (p['id'], p['firstName']['default'] + ' ' + p['lastName']['default'])
                    if n not in ids: continue
                    gl = lambda pid: {g['gameDate']: dict(Goals=g.get('goals', 0), Assists=g.get('assists', 0), Points=g.get('points', 0), SOG=g.get('shots', 0)) for g in get(f'https://api-web.nhle.com/v1/player/{pid}/game-log/20262027/2').get('gameLog', [])}
                    star_dates = set(gl(ids[n][0]))
                    if not star_dates: continue
                    cand = [k for k in ids if k != n and (('NHL', k) in FD or (nl.get(ids[k][1]) or {}).get('line') in (1, 2) or (nl.get(ids[k][1]) or {}).get('pp') == 1)][:12]
                    mates, team_dates = [], set()
                    for k in cand:
                        tg = gl(ids[k][0]); team_dates |= set(tg)
                        if len(tg) < 5: continue
                        s = mates_split('NHL', tg, star_dates, FD.get(('NHL', k), {}), ids[k][1])
                        if s: mates.append(s)
                    item['missed'] = sum(1 for d in team_dates if d > max(star_dates))
            except Exception as e:
                print('teamout: skipped', name, e); continue
            item['long_out'] = item['missed'] >= 3
            item['teammates'] = [{k: v for k, v in x.items() if k != 'score'} for x in sorted(mates, key=lambda x: -x['score'])[:5]]
            alerts.append(item)
alerts.sort(key=lambda a: (not a['new'], a['long_out'], a['sport'], a['team']))
json.dump(dict(date=D, checked_at=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), since=SINCE, alerts=alerts), open('alerts.json', 'w'))
nn = [a for a in alerts if a['new']]
print(f"teamout: {len(alerts)} key players Out/Doubtful on tonight's teams ({len(nn)} new since {SINCE}, {sum(a['long_out'] for a in alerts)} out 3+ games) · {sum(len(a['teammates']) for a in alerts)} teammates who do more without them"
      + ''.join(f"\n  {'🚨 NEW ' if a['new'] else ''}{a['sport']} {a['team']}: {a['player']} {a['status']}{' (out ' + str(a['missed']) + ' games)' if a['long_out'] else ''} → "
                + (', '.join(f"{t['player']} " + ' '.join(f"{s['m'][:3]} {s['w']}→{s['wo']}" for s in t['stats'] if s['d'] > 0) for t in a['teammates'][:3]) or 'no teammate does much more') for a in alerts))

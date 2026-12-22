"""Arena + opponent history (user 2026-12-04: "use data for previous games up to 4-5 years"; 2026-12-17: also every game vs tonight's opponent).
Usage: python3 arena_hist.py <YYYY-MM-DD> sgo_nhl_odds.json sgo_nba_odds.json sgo_nhl_props.json sgo_nba_props.json [leans.json]   -> arenas.json
       (leans.json optional: adds every player/game on tonight's list, so it works even when the SGO files are missing)
For every player with a prop tonight, over the last 5 seasons (regular season + playoffs):
  games = his games in TONIGHT'S building (home tonight -> his home games for his current team; road tonight -> his road games at tonight's opponent)
  vs    = every game vs tonight's opponent, home or road (h = 1 when he was at home)
NHL: api-web.nhle.com roster + game-log per season. NBA: ESPN roster + athlete gamelog per season.
Writes {date, seasons, players: {normalized name: {sport, team, opp, venue, games:[{d, <market>: v}], vs:[{d, h, <market>: v}]}}}, newest first; games max 150, vs max 40."""
import json, sys, re, unicodedata, subprocess, concurrent.futures as cf
D, f_nhl, f_nba, p_nhl, p_nba = sys.argv[1:6]
f_leans = sys.argv[6] if len(sys.argv) > 6 else None
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or ''); n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return re.sub(r'\s+', ' ', n).strip()
def get(u):
    o = subprocess.run(['curl', '-s', '--max-time', '25', u], capture_output=True, text=True).stdout
    try: return json.loads(o)
    except Exception: return {}
NHLAB = {'Anaheim Ducks':'ANA','Boston Bruins':'BOS','Buffalo Sabres':'BUF','Calgary Flames':'CGY','Carolina Hurricanes':'CAR','Chicago Blackhawks':'CHI','Colorado Avalanche':'COL','Columbus Blue Jackets':'CBJ','Dallas Stars':'DAL','Detroit Red Wings':'DET','Edmonton Oilers':'EDM','Florida Panthers':'FLA','Los Angeles Kings':'LAK','Minnesota Wild':'MIN','Montreal Canadiens':'MTL','Montréal Canadiens':'MTL','Nashville Predators':'NSH','New Jersey Devils':'NJD','New York Islanders':'NYI','New York Rangers':'NYR','Ottawa Senators':'OTT','Philadelphia Flyers':'PHI','Pittsburgh Penguins':'PIT','San Jose Sharks':'SJS','Seattle Kraken':'SEA','St. Louis Blues':'STL','St Louis Blues':'STL','Tampa Bay Lightning':'TBL','Toronto Maple Leafs':'TOR','Utah Mammoth':'UTA','Utah Hockey Club':'UTA','Vancouver Canucks':'VAN','Vegas Golden Knights':'VGK','Washington Capitals':'WSH','Winnipeg Jets':'WPG'}
NBAAB = {'Atlanta Hawks':'ATL','Boston Celtics':'BOS','Brooklyn Nets':'BKN','Charlotte Hornets':'CHA','Chicago Bulls':'CHI','Cleveland Cavaliers':'CLE','Dallas Mavericks':'DAL','Denver Nuggets':'DEN','Detroit Pistons':'DET','Golden State Warriors':'GSW','Houston Rockets':'HOU','Indiana Pacers':'IND','LA Clippers':'LAC','Los Angeles Clippers':'LAC','Los Angeles Lakers':'LAL','Memphis Grizzlies':'MEM','Miami Heat':'MIA','Milwaukee Bucks':'MIL','Minnesota Timberwolves':'MIN','New Orleans Pelicans':'NOP','New York Knicks':'NYK','Oklahoma City Thunder':'OKC','Orlando Magic':'ORL','Philadelphia 76ers':'PHI','Phoenix Suns':'PHX','Portland Trail Blazers':'POR','Sacramento Kings':'SAC','San Antonio Spurs':'SAS','Toronto Raptors':'TOR','Utah Jazz':'UTA','Washington Wizards':'WAS'}
ESPN_AL = {'SA':'SAS','GS':'GSW','NY':'NYK','NO':'NOP','UTAH':'UTA','WSH':'WAS','PHO':'PHX','BRK':'BKN','CHO':'CHA'}
ea = lambda a: ESPN_AL.get((a or '').upper(), (a or '').upper())
games = {}
for sp, f, AB in (('NHL', f_nhl, NHLAB), ('NBA', f_nba, NBAAB)):
    try: gl = json.load(open(f))
    except Exception: gl = []
    for g in gl:
        h, a = AB.get(g.get('home_team')), AB.get(g.get('away_team'))
        if h and a: games[(sp, h)] = (a, 'Home'); games[(sp, a)] = (h, 'Road')
want = set()
for f in (p_nhl, p_nba):
    try: want |= {norm(x['player']) for x in json.load(open(f))}
    except Exception: pass
if f_leans:
    try:
        L = json.load(open(f_leans)); L = L.get('rows', L) if isinstance(L, dict) else L
        for r in L:
            if r.get('date') != D or not r.get('team') or not r.get('opp'): continue
            sp = r.get('sport') or 'NHL'; games.setdefault((sp, r['team']), (r['opp'], 'Home' if r.get('venue') == 'Home' else 'Road')); want.add(norm(r.get('player')))
    except Exception as e: print('leans file skipped:', e)
jobs, seen_j = [], set()
for (sp, t) in games:
    if sp == 'NHL':
        r = get(f'https://api-web.nhle.com/v1/roster/{t}/20262027')
        for grp in ('forwards', 'defensemen'):
            for p in r.get(grp, []):
                n = norm(p['firstName']['default'] + ' ' + p['lastName']['default'])
                if n in want and n not in seen_j: seen_j.add(n); jobs.append(('NHL', n, p['id'], t))
    else:
        r = get(f'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{t.lower()}/roster')
        for p in r.get('athletes', []):
            n = norm(p['displayName'])
            if n in want and n not in seen_j: seen_j.add(n); jobs.append(('NBA', n, p['id'], t))
NHL_S = [f'{y}{y+1}' for y in range(2026, 2021, -1)]; NBA_S = list(range(2027, 2022, -1))
def fetch(job):
    sp, n, pid, team = job; opp, ven = games[(sp, team)]; out, vs = [], []
    if sp == 'NHL':
        for s in NHL_S:
            for gt in (2, 3):
                for g in get(f'https://api-web.nhle.com/v1/player/{pid}/game-log/{s}/{gt}').get('gameLog', []):
                    G, A = g.get('goals', 0), g.get('assists', 0); x = dict(d=g['gameDate'], Goals=G, Assists=A, Points=G + A, SOG=g.get('shots', 0), PPP=g.get('powerPlayPoints', 0))
                    hm = g.get('homeRoadFlag') == 'H'
                    here = (hm and g.get('teamAbbrev') == team) if ven == 'Home' else ((not hm) and g.get('opponentAbbrev') == opp)
                    if here: out.append(x)
                    if g.get('opponentAbbrev') == opp: vs.append(dict(x, h=1 if hm else 0))
    else:
        for s in NBA_S:
            d = get(f'https://site.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{pid}/gamelog?season={s}')
            names = d.get('names') or []; ev = d.get('events') or {}
            ix = {k: names.index(k) for k in ('totalRebounds', 'assists', 'points', 'threePointFieldGoalsMade-threePointFieldGoalsAttempted') if k in names}
            if len(ix) < 4: continue
            for st in d.get('seasonTypes', []):
                if 'Preseason' in (st.get('displayName') or ''): continue
                for c in st.get('categories', []):
                    for e in c.get('events', []) or []:
                        m = ev.get(e.get('eventId')) or {}; stt = e.get('stats') or []
                        if not m or len(stt) < len(names): continue
                        tm, op, home = ea((m.get('team') or {}).get('abbreviation')), ea((m.get('opponent') or {}).get('abbreviation')), m.get('atVs') == 'vs'
                        try:
                            P, R, A = float(stt[ix['points']]), float(stt[ix['totalRebounds']]), float(stt[ix['assists']]); T = float(str(stt[ix['threePointFieldGoalsMade-threePointFieldGoalsAttempted']]).split('-')[0])
                        except Exception: continue
                        x = dict(d=(m.get('gameDate') or '')[:10], Points=P, Rebounds=R, Assists=A, Threes=T, PRA=P + R + A, PR=P + R, PA=P + A, RA=R + A)
                        here = (home and tm == team) if ven == 'Home' else ((not home) and op == opp)
                        if here: out.append(x)
                        if op == opp: vs.append(dict(x, h=1 if home else 0))
    def uq(xs, k):
        seen, u = set(), []
        for x in sorted(xs, key=lambda x: x['d'], reverse=True):
            if x['d'] < D and x['d'] not in seen: seen.add(x['d']); u.append(x)
        return u[:k]
    return n, dict(sport=sp, team=team, opp=opp, venue=ven, games=uq(out, 150), vs=uq(vs, 40))
with cf.ThreadPoolExecutor(12) as ex: res = dict(ex.map(fetch, jobs))
json.dump(dict(date=D, seasons=5, players=res), open('arenas.json', 'w'), separators=(',', ':'))
ng = sum(len(v['games']) for v in res.values()); nv = sum(len(v['vs']) for v in res.values())
print(f"arena_hist: {len(res)} players ({sum(1 for v in res.values() if v['sport']=='NHL')} NHL / {sum(1 for v in res.values() if v['sport']=='NBA')} NBA) · {ng} games in tonight's buildings + {nv} games vs tonight's opponent over 5 seasons · {sum(1 for v in res.values() if not v['games'])} with no arena games")

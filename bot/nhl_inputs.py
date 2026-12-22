"""Builds tonight's NHL model inputs from the NHL and ESPN feeds (this used to be done by hand each day).
Usage: python3 nhl_inputs.py <YYYY-MM-DD> nhl_prices.json results_current.json   (needs espn_ctx.json + fd.json in the work folder)
Writes props_inputs.py, gl.json, logs/last.txt."""
import sys, datetime as dt, os, re
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo
from common import *
D, fp, fres = sys.argv[1:4]; ET = ZoneInfo('America/New_York'); W = 'https://api-web.nhle.com/v1'
y = int(D[:4]); y = y if int(D[5:7]) >= 8 else y - 1; S, P = f'{y}{y+1}', f'{y-1}{y}'
HERE = os.path.dirname(os.path.abspath(__file__)); CACHE = os.path.join(HERE, '..', 'data', f'nhl-{P}.json')
ctx, fd = load('espn_ctx.json', {}), load('fd.json', {})
FULL = {"WSH": "Washington Capitals", "NJD": "New Jersey Devils", "VGK": "Vegas Golden Knights", "VAN": "Vancouver Canucks", "ANA": "Anaheim Ducks", "STL": "St. Louis Blues", "DAL": "Dallas Stars", "DET": "Detroit Red Wings", "OTT": "Ottawa Senators", "WPG": "Winnipeg Jets", "COL": "Colorado Avalanche", "NSH": "Nashville Predators", "BOS": "Boston Bruins", "CBJ": "Columbus Blue Jackets", "CHI": "Chicago Blackhawks", "CGY": "Calgary Flames", "TBL": "Tampa Bay Lightning", "PIT": "Pittsburgh Penguins", "MTL": "Montréal Canadiens", "SJS": "San Jose Sharks", "NYR": "New York Rangers", "NYI": "New York Islanders", "LAK": "Los Angeles Kings", "SEA": "Seattle Kraken", "UTA": "Utah Mammoth", "MIN": "Minnesota Wild", "BUF": "Buffalo Sabres", "CAR": "Carolina Hurricanes", "PHI": "Philadelphia Flyers", "EDM": "Edmonton Oilers", "FLA": "Florida Panthers", "TOR": "Toronto Maple Leafs"}
def day(d):
    for w in get(f'{W}/schedule/{d}').get('gameWeek', []):
        if w['date'] == d: return [g for g in w['games'] if g.get('gameType') in (2, 3)]
    return []
now = dt.datetime.now(dt.timezone.utc); GAMES = {}
for g in day(D):
    st = dt.datetime.fromisoformat(g['startTimeUTC'].replace('Z', '+00:00'))
    if st <= now and not os.environ.get('INCLUDE_STARTED') or g.get('gameScheduleState') not in ('OK', None): continue
    GAMES[f"{g['awayTeam']['abbrev']} @ {g['homeTeam']['abbrev']}"] = st.astimezone(ET).strftime('%I:%M %p').lstrip('0')
teams = {t for g in GAMES for t in g.split(' @ ')}
yday = (dt.date.fromisoformat(D) - dt.timedelta(days=1)).isoformat()
B2B = sorted({t for g in day(yday) for t in (g['awayTeam']['abbrev'], g['homeTeam']['abbrev'])} & teams)
nm = lambda p: f"{p['firstName']['default']} {p['lastName']['default']}".strip()
with ThreadPoolExecutor(8) as ex:
    club = dict(zip(FULL, ex.map(lambda t: get(f'{W}/club-stats/{t}/{S}/2'), FULL)))
NOW, TS = {}, []
stand = {s['teamAbbrev']['default']: s for s in get(f'{W}/standings/now').get('standings', [])}
pp = ctx.get('pp') or {}
for t, c in club.items():
    sk, gk = c.get('skaters') or [], c.get('goalies') or []
    if not sk: continue
    NOW[t] = ' '.join([f"{p['playerId']}:{nm(p).replace(' ', '_').replace(':', '')}:{p['positionCode']}:{p['gamesPlayed']}:{p['goals']}:{p['assists']}:{p['shots']}:{round(p.get('avgTimeOnIcePerGame') or 0)}" for p in sk]
                      + [f"{p['playerId']}:{nm(p).replace(' ', '_')}:G:{p['gamesPlayed']}:{p.get('gamesStarted') or 0}:{p.get('savePercentage') or .9}:{p.get('goalsAgainst') or 0}:{p.get('shotsAgainst') or 0}" for p in gk])
    s = stand.get(t) or {}; gp = s.get('gamesPlayed') or max(p['gamesPlayed'] for p in sk); q = pp.get(t) or {}
    sf = sum(p['shots'] for p in sk)/gp; sa = sum(p.get('shotsAgainst') or 0 for p in gk)/gp
    ppp = q['ppg']/q['ppo'] if (q.get('ppo') or 0) >= 40 else .205; pk = 1 - q['pga']/q['pka'] if (q.get('pka') or 0) >= 40 else .795
    TS.append(f"{FULL[t]}|{gp}|{sf:.5f}|{sa:.5f}|{(s.get('goalFor') or 0)/gp:.5f}|{(s.get('goalAgainst') or 0)/gp:.5f}|{ppp:.6f}|{pk:.6f}")
if len(TS) != 32: raise SystemExit(f'NHL stats feed gave {len(TS)} of 32 teams')
# last season never changes: totals for everyone + game logs of players as they come up (kept in data/)
C = load(CACHE) or {}
if not C.get('tot'):
    C = {'tot': {}, 'gk': {}, 'log': C.get('log') or {}}
    with ThreadPoolExecutor(8) as ex:
        for c in ex.map(lambda t: get(f'{W}/club-stats/{t}/{P}/2'), FULL):
            for p in c.get('skaters') or []:
                a = C['tot'].setdefault(str(p['playerId']), [0, 0, 0, 0])
                for i, k in enumerate(('gamesPlayed', 'goals', 'assists', 'shots')): a[i] += p[k]
            for p in c.get('goalies') or []:
                a = C['gk'].setdefault(str(p['playerId']), [0, 0, 0]); a[0] += p.get('gamesStarted') or 0; a[1] += p.get('saves') or 0; a[2] += p.get('shotsAgainst') or 0
ids = {tok.split(':')[0]: tok.split(':')[1].replace('_', ' ') for t in teams for tok in NOW[t].split() if tok.split(':')[2] != 'G' and int(tok.split(':')[7]) >= 600 and int(tok.split(':')[3]) >= 2}
def logs(pid):
    r = get(f'{W}/player/{pid}/game-log/{S}/2').get('gameLog') or []
    if os.environ.get('LAST_LOGS') and pid not in C['log'] and pid in C['tot']:
        C['log'][pid] = ' '.join(f"{q['homeRoadFlag']}.{q['opponentAbbrev']}.{q['goals']}.{q['assists']}.{q['shots']}" for q in get(f'{W}/player/{pid}/game-log/{P}/2').get('gameLog') or [])
    return pid, r
# LAST_LOGS=1 also blends in last season game by game. Off: the bot's record so far was built without it for most players.
GL = []
with ThreadPoolExecutor(12) as ex:
    for pid, r in ex.map(logs, ids):
        for q in r[:15]:   # his 15 most recent games, as the bot has always used
            GL.append(dict(key=f"{pid}_{q['gameDate']}", player=ids[pid], date=q['gameDate'], opp=q['opponentAbbrev'], venue='Home' if q['homeRoadFlag'] == 'H' else 'Road', g=q['goals'], a=q['assists'], sog=q['shots'], toi=q['toi']))
save('gl.json', GL); save(CACHE, C); os.makedirs('logs', exist_ok=True)
open('logs/last.txt', 'w').write(''.join(f"#{p}\n{C['log'][p]}\n" for p in ids if C['log'].get(p)) if os.environ.get('LAST_LOGS') else '')
inj = injuries('NHL'); byname = {norm(v): v for v in ids.values()}
SCRATCH = sorted({byname[n] for n, v in inj.items() if v[1] in OUT and n in byname})
gkn = {t: {norm(tok.split(':')[1].replace('_', ' ')): tok.split(':')[1] for tok in NOW[t].split() if tok.split(':')[2] == 'G'} for t in teams}
STARTERS = {}
for t in teams:
    g = (ctx.get('goalies') or {}).get(t) or {}; k = gkn[t].get(norm(g.get('name'))); STARTERS[t] = (k, 'Likely') if k else ('?', 'Unconfirmed')
PP1 = sorted(byname[norm(n)] for n, v in (ctx.get('nhl_lines') or {}).items() if v.get('pp') == 1 and norm(n) in byname)
rec = {}
for r in sorted((r for r in rows_of(load(fres, [])) if (r.get('sport') or 'NHL') == 'NHL' and r.get('result') in ('Hit', 'Miss')), key=lambda r: r['date'], reverse=True):
    a = rec.setdefault(r['player'], [0, 0])
    if a[1] < 5: a[0] += r['result'] == 'Hit'; a[1] += 1
v = dict(DATE=D, GAMES=GAMES, NOW=NOW, LAST=' '.join(f"{k}:{':'.join(map(str, a))}" for k, a in C['tot'].items()),
         GK_LAST={k: (a[0], round(a[1]/a[2], 5)) for k, a in C['gk'].items() if a[2] and a[0]}, STARTERS=STARTERS, INJ_NAMES={t: set() for t in teams}, SCRATCH=SCRATCH,
         FD=fd, _TS='\n'.join(TS), PP1=PP1, B2B=B2B, BOT_REC=rec, PRICES=(load(fp, {}) or {}).get('prices') or {})
open('props_inputs.py', 'w', encoding='utf-8').write('\n'.join(f'{k} = {x!r}' for k, x in v.items()) + '\n')
print(f"NHL inputs: {len(GAMES)} games, {len(ids)} skaters, {len(SCRATCH)} out, {sum(s[0] != '?' for s in STARTERS.values())}/{len(teams)} goalies, {len(v['PRICES'])} prices")

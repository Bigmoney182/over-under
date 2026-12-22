"""Builds nba_inputs.json from the feeds, and puts names and team codes in the NBA model's spelling.
Usage: python3 nba_inputs.py <YYYY-MM-DD> nba_prices.json team_totals.json sgo_nba_odds.json results_current.json"""
import sys, os, datetime as dt
from zoneinfo import ZoneInfo
from common import *
D, fp, ft, fo, fres = sys.argv[1:6]; HERE = os.path.dirname(os.path.abspath(__file__)); ET = ZoneInfo('America/New_York')
ctx = load('espn_ctx.json', {}); feed = load(fp, {}) or {}
canon = {}
for ln in open(os.path.join(HERE, 'nba-last-season.txt'), encoding='utf-8'):
    x = ln.split('|')
    if len(x) > 5 and x[0] != 'OPP' and not ln.startswith('#'): canon[norm(x[0])] = x[0]
C = lambda n: canon.get(norm(n), n)
# logs: names and opponent codes
logs, cur, out = {}, None, []
for ln in open('nba_season_logs.txt', encoding='utf-8'):
    ln = ln.rstrip('\n')
    if ln.startswith('# ') or not ln: out.append(ln); continue
    if ln.startswith('#'): cur = C(ln[1:]); logs[cur] = []; out.append('#' + cur); continue
    q = ln.split(','); q[2] = bref(q[2]); logs[cur].append(q); out.append(','.join(q))
open('nba_season_logs.txt', 'w', encoding='utf-8').write('\n'.join(out) + '\n')
for k in ('nba_pace',): ctx[k] = {bref(t): v for t, v in (ctx.get(k) or {}).items()}
for k in ('opp_form', 'refs', 'injuries', 'game_totals', 'matchup'):
    if (ctx.get(k) or {}).get('NBA'): ctx[k]['NBA'] = {bref(t): v for t, v in ctx[k]['NBA'].items()}
if (ctx.get('positions') or {}).get('NBA'): ctx['positions']['NBA'] = {C(n): p for n, p in ctx['positions']['NBA'].items()}
team_of = {C(n): bref(t) for n, t in (ctx.get('nba_team') or {}).items()}
now = dt.datetime.now(dt.timezone.utc); games = []
for g in ctx.get('nba_games') or []:
    st = dt.datetime.fromisoformat(g['time'].replace('Z', '+00:00'))
    if st <= now and not os.environ.get('INCLUDE_STARTED'): continue
    games.append(dict(away=bref(g['away']), home=bref(g['home']), time=st.astimezone(ET).strftime('%I:%M %p').lstrip('0')))
teams = {t for g in games for t in (g['away'], g['home'])}; opp = {g['away']: g['home'] for g in games} | {g['home']: g['away'] for g in games}
NOW = {}
for n, qs in logs.items():
    t = team_of.get(n); g = [q for q in qs if q[0] < D and float(q[3]) > 0]
    if t in teams and g:
        av = lambda i: round(sum(float(q[i]) for q in g)/len(g), 2)
        NOW[n] = [t, len(g), av(3), av(5), av(6), av(7), av(4)]
inj = injuries('NBA'); names = {norm(n): n for n in set(NOW) | set(canon.values())}
OUTS = sorted({names[k] for k, v in inj.items() if v[1] in OUT and k in names}); QS = sorted({names[k] for k, v in inj.items() if v[1] not in OUT and k in names})
spreads = {}
NBA = {"Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BRK", "Charlotte Hornets": "CHO", "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE", "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN", "Detroit Pistons": "DET", "Golden State Warriors": "GSW", "Houston Rockets": "HOU", "Indiana Pacers": "IND", "LA Clippers": "LAC", "Los Angeles Clippers": "LAC", "Los Angeles Lakers": "LAL", "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL", "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP", "New York Knicks": "NYK", "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI", "Phoenix Suns": "PHO", "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC", "San Antonio Spurs": "SAS", "Toronto Raptors": "TOR", "Utah Jazz": "UTA", "Washington Wizards": "WAS"}
for e in load(fo, []) or []:
    for b in sorted(e.get('bookmakers') or [], key=lambda b: b['key'] != 'fanduel'):
        m = next((m for m in b['markets'] if m['key'] == 'spreads'), None)
        if m:
            for o in m['outcomes']:
                if o['name'] in NBA: spreads[NBA[o['name']]] = o['point']
            break
rec = {}
for r in sorted((r for r in rows_of(load(fres, [])) if r.get('sport') == 'NBA' and r.get('result') in ('Hit', 'Miss')), key=lambda r: r['date'], reverse=True):
    a = rec.setdefault(r['player'], [0, 0])
    if a[1] < 5: a[0] += r['result'] == 'Hit'; a[1] += 1
save('nba_inputs.json', dict(date=D, games=games, injured=OUTS, questionable=QS, now=NOW, teams=team_of, starters=[], b2b=sorted({bref(t) for t in (ctx.get('b2b') or {}).get('NBA', [])} & teams),
     spreads=spreads, pace=ctx.get('nba_pace') or {}, dvp={}, prices=feed.get('prices') or {}, team_totals=load(ft, {}), main_lines=feed.get('main_lines') or {}, bot_rec=rec, calib_file='calib.json'))
# who is out tonight, for the edge and context steps
oo = {}
for n in OUTS:
    N = NOW.get(n)
    if N and N[1] >= 5 and N[2] >= 24:
        x = oo.setdefault(N[0], dict(starters_out=0, c_out=False)); x['starters_out'] += 1
        if str((ctx.get('positions') or {}).get('NBA', {}).get(n)).upper() == 'C': x['c_out'] = True
ctx['opp_out'] = {'NBA': oo}
nhl_out = {}
NT = {v: k for k, v in {"ANA": "Anaheim Ducks", "BOS": "Boston Bruins", "BUF": "Buffalo Sabres", "CGY": "Calgary Flames", "CAR": "Carolina Hurricanes", "CHI": "Chicago Blackhawks", "COL": "Colorado Avalanche", "CBJ": "Columbus Blue Jackets", "DAL": "Dallas Stars", "DET": "Detroit Red Wings", "EDM": "Edmonton Oilers", "FLA": "Florida Panthers", "LAK": "Los Angeles Kings", "MIN": "Minnesota Wild", "MTL": "Montreal Canadiens", "NSH": "Nashville Predators", "NJD": "New Jersey Devils", "NYI": "New York Islanders", "NYR": "New York Rangers", "OTT": "Ottawa Senators", "PHI": "Philadelphia Flyers", "PIT": "Pittsburgh Penguins", "SJS": "San Jose Sharks", "SEA": "Seattle Kraken", "STL": "St. Louis Blues", "TBL": "Tampa Bay Lightning", "TOR": "Toronto Maple Leafs", "UTA": "Utah Mammoth", "VAN": "Vancouver Canucks", "VGK": "Vegas Golden Knights", "WSH": "Washington Capitals", "WPG": "Winnipeg Jets"}.items()}
for v in injuries('NHL').values():
    if v[1] in OUT and v[4] in NT: nhl_out.setdefault(NT[v[4]], []).append(v[0])
ctx['team_out'] = {'NBA': {t: [n for n in OUTS if (NOW.get(n) or [None])[0] == t] for t in teams}, 'NHL': nhl_out}
save('context.json', ctx)
print(f"NBA inputs: {len(games)} games, {len(NOW)} players, {sum((NOW.get(n) or [0])[0] in teams for n in OUTS)} out, {len(QS)} questionable league-wide, {len(feed.get('prices') or {})} prices")

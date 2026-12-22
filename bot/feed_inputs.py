"""ParlayAPI game odds -> model inputs (2026-10-28). Usage:
  python3 feed_inputs.py nba nba_odds.json > team_totals.json      {BREF_TEAM: implied points}
  python3 feed_inputs.py nhl nhl_odds.json > fd.json               {"AWAY@HOME": {"ml": {AWAY: am, HOME: am}, "total": t, "over": am, "under": am}}  (props_inputs FD format)
Request the odds with oddsFormat=american; decimal prices are converted. Book order: FanDuel, DraftKings, Pinnacle."""
import json, sys
NBA = {"Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BRK", "Charlotte Hornets": "CHO", "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE",
       "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN", "Detroit Pistons": "DET", "Golden State Warriors": "GSW", "Houston Rockets": "HOU", "Indiana Pacers": "IND",
       "LA Clippers": "LAC", "Los Angeles Clippers": "LAC", "Los Angeles Lakers": "LAL", "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL",
       "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP", "New York Knicks": "NYK", "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL",
       "Philadelphia 76ers": "PHI", "Phoenix Suns": "PHO", "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC", "San Antonio Spurs": "SAS",
       "Toronto Raptors": "TOR", "Utah Jazz": "UTA", "Washington Wizards": "WAS"}
NHL = {"Anaheim Ducks": "ANA", "Boston Bruins": "BOS", "Buffalo Sabres": "BUF", "Calgary Flames": "CGY", "Carolina Hurricanes": "CAR", "Chicago Blackhawks": "CHI",
       "Colorado Avalanche": "COL", "Columbus Blue Jackets": "CBJ", "Dallas Stars": "DAL", "Detroit Red Wings": "DET", "Edmonton Oilers": "EDM", "Florida Panthers": "FLA",
       "Los Angeles Kings": "LAK", "Minnesota Wild": "MIN", "Montreal Canadiens": "MTL", "Montréal Canadiens": "MTL", "Nashville Predators": "NSH", "New Jersey Devils": "NJD",
       "New York Islanders": "NYI", "New York Rangers": "NYR", "Ottawa Senators": "OTT", "Philadelphia Flyers": "PHI", "Pittsburgh Penguins": "PIT", "San Jose Sharks": "SJS",
       "Seattle Kraken": "SEA", "St. Louis Blues": "STL", "St Louis Blues": "STL", "Tampa Bay Lightning": "TBL", "Toronto Maple Leafs": "TOR", "Utah Mammoth": "UTA", "Utah Hockey Club": "UTA",
       "Vancouver Canucks": "VAN", "Vegas Golden Knights": "VGK", "Washington Capitals": "WSH", "Winnipeg Jets": "WPG"}
def am(p):
    p = float(p)
    if abs(p) >= 100: return int(round(p))
    return int(round((p - 1)*100)) if p >= 2 else int(round(-100/(p - 1)))
def book(ev, mk):
    for b in ('fanduel', 'draftkings', 'pinnacle'):
        for bk in ev.get('bookmakers') or []:
            if bk['key'] == b:
                for m in bk.get('markets') or []:
                    if m['key'] == mk and m.get('outcomes'): return m['outcomes']
    return None
sp, f = sys.argv[1], json.load(open(sys.argv[2])); out = {}
for ev in f:
    if sp == 'nba':
        h, a = NBA.get(ev['home_team']), NBA.get(ev['away_team']); tot = book(ev, 'totals'); spr = book(ev, 'spreads')
        if not (h and a and tot and spr): continue
        t = next(o['point'] for o in tot if o['name'] == 'Over')
        for o in spr:
            ab = NBA.get(o['name'])
            if ab: out[ab] = round(t/2 - o['point']/2, 1)
    else:
        h, a = NHL.get(ev['home_team']), NHL.get(ev['away_team']); tot = book(ev, 'totals'); ml = book(ev, 'h2h')
        if not (h and a and tot and ml): continue
        o_ = next(o for o in tot if o['name'] == 'Over'); u_ = next(o for o in tot if o['name'] == 'Under')
        out[f"{a}@{h}"] = dict(ml={NHL[o['name']]: am(o['price']) for o in ml if o['name'] in NHL}, total=o_['point'], over=am(o_['price']), under=am(u_['price']))
print(json.dumps(out))

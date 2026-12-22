"""nba-v6.9 (2026-10-30): depth rows so every team has up to 6 players (best market each).
nba-v6.8 (2026-10-30): NBA price window -110..+400 (priced lines outside it are Skip); ladder options up to +400.
nba-v6.7 (2026-10-30): form check = listed at 4+/10 on the exact line; form_ok (bets + Consistent) = 6+/10, 3+/5 and season >=50% at the line (8+ games); <5 logged games -> never form_ok.
nba-v6.6 (2026-10-30 "all changes"): recent-form floor (>=3 of last 10 at the line); 2-season home/road split at tonight's venue (venue_weak <40% / bonus >=65%); B2B stronger (x0.94, -0.04); 50-55% chances -3 pts; usage bump halved; role_up flag; 6th arg = this-season backfilled logs (nba_season_logs.txt).
nba-v6.5 (2026-10-28 "change all"): team implied totals (inputs team_totals) replace pace; last 5 games 1.3x in the blend; shot volume (fga/tpa last 5 vs season, from gamelog); confirmed-lineup minutes (new starter up to 1.25x, benched starter 0.85x); bot_rec -0.03; main_lines from the feed + up to one plus-money ladder option (+100..+300) per player-market (tier "ladder").
nba-v6.4 (2026-10-28): estimated lines (no book line) anchored per market to where today's book lines sit vs our projections (FAC, 0.90-1.12; Rebounds prior 1.06) and to the last-10 median (60/40).
nba-v6.3 (2026-10-28): Top list = 3 players per team playing (min 30); role players with 24+ min (not core starters) included as "More options" (more_option=True), never bet.
NBA player props builder v4 (user 2026-10-24 "Do all that for today": bet consistent / top players).
(See the project doc claude/nba_build.py for the full version history.)
Usage: python3 nba_build.py nba_inputs.json gl.json out_nba.json nba_last_season.txt [nba_lastseason_logs.txt] [nba_season_logs.txt]
  nba_inputs.json = {"date", "games": [{"away","home","time"}], "injured": [...], "questionable": [...],
     "now": {"Player": [team, G, MP, TRB, AST, 3P, PTS]}, "teams": {"Player": team}, "starters": [...], "b2b": [TEAM], "spreads": {TEAM: -7.5},
     "pace": {TEAM: 99.1}, "dvp": {...}, "prices": {"Player|Market|line": {"books": {Book: odds}}}, "team_totals", "main_lines", "bot_rec"}
  Cache lines: Player|Team|Pos|G|MP|TRB|AST|3P[|PTS]   and   OPP|TEAM|G|oppTRB|oppAST|opp3P|opp3PA[|oppPTS[|PACE]]
  Logs: "#Player" then "YYYY-MM-DD,H|R,OPP,min,pts,reb,ast,tpm[,fga,tpa]" (most recent first).
  gl.json NBA rows: sport "NBA", player, date, opp, venue, a, reb, tpm, pts, min.
"""
import json, math, sys, re, os
from collections import defaultdict
inp = json.load(open(sys.argv[1])); GL = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else []
OUT = sys.argv[3] if len(sys.argv) > 3 else 'out_nba.json'
DATE = inp['date']
CACHE = sys.argv[4] if len(sys.argv) > 4 else 'nba_last_season.txt'
LSLOGS = sys.argv[5] if len(sys.argv) > 5 else 'nba_lastseason_logs.txt'
SZLOGS = sys.argv[6] if len(sys.argv) > 6 else 'nba_season_logs.txt'   # v6.6: this season's game logs backfilled from basketball-reference (same line format)
LAST, OPPS = {}, {}
for ln in open(CACHE, encoding='utf-8'):
    ln = ln.strip()
    if not ln or ln.startswith('#'): continue
    x = ln.split('|')
    if x[0] == 'OPP':
        OPPS[x[1]] = dict(trb=float(x[3]), ast=float(x[4]), tp=float(x[5]))
        if len(x) > 7 and x[7]: OPPS[x[1]]['pts'] = float(x[7])
        if len(x) > 8 and x[8]: OPPS[x[1]]['pace'] = float(x[8])
    else:
        LAST[x[0]] = dict(team=x[1], pos=x[2], g=int(x[3]), mp=float(x[4]), trb=float(x[5]), ast=float(x[6]), tp=float(x[7]))
        if len(x) > 8 and x[8]: LAST[x[0]]['pts'] = float(x[8])
        if 'pts' in LAST[x[0]]: LAST[x[0]]['pra'] = LAST[x[0]]['pts'] + LAST[x[0]]['trb'] + LAST[x[0]]['ast']
LG = {k: sum(o[k] for o in OPPS.values() if k in o)/max(1, sum(1 for o in OPPS.values() if k in o)) for k in ('trb', 'ast', 'tp', 'pts', 'pace')}
MK = {"Points": ('pts', 'pts', 20.0), "Rebounds": ('trb', 'reb', 25.0), "Assists": ('ast', 'a', 18.0), "PRA": ('pra', 'pra', 27.0), "Threes": ('tp', 'tpm', 8.0)}
UNITW = {"Rebounds": "rebounds", "Assists": "assists", "Threes": "3-pointers", "Points": "points", "PRA": "pts+reb+ast"}
MINRATE = {'trb': 3.0, 'ast': 2.0, 'tp': 1.0, 'pts': 10.0, 'pra': 15.0}
NIDX = {'trb': 3, 'ast': 4, 'tp': 5, 'pts': 6}
DVPK = {'trb': 'reb', 'ast': 'ast', 'tp': 'tpm', 'pts': 'pts'}
def nb_ge(lam, k, r):
    lam = max(lam, 1e-4); p = r/(r+lam); c = 0.0
    for i in range(k): c += math.exp(math.lgamma(i+r)-math.lgamma(r)-math.lgamma(i+1)+r*math.log(p)+i*math.log(1-p))
    return 1-c
def amer(p): p = min(max(p, .01), .99); return round(-100*p/(1-p)) if p >= .5 else round(100*(1-p)/p)
def in_range(o): return (-110 <= o <= -100) or (100 <= o <= 400)  # v7.2 (user 2026-11-04 "NBA props from -110 through -190"): favorites down to -190 allowed; v6.8 (user 2026-10-30 "odds for NBA player props from -110 to +400"); was -200..+300
def band(o): return 'Steady' if o <= -111 else 'Value'
def imp(o): return -o/(-o+100) if o < 0 else 100/(o+100)
def shrink(now, n, prior, k): return (n/(n+k))*now + (k/(n+k))*prior
def won(v, line): return v > line
def slug(n): return re.sub(r'[^a-z0-9]+', '-', n.lower()).strip('-')
def gv(x, fld):  # game value; PRA = pts + reb + ast
    if fld == 'pra':
        if x.get('pts') is None or x.get('reb') is None or x.get('a') is None: return None
        return x['pts'] + x['reb'] + x['a']
    return x.get(fld)
def nval(N, st):  # this-season per-game value from the `now` row
    if N is None: return None
    if st == 'pra': return (N[6] + N[3] + N[4]) if len(N) > 6 and N[6] is not None else None
    i = NIDX[st]; return N[i] if len(N) > i and N[i] is not None else None

GAMES = {f"{g['away']} @ {g['home']}": g['time'] for g in inp['games']}
OPP, HA = {}, {}
for g in inp['games']: OPP[g['away']], OPP[g['home']], HA[g['away']], HA[g['home']] = g['home'], g['away'], 'R', 'H'
import re as _re, unicodedata as _ud
def NK(n):   # v6.5: one name key for book feeds and our caches (accents, Jr., punctuation, "(TEAM)" removed)
    n = _re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or ''); n = _ud.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = _re.sub(r"[.'’]", '', n); n = _re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return _re.sub(r'\s+', ' ', n).strip()
PRICES = {}
for _k, _v in (inp.get('prices') or {}).items():   # {"Player|Market|line": {"books": {"FanDuel": -150, ...}}}
    _q = [x.strip() for x in _k.split('|')]; PRICES[(NK(_q[0]), _q[1].lower(), float(_q[2]))] = {b: int(o) for b, o in (_v.get('books') or _v).items() if o is not None}
def books_for(name, mkt, line): return PRICES.get((NK(name), mkt.lower(), float(line))) or {}
B2B = set(inp.get('b2b') or [])
try: CALIB = {k: v['shift'] for k, v in json.load(open(inp.get('calib_file', 'calib.json')))['groups'].items()}   # v6: weekly auto-calibration
except Exception: CALIB = {}
# v7.0 (user 2026-11-03 #4): real-results correction, Oct 12-Nov 1 NBA overs (gap = hit - bot, shrunk n/(n+100); never raised). True = 5+ logged games at the line
REAL = {('Assists', False): -.008, ('Assists', True): -.022, ('PRA', False): 0, ('PRA', True): -.036, ('Points', False): -.027, ('Points', True): -.039,
        ('Rebounds', False): 0, ('Rebounds', True): -.011, ('Threes', False): -.036, ('Threes', True): 0}
def mkt_blend(ps, pr): return .7*ps + .3*min(.97, imp(pr)/1.045) if pr is not None else ps   # v6: 70% model + 30% book (margin removed)
SPREADS = inp.get('spreads') or {}
PACE = dict(inp.get('pace') or {})
for t, o in OPPS.items(): PACE.setdefault(t, o.get('pace'))
LG_PACE = (sum(v for v in PACE.values() if v)/max(1, sum(1 for v in PACE.values() if v))) if any(PACE.values()) else None
DVP = inp.get('dvp') or {}
DVP_LG = {}
for _t, _ps in DVP.items():
    for _pos, _d in _ps.items():
        for _k, _v in _d.items(): DVP_LG.setdefault((_pos, _k), []).append(_v)
DVP_LG = {k: sum(v)/len(v) for k, v in DVP_LG.items()}
# v7.1 (user 2026-11-04): defense-vs-position rank per stat, 1 = allows the most (softest) ... 30 = toughest; PRA ranks by pts+reb+ast
def _dv(d, k): return (d.get('pts', 0) + d.get('reb', 0) + d.get('ast', 0)) if k == 'pra' else d.get(k)
DVP_RANK = {}
for _pos in {p_ for ps in DVP.values() for p_ in ps}:
    for _k in ('pts', 'reb', 'ast', 'tpm', 'pra'):
        _xs = sorted([(t, _dv(ps[_pos], _k)) for t, ps in DVP.items() if _pos in ps and _dv(ps[_pos], _k) is not None], key=lambda x: -x[1])
        for i, (t, _) in enumerate(_xs): DVP_RANK[(t, _pos, _k)] = (i + 1, len(_xs))
DVPK2 = {'pts': 'pts', 'trb': 'reb', 'ast': 'ast', 'tp': 'tpm', 'pra': 'pra'}
STARTERS = set(inp.get('starters') or [])
TT = {k: float(v) for k, v in (inp.get('team_totals') or {}).items() if v}   # v6.5: team implied points from the game odds {TEAM: pts}
LG_TT = (sum(TT.values())/len(TT)) if TT else None
BOT_REC = {NK(k): v for k, v in (inp.get('bot_rec') or {}).items()}   # v6.5: {player: [hits, n]} of his last graded bot overs (results tracker)
MAIN = {NK(k.split('|')[0]) + '|' + k.split('|')[1].lower(): float(v) for k, v in (inp.get('main_lines') or {}).items()}   # v6.5: {"Player|Market": main line} from the odds feed; other priced lines = ladder options
TEAMS = inp.get('teams', {}); VERIFIED_ONLY = bool(TEAMS)
NOW = inp.get('now', {}); OUTS = set(inp.get('injured', [])); QS = set(inp.get('questionable', []))
played_teams = {v[0] for v in NOW.values()}
LOG = defaultdict(list)
for x in GL:
    if x.get('sport') == 'NBA' and x['date'] < DATE: LOG[x['player']].append(x)
if os.path.exists(SZLOGS):   # v6.6: merge backfilled this-season games the gamelog doesn't have
    _cur = None
    for ln in open(SZLOGS, encoding='utf-8'):
        ln = ln.strip()
        if not ln: continue
        if ln.startswith('#'): _cur = ln[1:].strip(); continue
        q = ln.split(',')
        if _cur and len(q) >= 8 and q[0] < DATE and not any(x['date'] == q[0] for x in LOG[_cur]):
            try: LOG[_cur].append(dict(date=q[0], venue='Home' if q[1] == 'H' else 'Road', opp=q[2], min=float(q[3] or 0), pts=int(q[4]), reb=int(q[5]), a=int(q[6]), tpm=int(q[7]),
                                       **({'fga': int(q[8]), 'tpa': int(q[9])} if len(q) >= 10 and q[8] and q[9] else {})))
            except ValueError: pass
for k in LOG: LOG[k].sort(key=lambda x: x['date'], reverse=True)
LYLOG = defaultdict(list)   # last-season game logs (v4)
if os.path.exists(LSLOGS):
    _cur = None
    for ln in open(LSLOGS, encoding='utf-8'):
        ln = ln.strip()
        if not ln: continue
        if ln.startswith('#'): _cur = ln[1:].strip(); continue
        q = ln.split(',')
        if _cur and len(q) >= 8:
            try: LYLOG[_cur].append(dict(date=q[0], venue='Home' if q[1] == 'H' else 'Road', opp=q[2], min=float(q[3] or 0), pts=int(q[4]), reb=int(q[5]), a=int(q[6]), tpm=int(q[7]), ly=True))
            except ValueError: pass

def team_of(name):
    N = NOW.get(name); L = LAST.get(name)
    return N[0] if N else TEAMS.get(name) or (L['team'] if L else None)
# teammates out -> usage bump (v4)
OUT_BY_TEAM = defaultdict(lambda: dict(pts=0.0, ast=0.0, trb=0.0, names=[]))
for nm in OUTS:
    t = team_of(nm); src = NOW.get(nm); L = LAST.get(nm)
    pts = (src[6] if src and len(src) > 6 and src[6] else (L or {}).get('pts', 0)) or 0
    ast = (src[4] if src else (L or {}).get('ast', 0)) or 0
    trb = (src[3] if src else (L or {}).get('trb', 0)) or 0
    mp = (src[2] if src else (L or {}).get('mp', 0)) or 0
    if t and mp >= 20:
        d = OUT_BY_TEAM[t]; d['pts'] = max(d['pts'], pts); d['ast'] = max(d['ast'], ast); d['trb'] = max(d['trb'], trb); d['names'].append(nm)

# player pool: last-season regulars + this-season players, on tonight's teams
pool = {}
for name in set(LAST) | set(NOW):
    L = LAST.get(name); N = NOW.get(name)
    team = N[0] if N else TEAMS.get(name) or (None if VERIFIED_ONLY else (L['team'] if L else None))
    if team in ('2TM', '3TM', 'TOT') or team not in OPP: continue
    if not N and team in played_teams: continue          # team has played this season and he wasn't in its box scores -> moved / out
    if name in OUTS: continue
    if N and N[1] >= 2 and N[2] < 14: continue           # not in the rotation this season
    if not N and (not L or L['mp'] < 18): continue
    mp = N[2] if N else L['mp']
    pool[name] = dict(team=team, L=L, N=N, mp=mp, core=(mp >= 28 and (not STARTERS or name in STARTERS)))

def games(name, fld):  # this season first, then last season (v4)
    return [x for x in LOG.get(name, []) if gv(x, fld) is not None] + [x for x in LYLOG.get(name, []) if gv(x, fld) is not None]
def hblend(pm, name, fld, line, ha, opp):
    num = den = 0.0
    for i, x in enumerate(games(name, fld)):
        w = (1.3 if i < 5 else 1.0) * (.35 if x.get('ly') else 1.0) * (1.2 if x['venue'] == ('Home' if ha == 'H' else 'Road') else 1) * (1.5 if x['opp'] == opp else 1)
        num += w*won(gv(x, fld), line); den += w
    r = pm if den == 0 else .78*pm + .22*((num + 8*pm)/(den + 8))
    return .58 + (r - .58)*.5 if r > .58 else r  # squeeze chances above 58%
def lastn(name, fld, line, n):
    xs = games(name, fld)[:n]
    return sum(won(gv(x, fld), line) for x in xs), len(xs), xs

def build(FAC):   # nba-v6.4 (user 2026-10-28 "make the estimates closer"): FAC = per-market projection anchor for players with no book line
    cand = {m: [] for m in MK}
    for name, P in pool.items():
        team = P['team']; opp = OPP[team]; ha = HA[team]; L, N = P['L'], P['N']
        logs = LOG.get(name, [])
        mins = [x['min'] for x in logs[:3] if x.get('min')]
        base_mp = P['mp']
        m_tr = min(1.12, max(.88, ((sum(mins)/len(mins))/base_mp)**.8)) if len(mins) >= 3 and base_mp else 1.0
        pos = (L or {}).get('pos')
        sp = SPREADS.get(team); blow = sp is not None and abs(float(sp)) >= 10 and P['mp'] >= 28
        rest = team in B2B and P['mp'] >= 32
        f_min = (.95 if blow else 1.0)*(.95 if rest else 1.0)
        f_pace = 1.0
        if LG_PACE and PACE.get(team) and PACE.get(opp): f_pace = 1 + .5*(((PACE[team] + PACE[opp])/2)/LG_PACE - 1)
        if TT and TT.get(team) and LG_TT: f_pace = 1.0   # v6.5: the team's implied total replaces pace (it already prices pace)
        f_role = 1.0   # v6.5: today's confirmed lineup -> minutes
        if STARTERS and name in STARTERS and P['mp'] < 26: f_role = min(1.25, (28/max(P['mp'], 14))**.6)   # new starter tonight
        elif STARTERS and name not in STARTERS and P['mp'] >= 28 and any(pool.get(s_, {}).get('team') == team for s_ in STARTERS): f_role = .85   # usual starter coming off the bench
        _vl = [x for x in logs if x.get('fga') is not None]   # v6.5: shot volume (attempts are steadier than makes)
        f_fga = f_tpa = 1.0
        _sh = None   # v7.3 (user 2026-11-05): shot attempts last 5 vs his average, shown on the card
        if len(_vl) >= 3:
            _tv = [x for x in _vl if x.get('tpa') is not None]
            _sh = (round(sum(x['fga'] for x in _vl[:5])/len(_vl[:5]), 1), round(sum(x['fga'] for x in _vl)/len(_vl), 1),
                   round(sum(x['tpa'] for x in _tv[:5])/max(1, len(_tv[:5])), 1) if _tv else None, round(sum(x['tpa'] for x in _tv)/len(_tv), 1) if _tv else None, len(_vl))
        if len(_vl) >= 6:
            _a5 = sum(x['fga'] for x in _vl[:5])/5; _aa = sum(x['fga'] for x in _vl)/len(_vl)
            if _aa: f_fga = min(1.08, max(.92, (_a5/_aa)**.5))
            _t = [x for x in _vl if x.get('tpa') is not None]
            if len(_t) >= 6 and sum(x['tpa'] for x in _t):
                f_tpa = min(1.1, max(.9, ((sum(x['tpa'] for x in _t[:5])/5)/(sum(x['tpa'] for x in _t)/len(_t)))**.5))
        ob = OUT_BY_TEAM.get(team) if P['mp'] >= 24 else None
        for mkt, (st, fld, rr) in MK.items():
            nv = nval(N, st); lv = (L or {}).get(st)
            if lv is not None and nv is not None: rate = shrink(nv, N[1], lv, 8)
            elif lv is not None: rate = lv
            elif nv is not None and N[1] >= 3:   # v5.1 (user 2026-10-26 Trae Young 16.5 vs FanDuel 20.5): no last-season row != rookie
                rate = (.97 if (N[2] or 0) >= 28 else .9)*nv   # starters keep ~97% of this season's average; only bench guys get a bigger haircut
            else: continue
            if rate < MINRATE[st]: continue   # real role in this stat
            # opponent: defense vs position when given, else team-level opponent per-game
            def fo(k):
                d = (DVP.get(opp) or {}).get(pos or '', {})
                if d.get(DVPK[k]) is not None and DVP_LG.get((pos, DVPK[k])): return 1 + .5*(d[DVPK[k]]/DVP_LG[(pos, DVPK[k])] - 1), 'dvp'
                o = OPPS.get(opp)
                if o and k in o and LG.get(k): return 1 + .5*(o[k]/LG[k] - 1), 'team'
                return 1.0, None
            if st == 'pra':
                parts = [(fo(k)[0], (nval(N, k) or (L or {}).get(k) or 0)) for k in ('pts', 'trb', 'ast')]
                tot = sum(w for _, w in parts) or 1; f_opp = sum(f*w for f, w in parts)/tot; f_src = 'mix'
            else: f_opp, f_src = fo(st)
            f_use = 1.0; use_txt = None
            if ob and ob['names']:
                if st in ('pts', 'pra') and ob['pts'] >= 18: f_use = 1.03 if st == 'pts' else 1.025   # v6.6: halved (teammate-out overs hit 26/58)
                if st == 'ast' and ob['ast'] >= 5: f_use = 1.04
                if st == 'trb' and ob['trb'] >= 8: f_use = 1.03
                if f_use > 1: use_txt = f"Teammate out ({', '.join(ob['names'][:2])}): more usage"
            f_rest = (.94 if team in B2B else 1.0)*(1.02 if opp in B2B else 1.0)   # v6.6: B2B overs hit 83/205 (40%)
            f_tt = 1.0
            if TT.get(team) and LG_TT: f_tt = 1 + {'pts': .6, 'pra': .5, 'ast': .3, 'tp': .3, 'trb': .1}[st]*(TT[team]/LG_TT - 1)
            f_vol = f_fga if st in ('pts', 'pra') else f_tpa if st == 'tp' else 1.0
            lam = rate*f_opp*(1.03 if ha == 'H' else .97)*m_tr*f_rest*f_min*f_pace*f_use*f_tt*f_role*f_vol
            best = None; bkey = None
            blines = sorted({L for (n_, m_, L) in PRICES if n_ == NK(name) and m_ == mkt.lower()})   # v5.2 (user 2026-10-26 "always be up to date on lines"): book lines win
            _ml = MAIN.get(f"{NK(name)}|{mkt.lower()}")
            _lad = [L for L in blines if _ml is not None and L != _ml]   # v6.5: priced alt / FanDuel ladder lines become extra 'ladder' options
            if _ml is not None: blines = [_ml]
            ladders = []
            for L_ in _lad:
                k_ = int(L_); po_ = nb_ge(lam, k_+1, rr); ps_ = min(.9, max(.03, hblend(po_, name, fld, L_, ha, opp) + CALIB.get(f"NBA|{mkt}|all", 0.0)))
                bk_ = books_for(name, mkt, L_); pr_ = max(bk_.values()) if bk_ else None
                if pr_ is None or not (100 <= pr_ <= 400): continue   # user 2026-10-30: plus-money options up to +400
                ps_ = mkt_blend(ps_, pr_)
                if ps_ > imp(pr_) and abs(po_ - imp(pr_)) <= .20: ladders.append((L_, po_, ps_, pr_))
            if not blines: lam *= FAC.get(mkt, 1.0)   # v6.4: estimated lines anchored to where today's books set this market
            _rv = [gv(x, fld) for x in games(name, fld)[:10]]   # v6.4: check the estimated line against his last 10 games
            for k in ([int(L) for L in blines] if blines else range(0 if st == 'tp' else 1, int(lam*2) + 3)):   # no 0.5 rebound/assist lines
                line = k + .5; po = nb_ge(lam, k+1, rr)
                ps = hblend(po, name, fld, line, ha, opp)
                ps = min(.9, max(.03, ps + CALIB.get(f"NBA|{mkt}|all", 0.0)))
                bk = books_for(name, mkt, line); pr = max(bk.values()) if bk else None
                ps = mkt_blend(ps, pr)
                if .50 <= ps < .55: ps -= .03   # v6.6: 50-55% picks hit 76/194 (39%)
                if pr is not None:   # the book's line is THE line; most value wins; no value -> still listed at the book line as "Skip"
                    key = (1, ps - imp(pr))
                else:
                    if not in_range(amer(ps)): continue
                    _pl = (.6*ps + .4*sum(v > line for v in _rv)/len(_rv)) if len(_rv) >= 5 else ps   # v6.4: 60% model + 40% his last-10 hit share
                    key = (0, -abs(_pl - .50))   # v6.1 (user 2026-10-27 Cade PRA 33.5 vs FD 36.5): no book line -> the median line (~50%), where books set their main line
                if best is None or key > bkey: best = (line, po, ps); bkey = key
            if best:
                h, n, _ = lastn(name, fld, best[0], 10)
                if n >= 5 and h/n < .4: continue   # v6.7 (user 2026-10-30): listed only if he cleared this exact line in 4+ of his last 10
                best = (best[0], best[1], round(max(.03, best[2] + REAL.get((mkt, n >= 5), 0)), 3))   # v7.0 #4: match the chance to how these picks really hit
                _m5 = [x['min'] for x in logs[:5] if x.get('min')]
                mins_down = mkt == 'Points' and len(_m5) >= 3 and P['mp'] and sum(_m5)/len(_m5) < P['mp']   # v7.0 #5: last-5 minutes below his season average
                h5, n5, _ = lastn(name, fld, best[0], 5)
                _sz = [x for x in LOG.get(name, []) if gv(x, fld) is not None]   # this season only
                sh, sn = sum(won(gv(x, fld), best[0]) for x in _sz), len(_sz)
                season_ok = sn < 8 or sh/sn >= .5
                dvp_rank = DVP_RANK.get((opp, pos or '', DVPK2[st]))
                tough = bool(dvp_rank and dvp_rank[1] >= 20 and dvp_rank[0] >= 21)   # v7.1 #2: a red (21-30) matchup for this stat is never a bet or Consistent pick
                form_ok = n >= 5 and h/n >= .6 and (n5 < 5 or h5 >= 3) and season_ok and not mins_down and not tough   # v6.7: Consistent tab + bets need 6/10, 3/5 and a 50%+ season at the line
                _vg = [x for x in games(name, fld) if x['venue'] == ('Home' if ha == 'H' else 'Road')][:30]   # this + last season at tonight's venue
                vh, vn = sum(won(gv(x, fld), best[0]) for x in _vg), len(_vg)
                venue_weak = vn >= 8 and vh/vn < .40
                role_up = (not P['core']) and (m_tr >= 1.15 or f_role > 1)
                score = .8*min(best[2], .60) + .2*((h + 5*best[2])/(n + 5)) - (.02 if n < 5 else 0)  # v4: chance capped at 60% for ranking so a low alt line can't outrank a star's main line
                _bk = books_for(name, mkt, best[0])
                if _bk: score += best[2] - imp(max(_bk.values()))
                _br = BOT_REC.get(NK(name)) or [0, 0]
                score -= .03 if _br[1] >= 5 and _br[0]/_br[1] <= .2 else 0   # v6.5: the bot keeps missing on him
                score -= (.04 if team in B2B else 0) + (.04 if venue_weak else 0) - (.02 if vn >= 8 and vh/vn >= .65 else 0)   # v6.6: B2B and venue split
                score -= .03 if mins_down else 0
                score += (.02 if P['core'] else 0) + .002*max(0, min(P['mp'], 38) - 28) - (.03 if st == 'tp' else 0)  # v4: top players first; 3s are the most volatile stat
                cand[mkt].append(dict(min_l3=(round(sum(mins)/len(mins), 1) if mins else None), b2b=team in B2B, ob2b=opp in B2B, name=name, team=team, opp=opp, ha=ha, lam=lam, rate=rate, f_opp=f_opp, f_src=f_src,
                                      m_tr=m_tr, best=best, ladders=ladders, vsplit=(vh, vn), venue_weak=venue_weak, role_up=role_up, l10=(h, n), form_ok=form_ok, dvp_rank=dvp_rank, tough=tough, mins_down=mins_down, min_l5=(round(sum(_m5)/len(_m5), 1) if _m5 else None), season_at=(sh, sn), f_tt=f_tt, f_role=f_role, f_vol=f_vol, st=st, score=score, L=L, N=N, core=P['core'], mp=P['mp'], blow=blow, sp=sp, rest=rest, f_pace=f_pace, use_txt=use_txt, pos=pos, shots=_sh))
    return cand
import statistics as _st
cand = build({})
_PRIOR = {"Rebounds": 1.06}   # 2026-10-28: 6 of 8 user-reported rebound lines were ~1 above our estimate
FAC = {}
for _m in MK:
    _br = [c["best"][0]/c["lam"] for c in cand[_m] if c["best"] and c["lam"] and books_for(c["name"], _m, c["best"][0])]
    _ur = [c["best"][0]/c["lam"] for c in cand[_m] if c["best"] and c["lam"] and not books_for(c["name"], _m, c["best"][0])]
    if len(_br) >= 5 and _ur: FAC[_m] = round(min(1.12, max(.90, _st.median(_br)/_st.median(_ur))), 3)   # where books put lines vs where we would, today
    elif _m in _PRIOR: FAC[_m] = _PRIOR[_m]
cand = build(FAC)
print("line anchor (book vs estimate):", FAC)

def make(c, mkt, rank, tier):
    st, fld, rr = MK[mkt]; line, po, ps = c['best']; name, team, opp, ha = c['name'], c['team'], c['opp'], c['ha']
    h10, n10, xs = lastn(name, fld, line, 10); h5 = sum(won(gv(x, fld), line) for x in xs[:5]); n5 = min(5, n10)
    h20, n20, _ = lastn(name, fld, line, 20)
    ty = [x for x in LOG.get(name, []) if gv(x, fld) is not None]; ly = [x for x in LYLOG.get(name, []) if gv(x, fld) is not None]
    H = lambda xs: sum(won(gv(x, fld), line) for x in xs)
    home = [x for x in ty if x['venue'] == 'Home']; road = [x for x in ty if x['venue'] == 'Road']
    lhome = [x for x in ly if x['venue'] == 'Home']; lroad = [x for x in ly if x['venue'] == 'Road']
    vs = [x for x in ty + ly if x['opp'] == opp]
    L, N = c['L'], c['N']
    F, pros, cons = [], [f"Model gives the over {line} a {ps:.0%} chance (fair odds {amer(ps):+d})."], []
    up = lambda good: 'up' if good else 'down'
    if abs(c['f_opp'] - 1) >= .02:
        F.append(dict(d=up(c['f_opp'] > 1), t=(f"{opp} vs {c['pos']}s: {c['f_opp']:.2f}x league ({UNITW[mkt]}, half weight)" if c['f_src'] == 'dvp' else f"{opp} allows {c['f_opp']:.2f}x league {UNITW[mkt]} (half weight)")))
    lv = (L or {}).get(st); nv = nval(N, st)
    if lv is not None: F.append(dict(d=up(lv > line), t=f"Last season {lv:.1f} {UNITW[mkt]} a game in {L['mp']:.0f} min ({L['g']} games)"))
    if nv is not None: F.append(dict(d=up(nv > line), t=f"This season {nv:.1f} a game in {N[1]} games ({N[2]:.0f} min)"))
    if abs(c['m_tr'] - 1) >= .05: F.insert(0, dict(d=up(c['m_tr'] > 1), t=f"Minutes trending {'up' if c['m_tr'] > 1 else 'down'} over his last 3 games"))
    if c.get('use_txt'): F.insert(0, dict(d='up', t=c['use_txt']))
    if c.get('vsplit') and c['vsplit'][1] >= 8: F.insert(0, dict(d=('down' if c.get('venue_weak') else 'up' if c['vsplit'][0]/c['vsplit'][1] >= .55 else 'info'), t=f"{'Home' if c['ha'] == 'H' else 'Road'} games (this + last season): over this line in {c['vsplit'][0]} of {c['vsplit'][1]}"))
    if c.get('role_up'): F.insert(0, dict(d='up', t="Bigger role: " + ("starting tonight" if c.get('f_role', 1) > 1 else f"minutes up to {c.get('min_l3')} a game over his last 3 vs {c['mp']:.1f} this season")))
    if c.get('min_l5') is not None and c.get('mp'): F.append(dict(d='up' if c['min_l5'] >= c['mp'] + 2 else 'down' if c['min_l5'] <= c['mp'] - 2 else 'info', t=f"Minutes: {c['min_l5']} a game over his last 5 vs {c['mp']:.1f} this season"))
    _s = c.get('shots')
    if _s and mkt in ('Points', 'PRA', 'Threes'):
        a5, aa, t5, ta = (_s[2], _s[3], _s[2], _s[3]) if mkt == 'Threes' else (_s[0], _s[1], _s[2], _s[3])
        if a5 is not None and aa: F.append(dict(d='up' if a5 >= aa*1.12 else 'down' if a5 <= aa*.88 else 'info', t=f"Shot attempts: {a5} {'3PA' if mkt == 'Threes' else 'FGA'} a game over his last 5 vs {aa} average ({_s[4]} logged games)"))
    if abs((c.get('f_tt') or 1) - 1) >= .02: F.insert(0, dict(d=('up' if c['f_tt'] > 1 else 'down'), t=f"Team implied total {TT.get(c['team'], 0):.1f} pts tonight (league avg tonight {LG_TT:.1f})"))
    if (c.get('f_role') or 1) > 1: F.insert(0, dict(d='up', t="Starting tonight (more minutes than his season average)"))
    if (c.get('f_role') or 1) < 1: F.insert(0, dict(d='down', t="Not in tonight's starting lineup"))
    if abs((c.get('f_vol') or 1) - 1) >= .03: F.insert(0, dict(d=('up' if c['f_vol'] > 1 else 'down'), t=f"Shot attempts last 5 games {'up' if c['f_vol'] > 1 else 'down'} vs his season"))
    if abs(c.get('f_pace', 1) - 1) >= .02: F.append(dict(d=up(c['f_pace'] > 1), t=f"Game pace {c['f_pace']:.2f}x league (half weight)"))
    F.append(dict(d='info', t=f"{'Home' if ha == 'H' else 'Road'} game vs {opp}" + (" · core starter" if c.get('core') else "")))
    if c.get('ob2b'): F.insert(0, dict(d='up', t=f"{opp} played last night (back-to-back)"))
    if c.get('b2b'): F.insert(0, dict(d='down', t=f"{team} played last night (back-to-back)"))
    if c.get('rest'): cons.insert(0, "Star on a back-to-back: rest / minutes-limit risk — check the injury report before tip-off.")
    if c.get('mins_down'): cons.insert(0, f"Minutes down: {c['min_l5']} a game over his last 5 vs {c['mp']:.1f} this season — not a bet or Consistent pick.")
    if c.get('blow'): cons.insert(0, f"Spread {float(c['sp']):+.1f}: blowout risk, starters may sit the 4th quarter.")
    if home or road: F.append(dict(d='info', t=f"This season over {line}: home {H(home)}/{len(home)}, road {H(road)}/{len(road)}"))
    if lhome or lroad: F.append(dict(d='info', t=f"Last season over {line}: home {H(lhome)}/{len(lhome)}, road {H(lroad)}/{len(lroad)}"))
    if vs: F.append(dict(d=up(H(vs)/len(vs) >= .5), t=f"Vs {opp} (this + last season): over {line} in {H(vs)} of {len(vs)}"))
    _ar = [x for x in ty + ly if (x['venue'] == 'Home' if ha == 'H' else (x['venue'] == 'Road' and x['opp'] == opp))]   # v7.0 (user 2026-11-03): tonight's arena
    if len(_ar) >= 2: F.insert(0, dict(d='up' if H(_ar)/len(_ar) >= .6 else 'down' if H(_ar)/len(_ar) <= .4 else 'info', t=f"At tonight's arena ({'home' if ha == 'H' else opp + ' building'}, this + last season): over {line} in {H(_ar)} of {len(_ar)}"))
    c['arena'] = (H(_ar), len(_ar))
    _vv = [gv(x, fld) for x in vs]; c['h2h'] = (round(sum(_vv)/len(_vv), 1), len(_vv)) if _vv else (None, 0)   # v7.1 #3: average vs tonight's opponent
    if c.get('dvp_rank'): F.insert(0, dict(d='up' if c['dvp_rank'][0] <= 10 else 'down' if c['dvp_rank'][0] >= 21 else 'info', t=f"Matchup: {opp} ranks {c['dvp_rank'][0]} of {c['dvp_rank'][1]} in {UNITW[mkt]} allowed to {c['pos']}s (1 = allows the most; early-season sample, half weight)" + (" — tough matchup, not a bet" if c.get('tough') else '')))
    if n10 >= 4 and (h10/n10 >= .6 or h10/n10 <= .4):
        (pros if h10/n10 >= .6 else cons).append(f"Went over {line} in {h10} of his last {n10} games{' (incl. last season)' if any(x.get('ly') for x in xs) else ''}.")
    if not ty and not ly: cons.append("No game logs yet: chance leans on season averages.")
    if name in QS: cons.insert(0, "Listed questionable — check status before tip-off.")
    _bk = books_for(name, mkt, line); _pr = max(_bk.values()) if _bk else None; _bb = max(_bk, key=_bk.get) if _bk else None
    if _pr is None: cons.append(f"No sportsbook price found; in range on model odds ({amer(ps):+d}).")
    else: pros.insert(1, f"Best of {len(_bk)} book{'s' if len(_bk) > 1 else ''}: {_bb} {_pr:+d} (model {ps:.0%} vs book {imp(_pr):.0%}).")
    ups = [f['t'] for f in F if f['d'] == 'up']; downs = [f['t'] for f in F if f['d'] == 'down']
    conf = "High" if ps >= .60 and n10 >= 5 and h10/n10 >= .6 else "Medium" if ps >= .56 else "Low"
    _off = _pr is not None and abs(ps - imp(_pr)) > .20   # v6.2 (user 2026-10-27 Tatum 2+ 3PM -650 vs model 41%): model far from the book -> projection stale
    _skip = _pr is not None and (ps <= imp(_pr) or not in_range(_pr) or _off)
    if _off: cons.insert(0, f"Model {ps:.0%} vs {_bb} {imp(_pr):.0%}: projection likely out of date (role/minutes/injury) — don't use.")
    _pu = _pr if _pr is not None else amer(ps)
    covered = n10 >= 5 and h10/n10 >= max(.4, imp(_pu)); ls_cover = _pu > 0 and covered   # v5.3 long shots he has been clearing
    if _skip: conf = "Low"; cons.insert(0, (f"Price {_bb} {_pr:+d} is outside the window (-110 to +400) — skip." if not in_range(_pr) else f"Book line {line} at {_bb} {_pr:+d} needs {imp(_pr):.0%}; model {ps:.0%} — skip."))
    gm = next(g for g in GAMES if team in g.split(' @ '))
    # v5 card data (user 2026-10-24 "I like the first 5"): last-10 bars, line ladder, minutes, colored flags
    recent = [dict(d=x['date'], v=gv(x, fld), ly=bool(x.get('ly')), opp=x['opp'], h=x['venue'] == 'Home') for x in xs]
    step = 2 if mkt in ('Points', 'PRA') else 1; ladder = []
    for Lx in (line - step, line, line + step, line + 2*step):
        if Lx < (0.5 if st == 'tp' else 1.5): continue
        px = hblend(nb_ge(c['lam'], int(Lx) + 1, rr), name, fld, Lx, ha, opp); bkx = books_for(name, mkt, Lx)
        ladder.append(dict(line=Lx, pct=round(px, 3), fair=amer(px), book=(max(bkx.values()) if bkx else None), pick=(Lx == line)))
    sline = (f"{N[6]:.1f} PTS · " if N and len(N) > 6 and N[6] is not None else "") + (f"{N[3]:.1f} REB · {N[4]:.1f} AST · {N[5]:.1f} 3PM in {N[1]} G" if N else f"Last season {L['trb']:.1f} REB · {L['ast']:.1f} AST · {L['tp']:.1f} 3PM")
    return dict(sport="NBA", tier=tier, key=f"{DATE}_NBA_{slug(name)}_{mkt}", date=DATE, rank=rank, player=name, player_id='nba-' + slug(name), team=team, opp=opp,
        matchup=f"{team} {'vs' if ha == 'H' else '@'} {opp}", game=gm, away=gm.split(' @ ')[0], home=gm.split(' @ ')[1], start=GAMES[gm] + " ET",
        venue="Home" if ha == 'H' else "Road", market=mkt, side="Over", line=line, line_source=("book" if _pr is not None else "model"), model="nba-v7.4",
        p_over=round(po, 3), p_under=round(1-po, 3), model_pct=round(ps, 3), fair_odds=amer(ps), price_used=(_pr if _pr is not None else amer(ps)), price_source=(_bb or "model"), books=_bk or None, n_books=len(_bk), best_book=_bb,
        recent=recent, ladder=ladder, min_l3=c.get('min_l3'), min_trend=round(c['m_tr'], 2), usage_up=bool(c.get('use_txt')), usage_txt=c.get('use_txt'), questionable=name in QS,
        band=band(_pr if _pr is not None else amer(ps)), b2b=bool(c.get('b2b')), opp_b2b=bool(c.get('ob2b')), core=bool(c.get('core')), venue_weak=bool(c.get('venue_weak')), role_up=bool(c.get('role_up')), team_total=TT.get(c['team']), form_ok=bool(c.get('form_ok')), mins_down=bool(c.get('mins_down')), arena_hits=c['arena'][0], arena_n=c['arena'][1], dvp_rank=(c['dvp_rank'][0] if c.get('dvp_rank') else None), dvp_of=(c['dvp_rank'][1] if c.get('dvp_rank') else None), dvp_pos=c.get('pos'), tough=bool(c.get('tough')), h2h_avg=c['h2h'][0], h2h_n=c['h2h'][1], min_l5=c.get('min_l5'), min_season=(round(c['mp'], 1) if c.get('mp') else None), new_starter=bool(c.get('f_role', 1) > 1), fga_l5=(c['shots'][0] if c.get('shots') else None), fga_avg=(c['shots'][1] if c.get('shots') else None), tpa_l5=(c['shots'][2] if c.get('shots') else None), tpa_avg=(c['shots'][3] if c.get('shots') else None), season_at_line=(f"{c['season_at'][0]}/{c['season_at'][1]}" if c.get('season_at') and c['season_at'][1] else None), venue_split=(f"{c['vsplit'][0]}/{c['vsplit'][1]}" if c.get('vsplit') and c['vsplit'][1] else None), blowout_risk=bool(c.get('blow')), rest_risk=bool(c.get('rest')),
        fanduel_odds=None, novig_odds=None, fanduel_implied=None, novig_implied=None, hit_rate=f"{h10}/{n10}" if n10 else None,
        confidence=conf, long_shot=(_pr if _pr is not None else amer(ps)) > 0, verdict=(f"Skip: {_bb} {_pr:+d} at {line} is no value" if _skip else "Long shot (plus money): bet only at fair odds or better" if (_pr if _pr is not None else amer(ps)) > 0 else {"High": "Take it", "Medium": "Playable at the right price", "Low": "Pass or tiny stake"}[conf]),
        proj=round(c['lam'], 2), edge_score=round(min(c['score'], .3) if _skip else c['score'], 3), skip=_skip, covered=covered, ls_cover=ls_cover, model_raw=round(po, 3),
        ty_hits=H(ty), ty_n=len(ty), ly_hits=H(ly), ly_n=len(ly),
        ty_home_hits=H(home), ty_home_n=len(home), ty_road_hits=H(road), ty_road_n=len(road),
        ly_home_hits=H(lhome), ly_home_n=len(lhome), ly_road_hits=H(lroad), ly_road_n=len(lroad), l10_hits=h10, l10_n=n10, l20_hits=h20, l20_n=n20,
        vs_hits=H(vs), vs_n=len(vs), last5_hits=h5, last5_n=n5, pros=(pros + ups)[:4], cons=(downs + cons)[:4], factors=F[:8],
        stats=dict(season_line=sline, season_avg=round(nv, 2) if nv is not None else None, season_gp=N[1] if N else 0,
                   last_season_avg=round(lv, 2) if lv is not None else None, opp_factor=round(c['f_opp'], 2), toi_avg=round(c['mp'], 1)),
        h2h_games=[dict(date=x['date'], venue=x['venue'], v=gv(x, fld)) for x in vs][:6], actual=None, result="Pending")

rows = []
for mkt in MK:
    per = {}; top = []
    for c in sorted(cand[mkt], key=lambda c: (not c['core'], -c['score'])):   # v4: core starters first
        if per.get(c['team'], 0) >= 2: continue
        per[c['team']] = per.get(c['team'], 0) + 1; top.append(c)
        if len(top) >= 10: break
    rows += [make(c, mkt, i, "top") for i, c in enumerate(top, 1)]
    for gm in GAMES:
        a, h = gm.split(' @ ')
        if any(r['game'] == gm and r['market'] == mkt for r in rows): continue
        cs = [c for c in cand[mkt] if c['team'] in (a, h)]
        if cs:
            r = make(max(cs, key=lambda c: (c['core'], c['score'])), mkt, None, "coverage")
            r['cons'] = (r['cons'] + ["Added so every game has an over in this category; not in tonight's top 10."])[-4:]
            rows.append(r)

# ---- TOP 15 PLAYERS + alt rows: core starters only unless fewer than 15 ----
_CONF = {'High': 0, 'Medium': 1, 'Low': 2}
def top_players(rs, n=30, per_team=3):  # user 2026-10-24: top 30 NBA players, max 3 per team; v6.3 (user 2026-10-28): n = 3 per team playing
    by = {}
    for r in rs:
        if r.get('core') or (r.get('stats') or {}).get('toi_avg', 0) >= 24: by.setdefault(r['player_id'], []).append(r)   # v6.3: non-core only with 24+ min
    ranked = []
    for pid, xs in by.items():
        b = min(xs, key=lambda x: (_CONF[x['confidence']], x.get('band') != 'Steady', -(x.get('edge_score') or 0)))
        ranked.append((not any(x.get('core') for x in xs), _CONF[b['confidence']], -((b.get('edge_score') or 0) + .005*len(xs)), pid))
    ranked.sort()
    team = {r['player_id']: r['team'] for r in rs}; out, cnt = [], {}
    for x in ranked:
        t = team[x[3]]
        if cnt.get(t, 0) >= per_team: continue
        cnt[t] = cnt.get(t, 0) + 1; out.append(x[3])
        if len(out) >= n: break
    return out
_cands = []   # v6.3: every rotation player (core, or 24+ min) gets a candidate row so 'More options' can reach him
_have0 = {(r['player_id'], r['market']) for r in rows}
for mkt in MK:
    for c in cand[mkt]:
        pid = 'nba-' + slug(c['name'])
        if (c['core'] or c['mp'] >= 24) and (pid, mkt) not in _have0 and not any(x['player_id'] == pid for x in rows + _cands):
            _cands.append(make(c, mkt, None, "alt"))
TOP15 = top_players(rows + _cands, n=max(30, 3*len(OPP)))
_have = {(r['player_id'], r['market']) for r in rows}
for mkt in MK:
    for c in cand[mkt]:
        pid = 'nba-' + slug(c['name'])
        if pid in TOP15 and (pid, mkt) not in _have:
            rows.append(make(c, mkt, None, "alt")); _have.add((pid, mkt))
# v6.9 (user 2026-10-30 "3/4 options at minimum for each team … 5/6 at most"): depth rows so every team has up to 6 players
_tp = {}
for r in rows:
    if not r.get('ladder_option'): _tp.setdefault(r['team'], set()).add(r['player_id'])
_bc = {}
for mkt in MK:
    for c in cand[mkt]:
        pid = 'nba-' + slug(c['name'])
        if pid not in _bc or c['score'] > _bc[pid][0]: _bc[pid] = (c['score'], mkt, c)
for pid, (sc, mkt, c) in sorted(_bc.items(), key=lambda kv: -kv[1][0]):
    t = c['team']; have = _tp.setdefault(t, set())
    if len(have) >= 6 or pid in have: continue
    rows.append(make(c, mkt, None, "depth")); have.add(pid)
# v6.5 (user 2026-10-28 "more options … up to +300"): one plus-money ladder option per top player and market, real book price, model beats it
_lk = set()
for mkt in MK:
    for c in cand[mkt]:
        pid = 'nba-' + slug(c['name'])
        if pid not in TOP15 or not c.get('ladders'): continue
        L_, po_, ps_, pr_ = max(c['ladders'], key=lambda t: t[2] - imp(t[3]))
        if (pid, mkt, L_) in _lk: continue
        r = make(dict(c, best=(L_, po_, ps_)), mkt, None, "ladder"); r['key'] = r['key'] + f"_L{L_}"; r['ladder_option'] = True
        rows.append(r); _lk.add((pid, mkt, L_))
for r in rows:
    if r['player_id'] in TOP15: r['top_player'] = True
    if not r.get('core'): r['more_option'] = True   # v6.3: role player (24+ min, not a core starter) — browse / parlays only, never a $1 bet
json.dump(rows, open(OUT, 'w'))
print(len(rows), 'NBA rows;', sum(1 for p in pool.values() if p['core']), 'core starters;', len(LYLOG), 'players with last-season logs')
for mkt in MK:
    n_top = sum(1 for x in rows if x['market'] == mkt and x['tier'] == 'top')
    print(f"  {mkt}: {n_top} top rows")

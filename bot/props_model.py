"""NHL props model v13.8 (same math as the page's props_model.py; the retired Saves and SOG-team-regulars sections are left out).
Run: python3 props_model.py -> out_v6.json. Needs props_inputs.py (nhl_inputs.py), gl.json, logs/last.txt, logs/calib.json."""
import json, math, os
from collections import defaultdict
FULLT = {"Washington Capitals": "WSH", "New Jersey Devils": "NJD", "Vegas Golden Knights": "VGK", "Vancouver Canucks": "VAN", "Anaheim Ducks": "ANA", "St. Louis Blues": "STL", "Dallas Stars": "DAL", "Detroit Red Wings": "DET", "Ottawa Senators": "OTT", "Winnipeg Jets": "WPG", "Colorado Avalanche": "COL", "Nashville Predators": "NSH", "Boston Bruins": "BOS", "Columbus Blue Jackets": "CBJ", "Chicago Blackhawks": "CHI", "Calgary Flames": "CGY", "Tampa Bay Lightning": "TBL", "Pittsburgh Penguins": "PIT", "Montréal Canadiens": "MTL", "San Jose Sharks": "SJS", "New York Rangers": "NYR", "New York Islanders": "NYI", "Los Angeles Kings": "LAK", "Seattle Kraken": "SEA", "Utah Mammoth": "UTA", "Minnesota Wild": "MIN", "Buffalo Sabres": "BUF", "Carolina Hurricanes": "CAR", "Philadelphia Flyers": "PHI", "Edmonton Oilers": "EDM", "Florida Panthers": "FLA", "Toronto Maple Leafs": "TOR"}
exec(open(os.environ.get("PROPS_INPUTS", "props_inputs.py")).read())
PRICES = globals().get("PRICES") or {}
import re as _re, unicodedata as _ud
def NK(n):
    n = _re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or ''); n = _ud.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = _re.sub(r"[.'’]", '', n); n = _re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return _re.sub(r'\s+', ' ', n).strip()
PRICES = {f"{NK(k.split('|')[0])}|{k.split('|')[1].strip().lower()}|{float(k.split('|')[2])}": v for k, v in PRICES.items() if k.count('|') == 2}
PP1 = set(globals().get("PP1") or [])
SCRATCH = set(globals().get("SCRATCH") or [])
B2B = set(globals().get("B2B") or [])
BOT_REC = globals().get("BOT_REC") or {}
try: CALIB = {k: v['shift'] for k, v in json.load(open('logs/calib.json'))['groups'].items()}
except Exception: CALIB = {}
def calib_key(mkt, line): return f"NHL|SOG|{'1.5' if line <= 1.5 else '2.5+'}" if mkt == 'SOG' else f"NHL|{mkt}|{'0.5' if line <= .5 else '1.5+'}"
def mkt_blend(ps, pr): return .7*ps + .3*min(.97, imp(pr)/1.045) if pr is not None else ps
TEAM = "\n".join(f"{FULLT[n]},{gp},{sf},{sa},{gf},{ga},{pp},{pk},{gp},{3*int(gp)}" for n, gp, sf, sa, gf, ga, pp, pk in (l.split('|') for l in _TS.splitlines()))
def nb_ge(lam, k, r):
    lam = max(lam, 1e-4)
    if r is None: return 1 - sum(math.exp(-lam)*lam**i/math.factorial(i) for i in range(k))
    p = r/(r+lam); c = 0.0
    for i in range(k): c += math.exp(math.lgamma(i+r)-math.lgamma(r)-math.lgamma(i+1)+r*math.log(p)+i*math.log(1-p))
    return 1-c
def amer(p): p = min(max(p, .01), .99); return round(-100*p/(1-p)) if p >= .5 else round(100*(1-p)/p)
def in_range(o, mkt=None): return -250 <= o <= -100 or 100 <= o <= 400
def band(o): return 'Steady' if o is not None and o <= -111 else 'Value'
def _norm(k):
    q = [s.strip() for s in k.split('|')]
    return f"{q[0].lower()}|{q[1].lower()}|{float(q[2])}"
def shrink(now, n, prior, k): return (n/(n+k))*now + (k/(n+k))*prior
def imp(o): return -o/(-o+100) if o < 0 else 100/(o+100)
def novig(a, b): x, y = imp(a), imp(b); return x/(x+y)
def won(v, line, side): return v > line if side == "Over" else v < line

T = {}
for ln in TEAM.splitlines():
    t, gp, sf, sa, gf, ga, pp, pk, gpk, sh = ln.split(','); T[t] = dict(gp=int(gp), sf=float(sf), sa=float(sa), gf=float(gf), ga=float(ga), pp=float(pp), pk=float(pk), sh=int(sh)/int(gpk))
LG = dict(gf=sum(x['gf'] for x in T.values())/32, sa=sum(x['sa'] for x in T.values())/32, sh=sum(x['sh'] for x in T.values())/32, pk=sum(x['pk'] for x in T.values())/32, pp=sum(x['pp'] for x in T.values())/32)
last = {}
for tok in LAST.split():
    pid, gp, g, a, s = tok.split(':'); last[pid] = [int(gp), int(g), int(a), int(s)]
OPP, HA, GAME_OF = {}, {}, {}
for gm in GAMES:
    a, h = gm.split(' @ '); OPP[a], OPP[h] = h, a; HA[a], HA[h] = 'R', 'H'; GAME_OF[a] = GAME_OF[h] = gm
SK, GKS = {}, {}
FULLNAME = {}
for team, s in NOW.items():
    for tok in s.split():
        x = tok.split(':')
        nm = x[1].replace('_', ' ')
        if nm.endswith(' D') or nm.endswith(' E'): nm = nm[:-2]
        FULLNAME[x[0]] = nm
        if x[2] == 'G':
            GKS[(team, x[1])] = dict(id=x[0], name=nm, gp=int(x[3]), gs=int(x[4]), sv=float(x[5]), ga=int(x[6]), sa=int(x[7]))
        else:
            SK[x[0]] = dict(id=x[0], name=nm, team=team, pos=x[2], gp=int(x[3]), g=int(x[4]), a=int(x[5]), s=int(x[6]), toi=int(x[7]))
GL = json.load(open('gl.json'))
LOG = defaultdict(list)
for x in GL:
    pid = x['key'].split('_')[0]; LOG[pid].append(x)
    if ' ' in x['player'] and pid not in FULLNAME: FULLNAME[pid] = x['player']
def _blocks(fn):
    cur = None
    if not os.path.exists(fn): return
    for ln in open(fn).read().split('\n'):
        ln = ln.strip()
        if not ln: continue
        if ln.startswith('#'): cur = ln[1:]; continue
        yield cur, ln
for pid in LOG: LOG[pid].sort(key=lambda x: x['date'], reverse=True)
PRICES = {_norm(k): v for k, v in PRICES.items()}
def _pkey(pid, mkt, line): return f"{NK(FULLNAME.get(pid, ''))}|{mkt.lower()}|{float(line)}"
def price_for(pid, mkt, line):
    bk = books_for(pid, mkt, line)
    return max(bk.values()) if bk else None
def books_for(pid, mkt, line):
    e = PRICES.get(_pkey(pid, mkt, line)) or {}
    bk = {k: int(v) for k, v in (e.get('books') or {}).items() if v is not None}
    if e.get('fd') is not None: bk.setdefault('FanDuel', int(e['fd']))
    if e.get('nv') is not None: bk.setdefault('Novig', int(e['nv']))
    return bk
LAST_LOG = {}
for pid, ln in _blocks('logs/last.txt'):
    gs = []
    for t in ln.split():
        q = t.split('.'); gs.append(dict(venue='Home' if q[0] == 'H' else 'Road', opp=q[1], g=int(q[2]), a=int(q[3])))
        if len(q) > 4: gs[-1]['sog'] = int(q[4])
    LAST_LOG[pid] = gs
def splits(pid, val, line, side, opp):
    now = [x for x in LOG.get(pid, []) if x['date'] < DATE]; ly = LAST_LOG.get(pid, [])
    W = lambda xs: (lambda ys: (sum(won(val(x), line, side) for x in ys), len(ys)))([x for x in xs if val(x) is not None])
    rec = now + ly
    return dict(now=now, ly=ly, l5=W(now[:5]) if len(now) >= 5 else W(rec[:5]), l10=W(rec[:10]), l20=W(rec[:20]),
                vs=W([x for x in rec if x['opp'] == opp]), ly_all=W(ly), ly_h=W([x for x in ly if x['venue'] == 'Home']), ly_r=W([x for x in ly if x['venue'] == 'Road']))
def hblend(pm, pid, val, line, side, ha, opp):
    p_side = pm if side == 'Over' else 1 - pm
    now = [x for x in LOG.get(pid, []) if x['date'] < DATE]; ly = LAST_LOG.get(pid, [])
    num = den = 0.0
    for x, w in [(x, 1.3 if i < 5 else 1.0) for i, x in enumerate(now)] + [(x, .35) for x in ly]:
        if x['venue'] == ('Home' if ha == 'H' else 'Road'): w *= 1.2
        if x['opp'] == opp: w *= 1.5
        if val(x) is None: continue
        num += w*won(val(x), line, side); den += w
    if den == 0: return p_side
    emp = (num + 8*p_side)/(den + 8)
    r = .78*p_side + .22*emp
    return .58 + (r - .58)*.5 if r > .58 else r
PRIOR = {'F': dict(g=.20, a=.25), 'D': dict(g=.06, a=.22)}
LG_SV = 0.900
def gk_sv(team):
    nm, st = STARTERS[team]; g = GKS[(team, nm)] if (team, nm) in GKS else max((v for (t, _), v in GKS.items() if t == team), key=lambda v: v['gs'])
    gl = GK_LAST.get(g['id'])
    prior = ((gl[1]*gl[0] + .9*20)/(gl[0]+20)) if gl else .9
    return g, shrink(g['sv'], g['gs'], prior, 25), st

rows = []
VAL = {"Goals": lambda x: x['g'], "Assists": lambda x: x['a'], "Points": lambda x: x['g'] + x['a'], "SOG": lambda x: x.get('sog')}
cand = {"Goals": [], "Assists": [], "Points": [], "SOG": []}
for pid, p in SK.items():
    team = p['team']
    if team not in OPP: continue
    if p['gp'] < 2 or p['toi'] < 600 or p['name'].replace(' ', '_') in INJ_NAMES.get(team, set()) or p['name'] in SCRATCH: continue
    if p['gp'] <= max(T[team]['gp'], max(q['gp'] for q in SK.values() if q['team'] == team)) - 2: continue
    opp = OPP[team]; ha = HA[team]
    L = last.get(pid); P0 = PRIOR['D' if p['pos'] == 'D' else 'F']
    rook = not (L and L[0] >= 10)
    lg_, la_ = (L[1]/L[0], L[2]/L[0]) if not rook else (P0['g'], P0['a'])
    rate = dict(g=shrink(p['g']/p['gp'], p['gp'], lg_, 30), a=shrink(p['a']/p['gp'], p['gp'], la_, 30))
    o = T[opp]; oga = shrink(o['ga'], o['gp'], LG['gf'], 12); f_opp = 1 + .5*(oga/LG['gf'] - 1)
    g, gsv, gst = gk_sv(opp); f_gk = 1 + .5*(((1-gsv)/(1-LG_SV)) - 1)
    f_ha = 1.08 if ha == 'H' else 0.92
    key = f"{team}@{opp}" if ha == 'R' else f"{opp}@{team}"; fd = FD.get(key); f_env = 1.0; env_txt = None
    if fd:
        pw = novig(fd['ml'][team], fd['ml'][opp]); ov = novig(fd['over'], fd['under']); tot = fd['total'] + (ov - .5)*1.6
        tg = tot*(.5 + (pw - .5)*.55); f_env = 1 + .35*(tg/LG['gf'] - 1); env_txt = (tg, fd)
    else:
        tg = (shrink(T[team]['gf'], T[team]['gp'], LG['gf'], 10) + oga)/2; f_env = 1 + .2*(tg/LG['gf'] - 1); env_txt = (tg, None)
    opp_sh = shrink(o['sh'], o['gp'], LG['sh'], 10); opk = shrink(o['pk'], o['gp'], LG['pk'], 10)
    oppf = (opp_sh/LG['sh'])*((1-opk)/(1-LG['pk'])); f_pp = 1 + .25*.5*(oppf - 1) if p['toi'] >= 1000 else 1.0
    mult_g = f_opp*f_gk*f_ha*f_env*f_pp; mult_a = f_opp*f_ha*f_env*f_pp
    lam = dict(g=rate['g']*mult_g, a=rate['a']*mult_a); lam['p'] = lam['g'] + lam['a']
    _tl = [x for x in LOG.get(pid, []) if x.get('toi') and ':' in str(x['toi']) and x['date'] < DATE][:3]
    toi_tr = None
    if len(_tl) >= 3 and p['toi'] >= 600:
        _m = sum(int(str(x['toi']).split(':')[0])*60 + int(str(x['toi']).split(':')[1]) for x in _tl)/3
        toi_tr = _m/p['toi']; _f = min(1.1, max(.9, toi_tr**.7)); lam = {k: v*_f for k, v in lam.items()}
    ls_ = (L[3]/L[0]) if not rook else (1.5 if p['pos'] == 'D' else 1.9)
    osa_ = shrink(o['sa'], o['gp'], LG['sa'], 12); f_sa = 1 + .5*(osa_/LG['sa'] - 1)
    lam['s'] = shrink(p['s']/p['gp'], p['gp'], ls_, 12)*f_sa*(1.08 if ha == 'H' else .92)*(min(1.1, max(.9, toi_tr**.7)) if toi_tr else 1)
    if fd: lam['s'] *= 1 + .1*(.5 - novig(fd['ml'][team], fd['ml'][opp]))
    lam['s'] *= f_pp
    _s5 = [x.get('sog') for x in LOG.get(pid, []) if x['date'] < DATE and x.get('sog') is not None][:5]
    f_vol = min(1.07, max(.93, ((sum(_s5)/len(_s5))/(p['s']/p['gp']))**.5)) if len(_s5) >= 4 and p['gp'] and p['s'] else 1.0
    lam['s'] *= f_vol
    pp1 = p['name'] in PP1; f_pp1 = 1.06 if pp1 else 1.0
    f_rest = (.96 if team in B2B else 1.0)*(1.04 if opp in B2B else 1.0)
    lam = {k: v*f_pp1*f_rest for k, v in lam.items()}
    _shots = p['s'] + (L[3] if not rook else 0); _goals = p['g'] + (L[1] if not rook else 0)
    sh_pct = shrink(_goals/max(1, _shots), _shots, .045 if p['pos'] == 'D' else .105, 150)
    g_sh = lam['s']*sh_pct*f_gk*(f_env**.5)
    lam['g'] = .5*lam['g'] + .5*g_sh; lam['p'] = lam['g'] + lam['a']
    opts = {"Goals": [(.5, nb_ge(lam['g'], 1, None))], "Assists": [(.5, nb_ge(lam['a'], 1, 25.0))],
            "Points": [(.5, nb_ge(lam['p'], 1, 6.0)), (1.5, nb_ge(lam['p'], 2, 6.0))],
            "SOG": [(l, nb_ge(lam['s'], int(l + .5), 10.0)) for l in (1.5, 2.5, 3.5, 4.5) if l == 1.5 or lam['s'] >= l + .8]}
    blend = dict(g=(.5*p['g']/p['gp'] + .5*lg_) if not rook else .6*p['g']/p['gp'],
                 a=(.5*p['a']/p['gp'] + .5*la_) if not rook else .6*p['a']/p['gp'])
    blend['p'] = blend['g'] + blend['a']
    blend['s'] = (.5*p['s']/p['gp'] + .5*ls_) if not rook else .6*p['s']/p['gp']
    ctx = dict(f_vol=f_vol, sh_pct=sh_pct, g_sh=g_sh, pp1=pp1, b2b=team in B2B, ob2b=opp in B2B, f_sa=f_sa, osa=osa_, toi_tr=toi_tr, p=p, opp=opp, ha=ha, lam=lam, f_opp=f_opp, f_gk=f_gk, gk=g, gsv=gsv, gst=gst, env=env_txt, oppf=oppf, opp_sh=opp_sh, opk=opk, L=L, rook=rook)
    for mkt, ol in opts.items():
        best = None
        vf = VAL[mkt]
        _bl = [l for l, _ in ol if price_for(pid, mkt, l) is not None]
        if not _bl:
            _bl = sorted({float(k.split('|')[2]) for k in PRICES if k.startswith(NK(FULLNAME.get(pid, '')) + '|' + mkt.lower() + '|')})
            if _bl: ol = [(l, nb_ge(lam['s'], int(l + .5), 10.0) if mkt == 'SOG' else nb_ge(lam[{'Points': 'p', 'Assists': 'a', 'Goals': 'g'}[mkt]], int(l + .5), {'Points': 6.0, 'Assists': 25.0, 'Goals': None}[mkt])) for l in _bl]
        elif _bl: ol = [(l, po) for l, po in ol if l in _bl]
        for line, po in ol:
            side = "Over"
            ps = hblend(po, pid, vf, line, side, ha, opp)
            if mkt == 'Points' and line == .5: ps = min(.75, ps + .05)
            elif mkt == 'SOG': ps = max(.05, ps - (.06 if line == 1.5 else .03))
            ps = min(.9, max(.03, ps + CALIB.get(calib_key(mkt, line), 0.0)))
            pr = price_for(pid, mkt, line)
            ps = mkt_blend(ps, pr)
            if pr is not None: bk = (1, ps - imp(pr))
            else:
                if not in_range(max(amer(ps), -200) if (mkt == 'Points' and line == .5 and amer(ps) >= -260) else amer(ps), mkt): continue
                bk = (0, ps)
            if best is None or bk > bkey: best = (line, po, ps, side); bkey = bk
        if best: cand[mkt].append((blend[{"Goals": 'g', "Assists": 'a', "Points": 'p', "SOG": 's'}[mkt]], pid, best, ctx))

def make(pid, mkt, rank, best, c, tier):
    p = c['p']; line, po, ps, side = best; st = {"Goals": 'g', "Assists": 'a', "Points": 'p', "SOG": 's'}[mkt]
    val = VAL[mkt]
    log = LOG.get(pid, []); opp = c['opp']; ha = c['ha']; team = p['team']
    log = [x for x in log if x['date'] < DATE and val(x) is not None]
    S = splits(pid, val, line, side, opp)
    l5 = log[:5]; h5 = sum(won(val(x), line, side) for x in l5)
    home = [x for x in log if x['venue'] == 'Home']; road = [x for x in log if x['venue'] == 'Road']
    h2h = [x for x in log if x['opp'] == opp]
    hh = sum(won(val(x), line, side) for x in home); rh = sum(won(val(x), line, side) for x in road)
    name = FULLNAME.get(pid, p['name'])
    word = f"{side.lower()} {line}"
    pros, cons, F = [], [], []
    pros.append(f"Model gives the {word} a {ps:.0%} chance (fair odds {amer(ps):+d}).")
    if len(l5) >= 4:
        if h5 >= 4: pros.append(f"Hit the {word} in {h5} of his last {len(l5)} games.")
        elif h5 <= 2: cons.append(f"Only {h5} of his last {len(l5)} games went the {side.lower()} way.")
    vn = home if ha == 'H' else road; vh = hh if ha == 'H' else rh
    if len(vn) >= 2 and (vh/len(vn) >= .6 or vh/len(vn) <= .4):
        (pros if vh/len(vn) >= .6 else cons).append(f"This season {'at home' if ha=='H' else 'on the road'}: {vh} of {len(vn)}.")
    vsh, vsn = S['vs']
    if vsn: F.append(dict(d='up' if vsh/vsn >= .6 else 'down' if vsh/vsn <= .4 else 'info', t=f"vs {opp} (both seasons): {vsh} of {vsn} went the {side.lower()} way"))
    _ly = [x for x in LAST_LOG.get(pid, []) if val(x) is not None]
    _ar = [x for x in log + _ly if (x['venue'] == 'Home' if ha == 'H' else (x['venue'] == 'Road' and x['opp'] == opp))]
    arena_h, arena_n = sum(won(val(x), line, side) for x in _ar), len(_ar)
    if arena_n >= 2:
        F.insert(0, dict(d='up' if arena_h/arena_n >= .6 else 'down' if arena_h/arena_n <= .4 else 'info', t=f"At tonight's arena ({'home' if ha == 'H' else opp + ' building'}, both seasons): over {line} in {arena_h} of {arena_n}"))
    up = lambda good: 'up' if good else 'down'
    if st == 's' and abs(c['f_sa'] - 1) >= .03: F.append(dict(d=up(c['f_sa'] > 1), t=f"{opp} allows {T[opp]['sa']:.1f} shots a game ({c['f_sa']:.2f}x league)"))
    if st != 's' and abs(c['f_opp'] - 1) >= .03: F.append(dict(d=up(c['f_opp'] > 1), t=f"{opp} allows {T[opp]['ga']:.2f} goals a game ({c['f_opp']:.2f}x league)"))
    if st in 'gp' and abs(c['f_gk'] - 1) >= .03: F.append(dict(d=up(c['f_gk'] > 1), t=f"Opposing goalie {c['gk']['name']} ({c['gst'].lower()}): {c['gsv']:.3f} blended save %"))
    if c['env']:
        tg, fd = c['env']
        F.append(dict(d=up(tg > LG['gf']) if abs(tg/LG['gf']-1) >= .06 else 'info',
                      t=(f"FanDuel total {fd['total']} -> {team} expected {tg:.1f} goals" if fd else f"Game environment (model, no FanDuel total read): {team} expected {tg:.1f} goals")))
    if abs(c['oppf'] - 1) >= .12 and p['toi'] >= 1000: F.append(dict(d=up(c['oppf'] > 1), t=f"{opp} PK {T[opp]['pk']:.0%} -> {'easier' if c['oppf'] > 1 else 'tougher'} power plays"))
    F.append(dict(d='info', t=f"{p['toi']//60}:{p['toi']%60:02d} ice time a game this season"))
    if c.get('pp1'): F.insert(0, dict(d='up', t="On the first power-play unit tonight"))
    if mkt == 'Goals': F.insert(0, dict(d='info', t=f"Goal model: {c['lam']['s']:.1f} projected shots x {c['sh_pct']:.1%} shooting x goalie = {c['g_sh']:.2f} goals from shots"))
    if c.get('ob2b'): F.insert(0, dict(d='up', t=f"{opp} played last night (second game of a back-to-back)"))
    if c.get('b2b'): F.insert(0, dict(d='down', t=f"{team} played last night (back-to-back)"))
    if abs((c.get('f_vol') or 1) - 1) >= .03 and mkt in ('SOG', 'Goals'): F.insert(0, dict(d=up(c['f_vol'] > 1), t=f"Shots last 5 games {'up' if c['f_vol'] > 1 else 'down'} vs his season rate"))
    if c.get('toi_tr') and abs(c['toi_tr'] - 1) >= .08: F.insert(0, dict(d=up(c['toi_tr'] > 1), t=f"Ice time trending {'up' if c['toi_tr'] > 1 else 'down'}: last 3 games {c['toi_tr']:.0%} of his season average"))
    if not log: cons.append("Not in the tracker's game log yet: hit rates and last-5 use season totals only.")
    _pe = PRICES.get(_pkey(pid, mkt, line)) or {}; _bk = books_for(pid, mkt, line); _pr = price_for(pid, mkt, line)
    _psrc = max(_bk, key=_bk.get) if _bk else "model"
    if _pr is None: cons.append(f"No sportsbook price found; fair odds {amer(ps):+d} from the model. Bet only at {amer(ps):+d} or better.")
    elif len(_bk) > 1 and ps > imp(_pr): pros.insert(1, f"Best of {len(_bk)} books: {_psrc} {_pr:+d} (" + ", ".join(f"{k} {v:+d}" for k, v in sorted(_bk.items(), key=lambda kv: -kv[1])) + ").")
    else:
        _t = f"{_psrc} {_pr:+d}: model {ps:.0%} vs book {imp(_pr):.0%} (fair {amer(ps):+d})."
        pros.insert(1, _t) if ps > imp(_pr) else cons.insert(0, _t)
    if c['rook']: cons.insert(0, "No last-season totals loaded (rookie or not found), so the projection leans on a league-average prior.")
    ups = [f['t'] for f in F if f['d'] == 'up']; downs = [f['t'] for f in F if f['d'] == 'down']
    h10, n10 = S['l10']; h20, n20 = S['l20']; hly, nly = S['ly_all']
    if n20 >= 15:
        r20 = h20/n20
        if r20 >= .6: pros.append(f"Last {n20} games (both seasons): {h20} of {n20} went the {side.lower()} way.")
        elif r20 <= .45: cons.append(f"Last {n20} games (both seasons): only {h20} of {n20} went the {side.lower()} way.")
    if nly >= 30:
        rly = hly/nly
        if rly >= .58: pros.append(f"Last season: {hly} of {nly} would have hit.")
        elif rly <= .45: cons.append(f"Last season: only {hly} of {nly} would have hit.")
    pm = po
    if abs(ps - pm) >= .02: F.append(dict(d='up' if ps > pm else 'down', t=f"Hit-rate blend moved the model {pm:.0%} -> {ps:.0%} (recent form, last season, {'home' if ha=='H' else 'road'} games, vs {opp})"))
    pros = (pros + ups)[:4]; cons = (downs + cons)[:4]
    hit_ok = n10 >= 5 and h10/n10 >= .6
    thr = .55 if mkt in ("Assists", "Points") else .58
    conf = "High" if ps >= .60 and hit_ok else "Medium" if ps >= thr else "Low"
    _off = _pr is not None and abs(ps - imp(_pr)) > .20
    _skip = _pr is not None and (ps <= imp(_pr) or not in_range(_pr, mkt) or _off)
    if _off: cons.insert(0, f"Model {ps:.0%} vs {_psrc} {imp(_pr):.0%}: projection likely out of date — don't use.")
    _pu = _pr if _pr is not None else amer(ps)
    covered = n10 >= 5 and h10/n10 >= max(.4, imp(_pu))
    ls_cover = _pu > 0 and covered
    if _skip: conf = "Low"; cons.insert(0, f"Book line {line} at {_psrc} {_pr:+d} needs {imp(_pr):.0%}; model {ps:.0%} — skip.")
    gm = GAME_OF[team]
    L = c['L']
    ly_avg = None if c['rook'] else round(((L[1]+L[2]) if st == 'p' else (L[1] if st == 'g' else L[3] if st == 's' else L[2]))/L[0], 2)
    _rec = [dict(d=x['date'], v=val(x), ly=False, opp=x['opp'], h=x['venue'] == 'Home') for x in log[:10]]
    if len(_rec) < 10: _rec += [dict(d='LY', v=val(x), ly=True, opp=x['opp'], h=x['venue'] == 'Home') for x in LAST_LOG.get(pid, []) if val(x) is not None][:10 - len(_rec)]
    def _lp(Lx):
        rr = {'g': None, 'a': 25.0, 'p': 6.0, 's': 10.0}[st]
        px = hblend(nb_ge(c['lam'][st], int(Lx + .5), rr), pid, val, Lx, 'Over', ha, opp)
        if mkt == 'Points' and Lx == .5: px = min(.75, px + .05)
        elif mkt == 'SOG': px = max(.05, px - (.06 if Lx == 1.5 else .03))
        px = min(.9, max(.03, px + CALIB.get(calib_key(mkt, Lx), 0.0)))
        bk = books_for(pid, mkt, Lx); bp = max(bk.values()) if bk else None
        return mkt_blend(px, bp), bp
    _lad = []
    for Lx in {'Points': (.5, 1.5, 2.5), 'Assists': (.5, 1.5), 'Goals': (.5, 1.5), 'SOG': (1.5, 2.5, 3.5, 4.5)}[mkt]:
        px, bp = _lp(Lx); _lad.append(dict(line=Lx, pct=round(px, 3), fair=amer(px), book=bp, pick=(Lx == line)))
    _ml3 = round(c['toi_tr']*p['toi']/60, 1) if c.get('toi_tr') else None
    return dict(recent=_rec, ladder=_lad, min_l3=_ml3, tier=tier, key=f"{DATE}_{pid}_{mkt}", date=DATE, rank=rank, player=name, player_id=pid, team=team, opp=opp,
        matchup=f"{team} {'vs' if ha=='H' else '@'} {opp}", game=gm, away=gm.split(' @ ')[0], home=gm.split(' @ ')[1], start=GAMES[gm]+" ET",
        venue="Home" if ha == 'H' else "Road", market=mkt, side=side, line=line, line_source="model", model="v13.2",
        p_over=round(po, 3), p_under=round(1-po, 3), model_pct=round(ps, 3), fair_odds=amer(ps), price_used=(_pr if _pr is not None else amer(ps)), price_source=_psrc, long_shot=(_pr if _pr is not None else amer(ps)) > 0,
        books=_bk or None, n_books=len(_bk), best_book=(_psrc if _bk else None), band=band(_pr if _pr is not None else amer(ps)), pp1=bool(c.get('pp1')), b2b=bool(c.get('b2b')), opp_b2b=bool(c.get('ob2b')),
        fanduel_odds=_pe.get('fd'), novig_odds=_pe.get('nv'), fanduel_implied=(round(imp(_pe['fd']), 3) if _pe.get('fd') is not None else None), novig_implied=(round(imp(_pe['nv']), 3) if _pe.get('nv') is not None else None),
        hit_rate=f"{h10}/{n10}" if n10 else None, confidence=conf, skip=_skip, covered=covered, ls_cover=ls_cover, verdict=(f"Skip: {_psrc} {_pr:+d} at {line} is no value") if _skip else ("Long shot (plus money): bet only at fair odds or better" if amer(ps) > 0 else {"High": "Take it", "Medium": "Playable at the right price", "Low": "Pass or tiny stake"}[conf]),
        proj=round(c['lam'][st], 2), ty_home_hits=hh, ty_home_n=len(home), ty_road_hits=rh, ty_road_n=len(road), ty_hits=hh+rh, ty_n=len(home)+len(road), ly_hits=S['ly_all'][0], ly_n=S['ly_all'][1], ly_home_hits=S['ly_h'][0], ly_home_n=S['ly_h'][1], ly_road_hits=S['ly_r'][0], ly_road_n=S['ly_r'][1],
        l10_hits=h10, l10_n=n10, l20_hits=h20, l20_n=n20, vs_hits=S['vs'][0], vs_n=S['vs'][1], model_raw=round(pm, 3), arena_hits=arena_h, arena_n=arena_n,
        last5_hits=h5, last5_n=len(l5), pros=pros, cons=cons, factors=F[:7],
        stats=dict(season_line=f"{p['g']} G · {p['a']} A · {p['s']} SOG in {p['gp']} GP", season_avg=round((p['g']+p['a'] if st=='p' else p[st])/p['gp'], 2),
                   season_gp=p['gp'], last_season_avg=ly_avg, opp_factor=round(c['f_opp'], 2), opp_goals_allowed=T[opp]['ga'], goalie=c['gk']['name'],
                   goalie_status=c['gst'], goalie_sv=round(c['gsv'], 3), h2h_gp=len(h2h), toi_avg=round(p['toi']/60, 1)),
        h2h_games=[dict(date=x['date'], venue=x['venue'], g=x['g'], a=x['a'], s=x.get('sog', 0)) for x in h2h][:6], team_total=(round(c['env'][0], 2) if c.get('env') else None), actual=None, result="Pending")

def edge_score(x, mkt):
    _, pid, best, c = x; line, po, ps, side = best
    h, k = splits(pid, VAL[mkt], line, side, c['opp'])['l10']
    pr = price_for(pid, mkt, line)
    pts = .03 if (mkt == 'Points' and line == .5) else 0
    _br = BOT_REC.get(FULLNAME.get(pid, '')) or [0, 0]
    pts -= .03 if _br[1] >= 5 and _br[0]/_br[1] <= .2 else 0
    pts -= .02 if c['ha'] == 'R' else 0
    pts -= .03 if not (c['p']['toi'] >= 1080 or c.get('pp1')) else 0
    return .8*ps + .2*((h + 5*ps)/(k + 5)) - (.02 if k < 5 else 0) + ((ps - imp(pr)) if pr is not None else 0) + pts
def pick_top(xs, mkt, n):
    out, per = [], {}
    for x in sorted(xs, key=lambda x: -edge_score(x, mkt)):
        t = x[3]['p']['team']
        if per.get(t, 0) >= 2: continue
        per[t] = per.get(t, 0) + 1; out.append(x)
        if len(out) >= n: break
    return out
for mkt in ("Goals", "Assists", "Points", "SOG"):
    for i, x in enumerate(pick_top(cand[mkt], mkt, 15), 1):
        _, pid, best, c = x; r = make(pid, mkt, i, best, c, "top"); r['edge_score'] = round(edge_score(x, mkt), 3); rows.append(r)
for gm in GAMES:
    a, h = gm.split(' @ ')
    for mkt in ("Goals", "Assists", "Points", "SOG"):
        if any(r['game'] == gm and r['market'] == mkt for r in rows): continue
        cs = [x for x in cand[mkt] if x[3]['p']['team'] in (a, h)]
        if not cs: continue
        x = max(cs, key=lambda x: x[2][2]); r = make(x[1], mkt, None, x[2], x[3], "coverage")
        r['cons'] = (r['cons'] + ["Added so every game has a prop in this category; not in tonight's top 15."])[-4:]
        rows.append(r)
_CONF = {'High': 0, 'Medium': 1, 'Low': 2}
def top_players(rs, n=30, per_team=3):
    by = {}
    for r in rs: by.setdefault(r['player_id'], []).append(r)
    def core(xs):
        toi = max(((x.get('stats') or {}).get('toi_avg') or 0) for x in xs)
        return toi >= 18.0 or any(x.get('pp1') for x in xs)
    ranked = []
    for pid, xs in by.items():
        b = min(xs, key=lambda x: (_CONF[x['confidence']], not (x['market'] == 'Points' and x['line'] == .5), -(x.get('edge_score') or 0)))
        ranked.append((not core(xs), _CONF[b['confidence']], -((b.get('edge_score') or 0) + .005*len(xs)), pid))
    ranked.sort()
    team = {r['player_id']: r['team'] for r in rs}; out, cnt = [], {}
    for x in ranked:
        t = team[x[3]]
        if cnt.get(t, 0) >= per_team: continue
        cnt[t] = cnt.get(t, 0) + 1; out.append(x[3])
        if len(out) >= n: break
    return out
TOP15 = top_players(rows)
_have = {(r['player_id'], r['market']) for r in rows}
for mkt in ("Goals", "Assists", "Points", "SOG"):
    for x in cand[mkt]:
        _, pid, best, c = x
        if pid in TOP15 and (pid, mkt) not in _have:
            r0 = make(pid, mkt, None, best, c, "alt"); r0['edge_score'] = round(edge_score(x, mkt), 3); rows.append(r0); _have.add((pid, mkt))
_pl_rows = {}
for r in rows: _pl_rows.setdefault(r['team'], set()).add(r['player_id'])
_bestc = {}
for mkt in ("Points", "SOG", "Assists"):
    for x in cand[mkt]:
        _, pid, best, c = x; es = edge_score(x, mkt)
        if pid not in _bestc or es > _bestc[pid][0]: _bestc[pid] = (es, mkt, x)
_byteam = {}
for pid, (es, mkt, x) in _bestc.items():
    r0 = make(pid, mkt, None, x[2], x[3], "depth"); r0['edge_score'] = round(es, 3)
    _byteam.setdefault(r0['team'], []).append(r0)
for t, rs_ in _byteam.items():
    have = _pl_rows.get(t, set())
    for r0 in sorted(rs_, key=lambda r: -r['edge_score']):
        if len(have) >= 6: break
        if r0['player_id'] in have: continue
        rows.append(r0); have.add(r0['player_id']); _have.add((r0['player_id'], r0['market']))
    _pl_rows[t] = have
for r in rows:
    if r['player_id'] in TOP15: r['top_player'] = True
json.dump(dict(rows=rows), open('out_v6.json', 'w'))
print(f"NHL model: {len(rows)} rows, {len(GAMES)} games")

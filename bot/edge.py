"""Edge model (user 2026-11-17, ideas #1-#6). Run right after context.py, before line movement / tagging.
Usage: python3 edge.py out_v6.json out_nba.json context.json career.json nba_season_logs.txt weights.json <YYYY-MM-DD> [nhl_gamelog.json]
2026-11-20: NHL too — per-game TOI and teammate-out splits from the main page gamelog export (list of {player, date, toi, g, a, sog}).
For every Over row it builds a second projection and blends it into model_pct:
  #1 minutes first: tonight's projected minutes (L5/season blend; blowout -2, B2B -1, questionable -2, new starter up to 30) x his per-minute rate
     (NBA per-game minutes from nba_season_logs.txt; NHL / no minutes: per-game rate scaled by projected vs usual minutes)
  #2 opportunity: NBA shot volume (FGA / 3PA last 5 vs season) and, when context.json has them, potential assists / rebound chances;
     NHL individual expected goals (ixG) / shot attempts (iCF) per game. Blended 30% into the projection.
  #3 teammate out: context.json team_out lists tonight's Out teammates (NBA + NHL); his games this season without them (3+) are blended 40%.
  #4 probability curve: negative binomial (Poisson when not over-dispersed) on the projection -> chance at the line and at nearby lines (row['curve']);
     a ladder line with a book price that beats the main line by 3+ pts is noted (row['alt_note']), never auto-switched.
  #5 recency + shrinkage: games weighted 0.88^age (last season x0.6), pulled toward his career per-game rate with the weight of 6 games.
  #6 verdict: row['verdict2'] = one sentence (Take it / Lean / Pass, bot vs needed, projection vs line, top reasons) and row['drivers'] = [{k, t, x}]
     where x = how many chance points each reason moved the pick (context reasons included).
Final chance = (1 - b) x current model + b x this projection's chance, b = weights.json blend_new (default 0.35, refit monthly by learn.py).
Each component's pull is also multiplied by weights.json w[k] (learn.py shrinks reasons that did not predict hits). Rows keep p_old / p_new / drv for learn.py."""
import json, sys, math, re, unicodedata, datetime as dt
f6, fnba, fctx, fcar, flogs, fw, D = sys.argv[1:8]; fgl = sys.argv[8] if len(sys.argv) > 8 else None
def load(f):
    try: return json.load(open(f))
    except Exception: return None
o6, onba, C, car, W = load(f6), load(fnba), load(fctx) or {}, load(fcar) or {}, load(fw) or {}
WK = W.get('w') or {}; BW = float(W.get('blend_new', .35))
wk = lambda k: float(WK.get(k, 1.0))
def rows_of(o): return (o.get('rows') if isinstance(o, dict) else o) or []
impl = lambda o: 100/(o + 100) if o > 0 else -o/(-o + 100)
amer = lambda p: round(-100*p/(1 - p)) if p >= .5 else round(100*(1 - p)/p)
clamp = lambda x, a, b: max(a, min(b, x))
def norm(n):
    n = unicodedata.normalize('NFKD', n or '').encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return re.sub(r'\s+', ' ', n).strip()
# ---- NBA season logs: {norm name: [(date, min, pts, reb, ast, tpm)]} ----
LOGS, cur = {}, None
try:
    for ln in open(flogs, encoding='utf-8'):
        ln = ln.strip()
        if not ln or ln.startswith('# '): continue
        if ln.startswith('#'): cur = norm(ln[1:]); LOGS.setdefault(cur, []); continue
        p = ln.split(',')
        if cur and len(p) >= 8:
            try: LOGS[cur].append((p[0], float(p[3]), float(p[4]), float(p[5]), float(p[6]), float(p[7])))
            except ValueError: pass
except Exception: pass
STATI = {'Points': [2], 'Rebounds': [3], 'Assists': [4], 'Threes': [5], 'PRA': [2, 3, 4], 'PR': [2, 3], 'PA': [2, 4], 'RA': [3, 4]}
STATN = {'Points': [2, 3], 'Goals': [2], 'Assists': [3], 'SOG': [4]}
lv = lambda g, m, sp='NBA': sum(g[i] for i in (STATI if sp == 'NBA' else STATN)[m])
# ---- NHL gamelog export: {norm name: [(date, toi, g, a, sog)]} ----
NLOGS = {}
def toi_min(t):
    if t is None or t == '': return None
    if isinstance(t, str) and ':' in t:
        m_, s_ = t.split(':')[:2]; return int(m_) + int(s_)/60
    try: return float(t)
    except Exception: return None
try:
    gl = load(fgl) if fgl else None
    gl = (gl.get('rows') if isinstance(gl, dict) else gl) or []
    for q in gl:
        if not isinstance(q, dict) or q.get('sog') is None or not q.get('player') or not q.get('date'): continue
        try: NLOGS.setdefault(norm(q['player']), []).append((str(q['date'])[:10], toi_min(q.get('toi')), float(q.get('g') or 0), float(q.get('a') or 0), float(q.get('sog') or 0)))
        except Exception: pass
except Exception: pass
logs_of = lambda name, sp: (LOGS if sp == 'NBA' else NLOGS).get(norm(name)) or []
OPP = C.get('opportunity') or {}; TOUT = C.get('team_out') or {}
def recent(r):
    rc = r.get('recent') or []
    if isinstance(rc, str):
        try: rc = json.loads(rc)
        except Exception: rc = []
    return [q for q in rc if isinstance(q, dict) and q.get('v') is not None][:20]
def career_pg(r):
    c = (car.get(r['player']) or {}).get('seasons') or []; nba = r.get('sport') == 'NBA'; m = r['market']; vals = []
    for s in c[:3]:
        gp = float(s.get('gp') or 0)
        if gp < 10: continue
        try:
            if nba: v = (float(s['pts']) + float(s['reb']) + float(s['ast'])) if m == 'PRA' else float(s[{'Points': 'pts', 'Rebounds': 'reb', 'Assists': 'ast', 'Threes': 'tpm'}[m]])
            else: v = float(s[{'Points': 'p', 'Goals': 'g', 'Assists': 'a', 'SOG': 'sog'}[m]])/gp
            vals.append((gp, v))
        except Exception: pass
    return sum(g*v for g, v in vals)/sum(g for g, _ in vals) if vals else None
def nb_over(mu, var, L):   # P(X > L), negative binomial with this mean/variance (Poisson if var <= mu)
    k = int(math.floor(L)); mu = max(mu, .01)
    if var <= mu*1.05:
        s = sum(math.exp(-mu + i*math.log(mu) - math.lgamma(i + 1)) for i in range(k + 1)); return clamp(1 - s, 0, 1)
    rr = mu*mu/(var - mu); pp = rr/(rr + mu); pm = pp**rr; s = 0.0
    for i in range(k + 1):
        s += pm; pm *= (i + rr)/(i + 1)*(1 - pp)
    return clamp(1 - s, 0, 1)
def project(r, g, mins, flags):
    """returns (mu, var, info). flags turn components off for the reason-points: min, opp, wowy, recency"""
    m = r['market']; sp = r.get('sport') or 'NHL'; info = {}
    ages = [(.88**i if flags['recency'] else 1.0)*(.6 if q.get('ly') else 1.0) for i, q in enumerate(g)]
    vals = [float(q['v']) for q in g]
    prior = career_pg(r); k = 6.0
    if prior is None: prior = sum(vals)/len(vals); k = 2.0
    sw = sum(ages); mean_w = sum(w*v for w, v in zip(ages, vals))/sw
    var_w = sum(w*(v - mean_w)**2 for w, v in zip(ages, vals))/sw
    mu = (sw*mean_w + k*prior)/(sw + k)
    # #1 minutes: usual minutes in the sample vs tonight's projection
    usual = (sum(w*mm for w, mm in zip(ages, mins) if mm)/sum(w for w, mm in zip(ages, mins) if mm)) if any(mins) else None
    if sp == 'NBA':
        l5, ms = r.get('min_l5'), r.get('min_season')
        base = (.6*float(l5) + .4*float(ms)) if l5 and ms else (float(l5 or ms) if (l5 or ms) else usual)
    else:
        l3, ta = r.get('min_l3'), (r.get('stats') or {}).get('toi_avg') if isinstance(r.get('stats'), dict) else None
        base = (.6*float(l3) + .4*float(ta)) if l3 and ta else (float(l3 or ta) if (l3 or ta) else usual)
    if not usual:   # no per-game minutes logged: compare tonight's projection with his season average
        sa = (r.get('min_season') if sp == 'NBA' else ((r.get('stats') or {}).get('toi_avg') if isinstance(r.get('stats'), dict) else None))
        usual = float(sa) if sa else None
    if base and usual:
        pm = base
        if r.get('blowout_risk'): pm -= 2
        if r.get('b2b'): pm -= 1
        if r.get('questionable'): pm -= 2
        if r.get('new_starter') and sp == 'NBA' and pm < 30: pm = min(30, pm + 4)
        info['min_proj'] = round(pm, 1); info['min_usual'] = round(usual, 1)
        if flags['min']: mu *= clamp(pm/usual, .75, 1.25)
    # #2 opportunity
    oo = (OPP.get(sp) or {}).get(r['player']) or {}; om = None
    if sp == 'NBA':
        if m in ('Points', 'PRA') and r.get('fga_l5') and r.get('fga_avg'): om = mu*clamp(float(r['fga_l5'])/float(r['fga_avg']), .75, 1.3); info['opp'] = f"{r['fga_l5']} FGA last 5 (avg {r['fga_avg']})"
        if m == 'Threes' and r.get('tpa_l5') and r.get('tpa_avg'): om = mu*clamp(float(r['tpa_l5'])/float(r['tpa_avg']), .7, 1.35); info['opp'] = f"{r['tpa_l5']} 3PA last 5 (avg {r['tpa_avg']})"
        if m == 'Assists' and oo.get('pot_ast'): om = .55*float(oo['pot_ast']); info['opp'] = f"{oo['pot_ast']} potential assists a game"
        if m == 'Rebounds' and oo.get('reb_ch'): om = .56*float(oo['reb_ch']); info['opp'] = f"{oo['reb_ch']} rebound chances a game"
    else:
        if m == 'Goals' and oo.get('ixg'): om = float(oo['ixg']); info['opp'] = f"{float(oo['ixg']):.2f} expected goals a game"
        if m == 'SOG' and oo.get('icf'): om = .53*float(oo['icf']); info['opp'] = f"{float(oo['icf']):.1f} shot attempts a game"
    if om is not None and flags['opp']: mu = .7*mu + .3*om
    # #3 teammates out (NBA season logs / NHL gamelog export)
    outs = [n for n in ((TOUT.get(sp) or {}).get(r.get('team')) or []) if n != r['player']]
    me = logs_of(r['player'], sp)
    if outs and me and m in (STATI if sp == 'NBA' else STATN):
        tds = [set(d for d, *_ in logs_of(n, sp)) for n in outs]; tds = [s for s in tds if len(s) >= 5]
        if tds:
            last = max(max(s) for s in tds); wo = [x for x in me if x[0] <= last and all(x[0] not in s for s in tds)]
            if len(wo) >= 3:
                wm = sum(lv(x, m, sp) for x in wo)/len(wo); info['wowy'] = f"{wm:.1f} a game in {len(wo)} games without {', '.join(o.split()[-1] for o in outs[:2])}"
                if flags['wowy']: mu = .6*mu + .4*wm
    var = max(var_w*(mu/max(mean_w, .01))**2 if mean_w > 0 else mu, mu)
    return mu, var, info
cnt = dict(rows=0, minutes=0, opp=0, wowy=0, alt=0, skip=0, consflag=0)
for r in rows_of(o6) + rows_of(onba):
    if r.get('side', 'Over') != 'Over' or r.get('model_pct') is None or r.get('market') == 'Saves': continue
    g = recent(r)
    if len(g) < 5: continue
    L = float(r['line']); sp = r.get('sport') or 'NHL'
    lg = {x[0]: x[1] for x in logs_of(r['player'], sp) if x[1]}
    mins = [lg.get(str(q.get('d', ''))[:10]) or (float(q['m']) if q.get('m') else None) for q in g]
    ALL = dict(min=True, opp=True, wowy=True, recency=True)
    mu, var, info = project(r, g, mins, ALL); p_new = nb_over(mu, var, L)
    raw = {}
    for key in ('min', 'opp', 'wowy', 'recency'):
        f2 = dict(ALL); f2[key] = False; mu2, var2, _ = project(r, g, mins, f2)
        raw[key] = p_new - nb_over(mu2, var2, L)
    pts = {k: raw[k]*wk(k) for k in raw}
    p_old = float(r['model_pct'])
    p_proj = clamp(p_new - sum(raw[k]*(1 - wk(k)) for k in raw), .01, .99)   # learn.py weights shrink / grow each piece
    p = clamp((1 - BW)*p_old + BW*p_proj, .03, .97)
    cnt['rows'] += 1; cnt['minutes'] += 'min_proj' in info; cnt['opp'] += 'opp' in info; cnt['wowy'] += 'wowy' in info
    curve = {}
    for d in (-2, -1, 0, 1, 2, 3):
        x = L + d
        if x > 0: curve[f"{x:g}"] = round((1 - BW)*clamp(p_old + (nb_over(mu, var, x) - p_new), .01, .99) + BW*nb_over(mu, var, x), 3)
    # 2026-11-20 (user): shot volume on every pick — NBA FGA / 3PA last 5 vs season; NHL shots on goal last 5 vs logged average, shot attempts + xG when looked up
    sh = None; up_ = dn_ = False
    if sp == 'NBA' and r.get('fga_l5') and r.get('fga_avg'):
        sh = f"{float(r['fga_l5']):.1f} FGA last 5 (avg {float(r['fga_avg']):.1f})"
        if r.get('tpa_l5') and r.get('tpa_avg'): sh += f" · {float(r['tpa_l5']):.1f} 3PA (avg {float(r['tpa_avg']):.1f})"
        up_ = float(r['fga_l5']) >= float(r['fga_avg'])*1.08; dn_ = float(r['fga_l5']) <= float(r['fga_avg'])*.92
    elif sp == 'NHL':
        nl = sorted(NLOGS.get(norm(r['player'])) or [], reverse=True)
        if len(nl) >= 5:
            l5 = sum(x[4] for x in nl[:5])/5; av = sum(x[4] for x in nl)/len(nl); sh = f"{l5:.1f} shots on goal last 5 (avg {av:.1f})"; up_ = l5 >= av*1.1; dn_ = l5 <= av*.9
        oo2 = (OPP.get('NHL') or {}).get(r['player']) or {}
        if oo2.get('icf'): sh = (sh + ' · ' if sh else '') + f"{float(oo2['icf']):.1f} shot attempts a game"
        if oo2.get('ixg'): sh = (sh + ' · ' if sh else '') + f"{float(oo2['ixg']):.2f} xG"
    if sp == 'NHL':   # 2026-11-26: line + power-play time (line combos / NHL stats) on the shots line
        nl_ = (C.get('nhl_lines') or {}).get(r['player']) or {}
        bits = ([f"line {nl_['line']}"] if nl_.get('line') else []) + ([f"PP{nl_['pp']}"] if nl_.get('pp') else []) + ([f"{float(nl_['pp_toi']):.1f} PP min/gm"] if nl_.get('pp_toi') else [])
        if bits: sh = (sh + ' · ' if sh else '') + ' · '.join(bits)
    if sh: r['shots'] = {'t': sh, 'd': 'up' if up_ else 'down' if dn_ else 'info'}
    # 2026-11-26 (user): consensus projection as a WARNING flag only (never changes the chance): a big gap usually means news the bot missed
    cs = ((C.get('consensus') or {}).get(sp) or {}).get(r['player']) or {}
    cvv = cs.get(r['market'])
    if cvv is None and r['market'] == 'PRA' and all(cs.get(k) is not None for k in ('Points', 'Rebounds', 'Assists')): cvv = sum(float(cs[k]) for k in ('Points', 'Rebounds', 'Assists'))
    if cvv is not None:
        try:
            cvv = float(cvv); tol = max(.2*cvv, 1.5 if sp == 'NBA' else .35); r['consensus'] = round(cvv, 2)
            if abs(mu - cvv) >= tol: r['cons_flag'] = f"Consensus projection {cvv:g} vs bot {mu:.1f} — check news (injury, minutes cap, lineup) before betting"; cnt['consflag'] += 1
        except Exception: pass
    r['curve'] = curve; r['proj2'] = round(mu, 2); r['p_old'] = round(p_old, 3); r['p_new'] = round(p_proj, 3)
    r.update({k: v for k, v in info.items() if k in ('min_proj', 'min_usual')})
    # #4 alt line note (ladder lines with a book price)
    lad = r.get('ladder') or []
    if isinstance(lad, str):
        try: lad = json.loads(lad)
        except Exception: lad = []
    best = None
    for q in lad if isinstance(lad, list) else []:
        try: x, o = float(q.get('line')), q.get('book')
        except Exception: continue
        if o is None or x == L or f"{x:g}" not in curve: continue
        e = curve[f"{x:g}"] - impl(int(o))
        if best is None or e > best[0]: best = (e, x, int(o))
    main_e = (p - impl(int(r['price_used']))) if r.get('best_book') and r.get('price_used') else None
    if best and main_e is not None and best[0] >= main_e + .03:
        r['alt_note'] = f"o{best[1]:g} at {best[2]:+d}: bot {curve[f'{best[1]:g}']:.0%} vs {impl(best[2]):.0%} needed — better value than the main line"; cnt['alt'] += 1
    # #6 reasons with chance points (this step's pieces x blend + context reasons)
    drv = []
    lab = {'min': f"Minutes: {info.get('min_proj', '–')} tonight vs {info.get('min_usual', '–')} usual", 'opp': f"Opportunity: {info.get('opp', '')}",
           'wowy': f"Teammate out: {info.get('wowy', '')}", 'recency': "Recent games weighted more"}
    for k, x in pts.items():
        if abs(x*BW) >= .005 and (k != 'opp' or 'opp' in info) and (k != 'wowy' or 'wowy' in info): drv.append({'k': k, 't': lab[k], 'x': round(x*BW*100, 1)})
    for c in r.get('ctx') or []:
        if isinstance(c, dict) and c.get('x') is not None: drv.append({'k': c.get('k', 'ctx'), 't': c['t'], 'x': round(float(c['x'])*100, 1)})
    if r.get('pin_gap') is not None: drv.append({'k': 'pin', 't': f"Pinnacle's fair chance {float(r.get('pin_fair', 0)):.0%}", 'x': round((float(r['pin_fair']) - p)*45, 1)})
    drv.sort(key=lambda d: -abs(d['x'])); r['drivers'] = drv[:6]; r['drv'] = {d['k']: d['x'] for d in drv}
    need = impl(int(r['price_used'])) if r.get('best_book') and r.get('price_used') else None
    gmin = float(r.get('gradeA_min') or .65)
    v = 'Pass' if need is None else 'Take it' if (p >= gmin and p - need >= .05) else 'Lean' if p > need else 'Pass'
    why = '; '.join(('▲ ' if d['x'] > 0 else '▼ ') + d['t'] + f" ({d['x']:+.0f})" for d in drv[:3])
    r['verdict2'] = (f"{v}: bot {p:.0%}" + (f" vs {need:.0%} needed ({(p - need)*100:+.0f})" if need is not None else " (no book price)") +
                     f". Projection {mu:.1f} vs line {L:g}." + (f" Reasons: {why}." if why else ''))
    r['model_pct'] = round(p, 3); r['p_over'] = round(p, 3); r['p_under'] = round(1 - p, 3); r['fair_odds'] = amer(p)
    r['adj'] = (r.get('adj') or []) + [f"edge model {p_proj:.0%} (blend {BW:.2f})"]
    if need is not None and p <= need and not r.get('skip'):
        r['skip'] = True; cnt['skip'] += 1
        if isinstance(r.get('cons'), list): r['cons'].insert(0, "After the minutes/opportunity projection the bot no longer beats this price — skip.")
json.dump(o6, open(f6, 'w')) if o6 is not None else None
json.dump(onba, open(fnba, 'w')) if onba is not None else None
print(f"edge: {cnt['rows']} rows · minutes-based {cnt['minutes']} · opportunity {cnt['opp']} · teammate-out {cnt['wowy']} · better alt lines {cnt['alt']} · consensus warnings {cnt['consflag']} · new skips {cnt['skip']} · blend {BW:.2f}")

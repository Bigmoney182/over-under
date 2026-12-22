"""ESPN free feed (user 2026-11-28 "find new sources"). No key, no credits, reachable from the scheduled runs.
Usage: python3 espn_feed.py <YYYY-MM-DD> [nba_season_logs.txt]
Replaces the lookups that kept failing (blocked sites):
  - NBA game logs for EVERY player on tonight's teams (last 15 games: date,H|R,OPP,MP,PTS,TRB,AST,3P,FGA,3PA) -> merged into nba_season_logs.txt (if given)
  - NBA pace (possessions per game, last 15) and opponent form (points allowed: season vs last 3)
  - NHL opponent form (shots on goal allowed: last 12 vs last 3)
  - NHL lines from last game's even-strength ice time (F lines 1-4, D pairs 1-3), PP unit from power-play time (PP1 = top 5, PP2 = next 5),
    prev_line / prev_pp from the game before, pp_toi = PP minutes a game (last 10)
  - NHL blocked shots + power-play points game by game (extra_logs format) for every skater on tonight's teams
  - refs: each official's history from the games fetched (NBA free-throw attempts, NHL power-play chances vs average);
    tonight's crew when ESPN has posted it (usually close to game time)
  - injuries (both sports) from ESPN's game pages
Writes espn_ctx.json {nba_pace, opp_form, refs, nhl_lines, injuries}, extra_logs.json, and prints a summary line."""
import json, sys, re, subprocess, unicodedata, datetime as dt
from zoneinfo import ZoneInfo
ET = ZoneInfo('America/New_York')
def etd(iso): return dt.datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(ET).date().isoformat()   # ESPN times are UTC: night games belong to the ET date
from concurrent.futures import ThreadPoolExecutor
D = sys.argv[1]; FLOGS = sys.argv[2] if len(sys.argv) > 2 else None
B = 'https://site.api.espn.com/apis/site/v2/sports/'
SP = {'NBA': 'basketball/nba', 'NHL': 'hockey/nhl'}
FIX = {'NBA': {'NY': 'NYK', 'GS': 'GSW', 'SA': 'SAS', 'NO': 'NOP', 'UTAH': 'UTA', 'WSH': 'WAS'},
       'NHL': {'NJ': 'NJD', 'SJ': 'SJS', 'TB': 'TBL', 'LA': 'LAK', 'UTAH': 'UTA', 'MON': 'MTL'}}
def get(url, tries=2):
    for _ in range(tries):
        try:
            out = subprocess.run(['curl', '-s', '-m', '20', '--compressed', '-L', url], capture_output=True, text=True).stdout
            if out: return json.loads(out)
        except Exception: pass
    return None
def norm(s): return re.sub(r'[^a-z ]', '', unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()).strip()
def code(sp, a): return FIX[sp].get(a, a)
def mins(t):
    try: m, s = str(t).split(':'); return int(m) + int(s) / 60
    except Exception:
        try: return float(t)
        except Exception: return 0.0
def ma(v):
    try: m, a = str(v).split('-'); return float(m), float(a)
    except Exception: return 0.0, 0.0
def num(v):
    try: return float(v)
    except Exception: return 0.0
ctx = {'nba_pace': {}, 'opp_form': {'NBA': {}, 'NHL': {}}, 'refs': {'NBA': {}, 'NHL': {}}, 'nhl_lines': {}, 'injuries': {'NBA': {}, 'NHL': {}},
       'game_totals': {'NBA': {}, 'NHL': {}}, 'matchup': {'NBA': {}, 'NHL': {}}, 'positions': {'NBA': {}, 'NHL': {}}}   # 2026-12-02: every player's position   # 2026-12-01: game total (over/under) per team; season matchup ratings
alw, gms = {'NBA': {}, 'NHL': {}}, {'NBA': {}, 'NHL': {}}
extra, nba_logs, ok = {}, {}, {}
gk_games, probable = {}, {}   # 2026-11-30: NHL goalies
for sp, path in SP.items():
    sb = get(B + path + '/scoreboard?dates=' + D.replace('-', ''))
    if not sb or not sb.get('events'): ok[sp] = False; continue
    tonight, crews = {}, {}
    if sp == 'NBA': ctx['nba_games'] = []
    for e in sb['events']:
        cs = e['competitions'][0]['competitors']
        for c in cs: tonight[c['team']['id']] = code(sp, c['team']['abbreviation'])
        crews[e['id']] = [code(sp, c['team']['abbreviation']) for c in cs]
        if sp == 'NBA': ctx['nba_games'].append({'time': e['date'], **{c['homeAway']: code(sp, c['team']['abbreviation']) for c in cs}})
        try:   # 2026-12-01: tonight's game total from ESPN's odds (over/under)
            ou = float(((e['competitions'][0].get('odds') or [{}])[0] or {}).get('overUnder'))
            for c in cs: ctx['game_totals'][sp][code(sp, c['team']['abbreviation'])] = ou
        except (TypeError, ValueError, IndexError): pass
    N = 40 if sp == 'NBA' else 30   # 2026-12-01: whole season so far (season matchup ratings + real season opp form)
    sched, evs = {}, {}
    def sch(tid):
        s = get(B + path + f'/teams/{tid}/schedule')
        out = []
        for e in (s or {}).get('events', []):
            c0 = e['competitions'][0]
            if not c0.get('status', {}).get('type', {}).get('completed'): continue
            me = [c for c in c0['competitors'] if c['team']['id'] == tid]; op = [c for c in c0['competitors'] if c['team']['id'] != tid]
            if not me or not op: continue
            sc = lambda c: num((c.get('score') or {}).get('value') if isinstance(c.get('score'), dict) else c.get('score'))
            out.append({'id': e['id'], 'd': etd(e['date']), 'h': me[0]['homeAway'] == 'home', 'opp': code(sp, op[0]['team']['abbreviation']), 'pf': sc(me[0]), 'pa': sc(op[0])})
        return tid, sorted(out, key=lambda x: x['d'], reverse=True)
    with ThreadPoolExecutor(8) as ex:
        for tid, gs in ex.map(sch, list(tonight)): sched[tid] = gs
    for tid, gs in sched.items():
        for g in gs[:N]: evs[g['id']] = g['d']
    ids = list(evs) + list(crews)
    with ThreadPoolExecutor(8) as ex: summ = dict(zip(ids, ex.map(lambda i: get(B + path + f'/summary?event={i}'), ids)))
    ok[sp] = True
    _y = (dt.date.fromisoformat(D) - dt.timedelta(days=1)).isoformat()
    ctx.setdefault('b2b', {})[sp] = [tonight[t] for t, gs in sched.items() if any(g['d'] == _y for g in gs)]
    # injuries + tonight's crews
    ref_tonight = {}
    if sp == 'NHL':
        for eid in crews:
            gs_ = (summ.get(eid) or {}).get('goalies') or {}
            for side in ('homeTeam', 'awayTeam'):
                blk = gs_.get(side) or {}; ath = blk.get('athletes') or []
                if ath and blk.get('teamId') in tonight: probable[tonight[blk['teamId']]] = ath[0].get('displayName')
    for eid, teams in crews.items():
        s = summ.get(eid) or {}
        for blk in s.get('injuries', []) or []:
            t = code(sp, (blk.get('team') or {}).get('abbreviation', ''))
            for inj in blk.get('injuries', []) or []:
                ctx['injuries'][sp].setdefault(t, []).append({'player': (inj.get('athlete') or {}).get('displayName'), 'status': inj.get('status') or (inj.get('type') or {}).get('description')})
        offs = [o.get('displayName') for o in (s.get('gameInfo') or {}).get('officials', []) or [] if o.get('displayName')]
        if offs: ref_tonight[tuple(teams)] = offs
    # per-game parse
    ref_games, team_games = {}, {}
    for eid, d in evs.items():
        s = summ.get(eid)
        if not s: continue
        bx = s.get('boxscore') or {}; comp = ((s.get('header') or {}).get('competitions') or [{}])[0]
        home = {code(sp, c['team']['abbreviation']): c.get('homeAway') == 'home' for c in comp.get('competitors', [])}
        tstat = {}
        for t in bx.get('teams', []) or []:
            ab = code(sp, t['team']['abbreviation']); st = {x.get('label') or x.get('name'): x.get('displayValue') for x in t.get('statistics', [])}
            tstat[ab] = st
        abs_ = list(tstat)
        if len(abs_) == 2:
            a, b = abs_
            if sp == 'NBA':
                def poss(st): fgm, fga = ma(st.get('FG')); ftm, fta = ma(st.get('FT')); return fga - num(st.get('Offensive Rebounds')) + num(st.get('Total Turnovers') or st.get('Turnovers')) + .44 * fta, fta
                (pa_, fa), (pb_, fb) = poss(tstat[a]), poss(tstat[b]); pace = (pa_ + pb_) / 2
                team_games.setdefault(a, []).append((d, {'pace': pace})); team_games.setdefault(b, []).append((d, {'pace': pace}))
                tot = fa + fb
            else:
                sa, sb_ = num(tstat[a].get('Shots')), num(tstat[b].get('Shots'))
                team_games.setdefault(a, []).append((d, {'sa': sb_})); team_games.setdefault(b, []).append((d, {'sa': sa}))
                for x_, y_ in ((a, b), (b, a)):   # season power play and penalty kill
                    q_ = ctx.setdefault('pp', {}).setdefault(x_, dict(ppg=0, ppo=0, pga=0, pka=0))
                    q_['ppg'] += num(tstat[x_].get('Power Play Goals')); q_['ppo'] += num(tstat[x_].get('Power Play Opportunities')); q_['pga'] += num(tstat[y_].get('Power Play Goals')); q_['pka'] += num(tstat[y_].get('Power Play Opportunities'))
                tot = num(tstat[a].get('Power Play Opportunities')) + num(tstat[b].get('Power Play Opportunities'))
            for o in (s.get('gameInfo') or {}).get('officials', []) or []:
                if o.get('displayName'): ref_games.setdefault(o['displayName'], {})[eid] = tot
        for tp in bx.get('players', []) or []:
            ab = code(sp, tp['team']['abbreviation']); opp = [x for x in home if x != ab]; opp = opp[0] if opp else ''; h = 'H' if home.get(ab) else 'R'
            for grp in tp.get('statistics', []) or []:
                lab = grp.get('labels') or grp.get('keys') or []; ix = {k: i for i, k in enumerate(lab)}; gname = (grp.get('name') or '').lower()
                for a_ in grp.get('athletes', []) or []:
                    nm = (a_.get('athlete') or {}).get('displayName'); st = a_.get('stats') or []
                    if not nm or not st or a_.get('didNotPlay'): continue
                    v = lambda k: st[ix[k]] if k in ix and ix[k] < len(st) else None
                    ps_ = (((a_.get('athlete') or {}).get('position') or {}).get('abbreviation') or '').upper()
                    if ps_ and gname != 'goalies': ctx['positions'][sp][nm] = ps_
                    if sp == 'NBA':
                        mp = num(v('MIN'))
                        if mp <= 0: continue
                        if opp in tonight.values():   # what this opponent allows, by position group (G / F / C)
                            pa_ = (((a_.get('athlete') or {}).get('position') or {}).get('abbreviation') or '').upper(); pg = 'C' if pa_ == 'C' else 'G' if 'G' in pa_ else 'F'
                            fg_ = alw['NBA'].setdefault(opp, {}).setdefault(pg, {}); _, t3 = ma(v('3PT'))
                            for k_, val in (('pts', num(v('PTS'))), ('reb', num(v('REB'))), ('ast', num(v('AST'))), ('tpm', ma(v('3PT'))[0])): fg_[k_] = fg_.get(k_, 0) + val
                            gms['NBA'].setdefault(opp, set()).add(eid)
                        if d >= ctx.setdefault('_nt', {}).get(nm, ('', ''))[0]: ctx['_nt'][nm] = (d, ab)
                        fgm, fga = ma(v('FG')); tpm, tpa = ma(v('3PT'))
                        nba_logs.setdefault(nm, {})[d] = f"{d},{h},{opp},{mp:.0f},{num(v('PTS')):.0f},{num(v('REB')):.0f},{num(v('AST')):.0f},{tpm:.0f},{fga:.0f},{tpa:.0f}"
                    elif gname == 'goalies' and 'SA' in ix:   # 2026-11-30: goalie form (save % last 5 starts)
                        sa, sv_ = num(v('SA')), num(v('SV'))
                        if sa >= 10: gk_games.setdefault(nm, []).append((d, ab, sa, sv_))
                    elif gname in ('forwards', 'defenses', 'skaters') and 'BS' in ix:
                        toi = mins(v('TOI'))
                        if toi <= 0: continue
                        rec = {'d': d, 'h': 1 if h == 'H' else 0, 'opp': opp}
                        if opp in tonight.values():   # what this opponent allows to forwards / defensemen
                            fg_ = alw['NHL'].setdefault(opp, {}).setdefault('F' if gname == 'forwards' else 'D', {})
                            for k_, val in (('sog', max(num(v('SOG')), num(v('S')))), ('g', num(v('G'))), ('a', num(v('A')))): fg_[k_] = fg_.get(k_, 0) + val
                            gms['NHL'].setdefault(opp, set()).add(eid)
                        extra.setdefault(f"{nm}|Blocks", {})[d] = dict(rec, v=num(v('BS')))
                        ctx['nhl_lines'].setdefault(nm, {'_g': [], 'team': ab, 'pos': 'F' if gname == 'forwards' else 'D'})['_g'].append((d, eid, mins(v('ESTOI')), mins(v('PPTOI')), rec))
    # team form / pace
    for tid, gs in sched.items():
        ab = tonight[tid]
        if sp == 'NBA' and gs:
            ctx['opp_form']['NBA'][ab] = {'season': round(sum(g['pa'] for g in gs) / len(gs), 1), 'recent': round(sum(g['pa'] for g in gs[:3]) / min(3, len(gs)), 1)}
        tg = sorted(team_games.get(ab, []), key=lambda z: z[0], reverse=True)
        if sp == 'NBA' and tg: ctx['nba_pace'][ab] = round(sum(x['pace'] for _, x in tg) / len(tg), 1)
        if sp == 'NHL' and len(tg) >= 4:
            ctx['opp_form']['NHL'][ab] = {'season': round(sum(x['sa'] for _, x in tg) / len(tg), 1), 'recent': round(sum(x['sa'] for _, x in tg[:3]) / 3, 1)}
    # season matchup ratings: per game allowed by position group vs the average of tonight's teams (1.10 = allows 10% more)
    pg_ = {t: {g: {k: v_ / len(gms[sp][t]) for k, v_ in st_.items()} for g, st_ in gg.items()} for t, gg in alw[sp].items() if len(gms[sp].get(t, ())) >= 5}
    for t, gg in pg_.items():
        for g, st_ in gg.items():
            for k, v_ in st_.items():
                av = [pg_[u][g][k] for u in pg_ if g in pg_[u] and k in pg_[u][g]]; m_ = sum(av) / len(av) if av else 0
                if m_ > 0: ctx['matchup'][sp].setdefault(t, {}).setdefault(g, {})[k] = round(v_ / m_, 3)
    # refs: each official vs average, shrunk toward 0 with 5 games of weight
    allg = {}
    for r, gm in ref_games.items(): allg.update(gm)
    avg = sum(allg.values()) / len(allg) if allg else 0
    dev = {r: (sum(gm.values()) / len(gm) / avg - 1) * len(gm) / (len(gm) + 5) for r, gm in ref_games.items() if avg}
    for teams, offs in ref_tonight.items():
        ds = [dev[o] for o in offs if o in dev]
        if ds:
            for t in teams: ctx['refs'][sp][t] = round(sum(ds) / len(ds), 3)
# NHL lines + PP units from ice time
by_team_game = {}
for nm, x in ctx['nhl_lines'].items():
    for (d, eid, es, pp, rec) in x['_g']: by_team_game.setdefault((x['team'], eid, d), []).append((nm, x['pos'], es, pp))
rank = {}
for (t, eid, d), ps in by_team_game.items():
    fw = sorted([p for p in ps if p[1] == 'F'], key=lambda p: -p[2]); dm = sorted([p for p in ps if p[1] == 'D'], key=lambda p: -p[2]); pp = sorted([p for p in ps if p[3] > 0], key=lambda p: -p[3])
    for i, p in enumerate(fw): rank.setdefault(p[0], {})[d] = [min(4, i // 3 + 1), None]
    for i, p in enumerate(dm): rank.setdefault(p[0], {})[d] = [min(3, i // 2 + 1), None]
    for i, p in enumerate(pp[:10]): rank[p[0]][d][1] = 1 if i < 5 else 2
out_lines = {}
for nm, x in ctx['nhl_lines'].items():
    g = sorted(x['_g'], key=lambda z: z[0], reverse=True); rk = rank.get(nm, {}); ds = sorted(rk, reverse=True)
    ppm = [z[3] for z in g[:10]]
    o = {'pos': x['pos']}
    if ds: o['line'], o['pp'] = rk[ds[0]]
    if len(ds) > 1: o['prev_line'], o['prev_pp'] = rk[ds[1]]
    if ppm: o['pp_toi'] = round(sum(ppm) / len(ppm), 2)
    out_lines[nm] = {k: v for k, v in o.items() if v is not None}
ctx['nhl_lines'] = out_lines
# NHL power-play points game by game (NHL web API game logs, only for players who get PP time)
def ppp_logs(team):
    ro = get(f'https://api-web.nhle.com/v1/roster/{team}/current') or {}
    res = {}
    for grp in ('forwards', 'defensemen'):
        for p in ro.get(grp, []) or []:
            nm = f"{(p.get('firstName') or {}).get('default', '')} {(p.get('lastName') or {}).get('default', '')}".strip()
            if (out_lines.get(nm) or {}).get('pp_toi', 0) < .5: continue
            gl = get(f"https://api-web.nhle.com/v1/player/{p['id']}/game-log/now") or {}
            res[nm] = [{'d': q['gameDate'], 'h': 1 if q.get('homeRoadFlag') == 'H' else 0, 'opp': q.get('opponentAbbrev'), 'v': q.get('powerPlayPoints', 0)} for q in (gl.get('gameLog') or [])]
    return res
nhl_teams = sorted({x.get('team') for x in []} | {t for (t, _, _) in by_team_game})
with ThreadPoolExecutor(6) as ex:
    for res in ex.map(ppp_logs, nhl_teams):
        for nm, gl in res.items(): extra[f"{nm}|PPP"] = {q['d']: q for q in gl}
# goalies: tonight's probable starter per team with save % (last 5 starts vs all fetched), backup = fewer than 40% of the team's fetched starts
team_starts = {}
for nm, gs_ in gk_games.items():
    for (d, ab, sa, sv_) in gs_: team_starts.setdefault(ab, {})[nm] = team_starts.get(ab, {}).get(nm, 0) + 1
ctx['goalies'] = {}
for t, nm in probable.items():
    gs_ = sorted(gk_games.get(nm, []), reverse=True)
    if not gs_: ctx['goalies'][t] = {'name': nm}; continue
    l5 = gs_[:5]; tot = sum(team_starts.get(t, {}).values()) or 1
    ctx['goalies'][t] = {'name': nm, 'sv_l5': round(sum(x[3] for x in l5) / sum(x[2] for x in l5), 3), 'sv_all': round(sum(x[3] for x in gs_) / sum(x[2] for x in gs_), 3),
                         'starts': len(gs_), 'backup': team_starts.get(t, {}).get(nm, 0) / tot < .4}
ctx['nba_team'] = {n: t for n, (d_, t) in (ctx.pop('_nt', None) or {}).items()}
ex_out = {k: sorted(v.values(), key=lambda q: q['d'], reverse=True) for k, v in extra.items()}
json.dump(ex_out, open('extra_logs.json', 'w'))
json.dump(ctx, open('espn_ctx.json', 'w'), indent=0)
# merge NBA logs into nba_season_logs.txt (union by date, most recent first)
added = upd = 0
if FLOGS and nba_logs:
    blocks, order, cur = {}, [], None
    try:
        for ln in open(FLOGS, encoding='utf-8'):
            ln = ln.rstrip('\n')
            if ln.startswith('#') and not ln.startswith('# '): cur = ln[1:].strip(); blocks.setdefault(cur, {}); order.append(cur); continue
            if cur and ln and not ln.startswith('# '): blocks[cur][ln.split(',')[0]] = ln
    except FileNotFoundError: pass
    idx = {norm(k): k for k in blocks}
    for nm, gm in nba_logs.items():
        k = idx.get(norm(nm))
        if k is None: blocks[nm] = {}; order.append(nm); k = nm; idx[norm(nm)] = nm; added += 1
        n0 = len(blocks[k]); blocks[k].update(gm); upd += len(blocks[k]) > n0
    with open(FLOGS, 'w', encoding='utf-8') as f:
        f.write('# NBA season game logs: date,H|R,OPP,MP,PTS,TRB,AST,3P,FGA,3PA (most recent first) — ESPN box scores + basketball-reference\n')
        for k in order: f.write('#' + k + '\n' + ''.join(v + '\n' for _, v in sorted(blocks[k].items(), reverse=True)))
print(f"espn_feed: NBA {'✓' if ok.get('NBA') else '✗'} NHL {'✓' if ok.get('NHL') else '✗'} · NBA logs {len(nba_logs)} players ({added} new, {upd} updated) · pace {len(ctx['nba_pace'])} teams · "
      f"opp form NBA {len(ctx['opp_form']['NBA'])} NHL {len(ctx['opp_form']['NHL'])} · NHL lines/PP {len(out_lines)} skaters · blocks logs {sum(k.endswith('|Blocks') for k in ex_out)} · PPP logs {sum(k.endswith('|PPP') for k in ex_out)} · "
      f"refs tonight NBA {len(ctx['refs']['NBA'])//2} NHL {len(ctx['refs']['NHL'])//2} games · NHL goalies {len(ctx['goalies'])} · game totals NBA {len(ctx['game_totals']['NBA'])//2} NHL {len(ctx['game_totals']['NHL'])//2} games · matchup ratings NBA {len(ctx['matchup']['NBA'])} NHL {len(ctx['matchup']['NHL'])} teams · injuries NBA {sum(map(len, ctx['injuries']['NBA'].values()))} NHL {sum(map(len, ctx['injuries']['NHL'].values()))}")

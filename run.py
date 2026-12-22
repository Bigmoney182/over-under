"""PLAYER OVER/UNDER, running on its own (GitHub Actions). No AI involved.
  python3 run.py          decides: the full daily run once it's 3:45 PM ET and tonight's list isn't built yet, otherwise a quick injury check
  python3 run.py full     force the full run        python3 run.py check   force the injury check
Needs SGO_KEY (SportsGameOdds). Optional: NTFY_TOPIC (phone alerts through ntfy.sh), APP_URL (link opened by an alert)."""
import datetime as dt, gzip, json, os, shutil, subprocess, sys, urllib.request
from zoneinfo import ZoneInfo
ROOT = os.path.dirname(os.path.abspath(__file__)); BOT, DATA, SITE, W = (os.path.join(ROOT, x) for x in ('bot', 'data', 'site', 'work'))
sys.path.insert(0, BOT)
from common import *
ET = ZoneInfo('America/New_York'); NOW = dt.datetime.now(ET); D = os.environ.get('RUN_DATE') or NOW.date().isoformat()
KEY = os.environ.get('SGO_KEY', ''); PY = sys.executable
steps, log = [], []
imp = lambda o: 100/(o + 100) if o > 0 else -o/(-o + 100)
pay = lambda o: o/100 if o > 0 else 100/-o
def gz(f, o=None):
    if o is None:
        try: return json.load(gzip.open(f, 'rt', encoding='utf-8'))
        except FileNotFoundError: return None
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, 'wb') as h, gzip.GzipFile(fileobj=h, mode='wb', mtime=0) as z: z.write(json.dumps(o, separators=(',', ':'), ensure_ascii=False).encode())
def sh(name, script, *args, out=None, need=False, timeout=900):
    """Run one of the bot's scripts in the work folder. A step that fails is noted and skipped, unless need=True."""
    a = [KEY if x == '$KEY' else str(x) for x in args]
    try:
        r = subprocess.run([PY, os.path.join(BOT, script + '.py'), *a], cwd=W, capture_output=True, text=True, timeout=timeout, env={**os.environ, 'PYTHONPATH': BOT}); ok, txt = r.returncode == 0, r.stdout
        err = r.stderr.strip().splitlines()[-1:] or ['']
    except subprocess.TimeoutExpired: ok, txt, err = False, '', ['took too long']
    if ok and out: open(os.path.join(W, out), 'w', encoding='utf-8').write(txt)
    line = '' if out else (txt.strip().splitlines() or [''])[-1][:300]
    print(('OK  ' if ok else 'FAIL'), name, line if ok else (err[0][:300]).replace(KEY or '\0', '***')); steps.append([name, ok])
    if need and not ok: raise SystemExit(f'{name} failed, so nothing was published')
    return ok
def w(f, d=None): return load(os.path.join(W, f), d)
def put(f, o): save(os.path.join(W, f), o)

# ---- history, one file a month ----
def months(): return sorted(os.listdir(os.path.join(DATA, 'results'))) if os.path.isdir(os.path.join(DATA, 'results')) else []
def read_hist(): return [r for m in months() for r in gz(os.path.join(DATA, 'results', m))]
def write_hist(rows):
    by = {}
    for r in rows: by.setdefault(r['date'][:7], []).append(r)
    for m, rs in by.items():
        f = os.path.join(DATA, 'results', m + '.json.gz')
        if gz(f) != rs: gz(f, rs)
fd = lambda r: r.get('fanduel_odds') or (r.get('price_used') if r.get('best_book') == 'FanDuel' else None)
def record(rs):
    g = [r for r in rs if r.get('result') in ('Hit', 'Miss')]; h = sum(r['result'] == 'Hit' for r in g); p = [pay(fd(r)) if r['result'] == 'Hit' else -1 for r in g if fd(r)]
    return dict(w=h, l=len(g) - h, n=len(p), u=round(sum(p), 1))
def groups(rs):
    ov = [r for r in rs if r.get('side', 'Over') == 'Over']; pr = [r for r in ov if fd(r) and r.get('model_pct')]
    return {'bets': record([r for r in ov if r.get('bet')]), 'gradeA': record([r for r in pr if r['model_pct'] >= (r.get('gradeA_min') or .65) and r['model_pct'] - imp(fd(r)) >= .05]),
            'card65': record([r for r in ov if r.get('card65')]), 'cons': record([r for r in ov if r.get('cons_tag')]), 'value': record([r for r in pr if r['model_pct'] > imp(fd(r))]), 'all': record(pr)}
def since(rs, days):
    c = (dt.date.fromisoformat(D) - dt.timedelta(days=days)).isoformat(); return [r for r in rs if r['date'] >= c]

# ---- phone alerts ----
def notify(title, body, urgent=False):
    t = os.environ.get('NTFY_TOPIC', '').strip()
    if not t: return
    m = dict(topic=t, title=title, message=body[:900], priority=4 if urgent else 3)
    if os.environ.get('APP_URL'): m['click'] = os.environ['APP_URL']
    try: urllib.request.urlopen(urllib.request.Request('https://ntfy.sh/', json.dumps(m).encode(), {'Content-Type': 'application/json'}), timeout=20).read(); print('alert sent')
    except Exception as e: print('alert not sent:', type(e).__name__)

# ---- what the app shows ----
def clean_alerts(a):
    return [dict(sp=x['sport'], t=x['team'], p=x['player'], st=x['status'], new=x['new'], long=x['long_out'], note=x.get('news') or '',
                 up=[dict(p=y['player'], ly=bool(y.get('last_season')), n=y['n_without'], s=[[s['m'], s['w'], s['wo'], s['line'], s['over'], s['cl']] for s in y['stats'] if s['d'] > 0]) for y in x['teammates']]) for x in (a or {}).get('alerts', [])]
def app_row(r, bets):
    o = fd(r); L = r['line']
    return {k: v for k, v in dict(id=r['key'] + '|' + str(L), sp=r['sport'], p=r['player'], t=r['team'], o=r['opp'], h=r['venue'] == 'Home', g=r['game'], st=r.get('start'), m=r['market'], l=L, od=o, pc=r.get('model_pct'), pj=r.get('proj2') or r.get('proj'),
        h10=[r.get('l10_hits') or 0, r.get('l10_n') or 0], h5=[r.get('last5_hits') or 0, r.get('last5_n') or 0], vs=[r.get('vs_hits') or 0, r.get('vs_n') or 0],
        rc=[[q['v'], q.get('opp'), 1 if q.get('h') else 0, (q.get('d') or '')[5:]] for q in (r.get('recent') or [])[:10] if isinstance(q, dict)],
        why=[c['t'] for c in (r.get('ctx') or []) if c.get('d') == 'up'][:4] or (r.get('pros') or [])[1:3], no=[c['t'] for c in (r.get('ctx') or []) if c.get('d') == 'down'][:4], bk=[[b['b'], b['o']] for b in (r.get('books') or [])] if isinstance(r.get('books'), list) else None,
        bet=bets.get(r['key']) if r.get('bet') else None, c65=1 if r.get('card65') else None, cs=1 if r.get('cons_tag') else None, lad=1 if r.get('ladder_option') else None, cut=1 if r.get('list_cut') else None, skip=1 if r.get('skip') else None, q=1 if r.get('questionable') else None, lo=1 if r.get('no_bet') else None).items() if v is not None}

def full():
    if not KEY: raise SystemExit('SGO_KEY is missing. Add it under Settings > Secrets and variables > Actions.')
    shutil.rmtree(W, ignore_errors=True); os.makedirs(os.path.join(W, 'logs'))
    hist = read_hist(); old = gz(os.path.join(DATA, 'gamelog.json.gz')) or []
    und, lsp = gz(os.path.join(DATA, 'unders.json.gz')) or [], gz(os.path.join(DATA, 'parlays.json.gz')) or []
    mine = lambda r: r['date'] == D and r.get('result') in (None, 'Pending')   # tonight's list from an earlier run today
    was_h, was_u, was_p = [r for r in hist if mine(r)], [r for r in und if mine(r)], [r for r in lsp if mine(r)]
    hist, und, lsp = [r for r in hist if not mine(r)], [r for r in und if not mine(r)], [r for r in lsp if not mine(r)]
    pend = lambda rs: [r for r in rs if r.get('result') in (None, 'Pending')]
    # 1. grade every finished night that is still open
    put('g_results.json', pend(hist)); put('g_unders.json', pend(und)); put('g_parlays.json', pend(lsp))
    if sh('Grade last night', 'grade', D, 'g_results.json', 'g_unders.json', 'g_parlays.json'):
        hist = [r for r in hist if r.get('result') not in (None, 'Pending')] + w('g_results.json', []); und = [r for r in und if r.get('result') not in (None, 'Pending')] + w('g_unders.json', []); lsp = [r for r in lsp if r.get('result') not in (None, 'Pending')] + w('g_parlays.json', [])
        have = {g['key'] for g in old}; new = [g for g in w('gamelog_new.json', []) if g['key'] not in have]; old += new; per = {}
        for g in sorted(old, key=lambda g: g['date'], reverse=True): per.setdefault((g.get('sport'), g['player']), []).append(g)
        old = [g for gs in per.values() for g in gs[:15]]
    put('results_current.json', hist); put('nhl_gamelog.json', [g for g in old if g.get('sport') != 'NBA']); put('career.json', {})
    cal, wts = os.path.join(DATA, 'calib.json'), os.path.join(DATA, 'weights.json')
    # 2. learn, once a week on Friday (the first Friday of a month takes the full step, others half)
    if dt.date.fromisoformat(D).weekday() == 4 or not os.path.exists(cal):
        if sh('Weekly calibration', 'calibrate', 'results_current.json', 'calib.json'): shutil.copy(os.path.join(W, 'calib.json'), cal)
        W0 = load(wts, {}) or {}; put('weights.json', W0)
        if sh('Weekly self-check', 'learn', 'results_current.json', 'weights.json'):
            W1 = w('weights.json', {}); half = int(D[8:]) > 7
            if half:
                W1['blend_new'] = round((W0.get('blend_new', .35) + W1['blend_new'])/2, 3); W1['w'] = {k: round(((W0.get('w') or {}).get(k, 1) + v)/2, 3) for k, v in W1['w'].items()}
            save(wts, W1)
    shutil.copy(cal, os.path.join(W, 'calib.json')); shutil.copy(cal, os.path.join(W, 'logs', 'calib.json')); shutil.copy(wts, os.path.join(W, 'weights.json')) if os.path.exists(wts) else put('weights.json', {})
    # 3. feeds
    P = ['sgo_nba_props.json', 'sgo_nhl_props.json']; O = ['sgo_nba_odds.json', 'sgo_nhl_odds.json']; U = ['sgo_nba_fd_unders.json', 'sgo_nhl_fd_unders.json']
    sh('FanDuel lines', 'sgo_feed', '$KEY', D, need=True)
    if not (w(P[0]) or w(P[1])): 
        if w(O[0]) or w(O[1]): raise SystemExit('Games found but no player lines yet; the next run tries again')
    sh('Line format', 'parlay_lines', 'feed.json', *P, need=True)
    for s in ('nba', 'nhl'): sh(f'{s.upper()} prices', 'feed_prices', 'feed.json', s, out=f'{s}_prices.json', need=True)
    sh('NBA totals', 'feed_inputs', 'nba', O[0], out='team_totals.json'); sh('NHL odds', 'feed_inputs', 'nhl', O[1], out='fd.json')
    open(os.path.join(W, 'nba_season_logs.txt'), 'w').close(); sh('ESPN stats', 'espn_feed', D, 'nba_season_logs.txt', need=True); shutil.copy(os.path.join(W, 'nba_season_logs.txt'), os.path.join(W, 'raw_logs.txt'))
    ctx = w('espn_ctx.json', {}); put('nhl_lines.json', ctx.get('nhl_lines') or {})
    sh('Top players', 'toppl', 'results_current.json', 'toppl.json', D)
    sh('Who is out', 'teamout', D, D + 'T20:00Z', 'nba_season_logs.txt', 'nhl_lines.json', *U, *O)
    # 4. models
    nhl_ok = sh('NHL inputs', 'nhl_inputs', D, 'nhl_prices.json', 'results_current.json') and sh('NHL model', 'props_model')
    if not nhl_ok: put('out_v6.json', dict(rows=[]))
    nba_ok = sh('NBA inputs', 'nba_inputs', D, 'nba_prices.json', 'team_totals.json', O[0], 'results_current.json'); put('gl_nba.json', [])
    if not (nba_ok and w('nba_inputs.json')['games'] and sh('NBA model', 'nba_build', 'nba_inputs.json', 'gl_nba.json', 'out_nba.json', os.path.join(BOT, 'nba-last-season.txt'), 'none.txt', 'nba_season_logs.txt')): put('out_nba.json', [])
    # 5. adjustments, in the bot's order
    B = ['out_v6.json', 'out_nba.json']
    if not (rows_of(w(B[0])) or rows_of(w(B[1]))):
        if ctx.get('nba_games') or w('fd.json'): raise SystemExit('No props could be built for tonight')
    for f, sp in zip(B, ('NHL', 'NBA')):
        o = w(f); [r.setdefault('sport', sp) for r in rows_of(o)]; put(f, o)
    sh('Combos and long shots', 'extra_props', 'feed.json', 'nba_season_logs.txt', 'extra_logs.json', *B, D); sh('Adjust', 'adjust', *B, 'calib.json', 'career.json', *P)
    sh('Game context', 'context', *B, 'context.json', 'career.json', D, 'weights.json'); sh('Edge model', 'edge', *B, 'context.json', 'career.json', 'nba_season_logs.txt', 'weights.json', D, 'nhl_gamelog.json')
    sh('FanDuel check', 'sanity', *B, need=True); sh('Tune', 'tune', *B, 'results_current.json', D); sh('Other books', 'otherbooks', *B, *P)
    al = w('alerts.json', {}) or {}
    put('alerts_b.json', dict(alerts=[{**a, 'team': bref(a['team']) if a['sport'] == 'NBA' else a['team']} for a in al.get('alerts', [])])); sh('Top 4 per team', 'top4', *B, 'alerts_b.json', 'toppl.json', 4)
    sh('Unders', 'unders', *B, U[1], U[0], D)
    nhl, nba = rows_of(w(B[0])), rows_of(w(B[1])); rows = [{**r, 'sport': 'NHL'} for r in nhl] + [{**r, 'sport': 'NBA'} for r in nba]
    put('rows.json', rows); shutil.copy(os.path.join(W, 'rows.json'), os.path.join(W, 'rows_tagged.json'))
    sh('Consistent', 'consistent', 'rows.json', 'rows_tagged.json', D); shutil.copy(os.path.join(W, 'rows_tagged.json'), os.path.join(W, 'rows_80.json'))
    sh('80% card', 'card80', 'rows_tagged.json', 'rows_80.json', D, 'results_current.json'); sh('Grade A bar', 'gradeA', 'results_current.json', 'rows_80.json', D)
    sh('List cut', 'listprune', 'results_current.json', 'rows_80.json', D); sh('Parlays', 'lsparlay', 'feed.json', 'rows_80.json', D)
    sh('Bets', 'bets', *B)
    # 6. safety net: nobody ruled out stays on the list
    out = {s: {k for k, v in injuries(s).items() if v[1] in OUT} for s in ('NBA', 'NHL')}
    rows = [r for r in rows_of(w('rows_80.json')) if norm(r['player']) not in out[r['sport']]]
    keys = {r['key'] for r in rows}; bets = {b['key']: b['signals'] for b in w('bets.json', []) if b['key'] in keys}; ver = (load(os.path.join(BOT, 'bot-version.json')) or {}).get('current')
    for r in rows: r['bet'] = r['key'] in bets and not r.get('ladder_option'); r['ver'] = ver; r['result'] = 'Pending'; r.update(stake=1) if r['bet'] else None
    u = [r for r in rows_of(w('unders.json')) if norm(r['player']) not in out[r['sport']]]
    ls = [dict(date=D, sport=p.get('sport'), odds=p['odds'], p=p['p'], needs=p.get('needs'), result='Pending', legs=p['legs']) for p in (w('lsparlays.json') or {}).get('parlays', []) if all(norm(l['player']) not in out[l.get('sport') or p.get('sport')] for l in p['legs'])]
    # 7. save. On a rerun, games that already started keep the picks they had, and the first parlays stay the ones on record
    live = {(r['sport'], r['team']) for r in rows}; old_h = [r for r in was_h if (r.get('sport') or 'NHL', r['team']) not in live]; old_u = [r for r in was_u if (r.get('sport') or 'NHL', r['team']) not in live]
    put('slim_in.json', [{k: v for k, v in r.items() if k != 'books'} for r in rows]); sh('Slim', 'slim_results', 'slim_in.json', 'slim_out.json', need=True)
    write_hist(sorted(hist + old_h + w('slim_out.json'), key=lambda r: r['date'])); keepu = {'date', 'sport', 'player', 'player_id', 'team', 'opp', 'game', 'home', 'away', 'market', 'line', 'side', 'key', 'model_pct', 'price_used', 'fanduel_odds', 'best_book', 'result', 'actual', 'edge', 'skip'}
    gz(os.path.join(DATA, 'unders.json.gz'), [{k: v for k, v in r.items() if k in keepu} for r in und + old_u + [{**r, 'result': 'Pending', 'date': D} for r in u]]); gz(os.path.join(DATA, 'parlays.json.gz'), lsp + (was_p or ls)); gz(os.path.join(DATA, 'gamelog.json.gz'), old)
    gz(os.path.join(DATA, 'check.json.gz'), dict(date=D, logs=open(os.path.join(W, 'raw_logs.txt'), encoding='utf-8').read(), lines=w('nhl_lines.json'), files={f: w(f, []) for f in U + O}))
    done = [r for r in hist if r.get('result') in ('Hit', 'Miss')]; last = max((r['date'] for r in done), default=None)
    seen = set(); ur = [r for r in sorted(u, key=lambda r: -(r.get('edge') or 0)) if (r.get('edge') or 0) > 0 and not (r['player'] in seen or seen.add(r['player']))][:20]
    T = dict(date=D, built=NOW.isoformat(timespec='minutes'), checked=None, late=[], alerts=clean_alerts(al), rows=[app_row(r, bets) for r in rows if fd(r) or not r.get('no_fd')],
             unders=[dict(sp=r['sport'], p=r['player'], t=r['team'], o=r['opp'], st=r.get('start'), m=r['market'], l=r['line'], od=r['fanduel_odds'], pc=r['model_pct'], h10=[r.get('l10_hits') or 0, r.get('l10_n') or 0], why=(r.get('why') or [])[:2]) for r in ur],
             parlays=[dict(sp=p['sport'], od=p['odds'], pc=p['p'], legs=[dict(p=l['player'], t=l['team'], m=l['market'], l=l['line'], od=l['price']) for l in p['legs']]) for p in ls],
             record={'last': dict(date=last, **groups([r for r in done if r['date'] == last])), 'week': groups(since(done, 7)), 'month': groups(since(done, 30)), 'season': groups(done)},
             types=sorted(([k, *record(v).values()] for k, v in by_type(done).items()), key=lambda x: -x[1]/max(1, x[1] + x[2])), steps=steps)
    save(os.path.join(SITE, 'tonight.json'), T)
    b = [r for r in rows if r['bet']]; R = T['record']['last']['value'] if last else None
    notify(f"Tonight's list is up: {len(b)} bet{'' if len(b) == 1 else 's'}", '\n'.join([f"{r['player']} over {r['line']} {r['market']} {fd(r):+d} (bot {r['model_pct']:.0%})" for r in b] or ['No bets passed the rules tonight.']) + (f"\nLast night's value picks: {R['w']}-{R['l']}" if R else ''))
def by_type(rs):
    c = {}
    for r in rs:
        if r.get('side', 'Over') == 'Over' and not r.get('ladder_option'): c.setdefault(f"{r.get('sport') or 'NHL'} {r['market']}", []).append(r)
    return {k: v for k, v in c.items() if len(v) >= 40}

def check():
    """Late injuries: marks players out on the app and sends an alert. Uses no odds credits."""
    T = load(os.path.join(SITE, 'tonight.json')); S = gz(os.path.join(DATA, 'check.json.gz'))
    if not T or T['date'] != D or not S or S['date'] != D: print('no list for today yet'); return
    inj = {s: injuries(s) for s in ('NBA', 'NHL')}
    if not inj['NBA'] and not inj['NHL']: print('injury feed did not answer'); return
    was = {(x['sp'], x['p']): x['st'] for x in T['late']}; on = {}
    def started(st):
        try: return dt.datetime.strptime(f"{D} {st.replace(' ET', '')}", '%Y-%m-%d %I:%M %p').replace(tzinfo=ET) <= dt.datetime.now(ET)
        except Exception: return False
    for r in T['rows'] + T['unders']: on.setdefault((r['sp'], norm(r['p'])), []).append(r)
    par = {(p['sp'], norm(l['p'])) for p in T['parlays'] for l in p['legs']}; new = []
    late = []
    for (sp, n), rs in on.items():
        v = inj[sp].get(n)
        if not v: continue
        st = 'Out' if v[1] in OUT else 'Questionable'
        x = dict(sp=sp, p=rs[0]['p'], t=rs[0]['t'], st=st, note=v[2], main=any(r.get('bet') or r.get('c65') or r.get('cs') or (r.get('od') and not r.get('skip') and r['pc'] > imp(r['od'])) for r in rs) or (sp, n) in par); late.append(x)
        if was.get((sp, x['p'])) != st and st == 'Out' and not started(rs[0].get('st') or ''): new.append(x)
    shutil.rmtree(W, ignore_errors=True); os.makedirs(W); open(os.path.join(W, 'l.txt'), 'w', encoding='utf-8').write(S['logs']); put('n.json', S['lines'])
    for f, o in S['files'].items(): put(f, o)
    frm = dt.datetime.fromisoformat(T['checked'] or T['built']).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'); stars = []
    if sh('Who is out', 'teamout', D, frm, 'l.txt', 'n.json', 'sgo_nba_fd_unders.json', 'sgo_nhl_fd_unders.json', 'sgo_nba_odds.json', 'sgo_nhl_odds.json'):
        A = clean_alerts(w('alerts.json')); prev = {(a['sp'], a['p']) for a in T['alerts']}; stars = [a for a in A if (a['sp'], a['p']) not in prev and a['up']]
        for a in A: a['new'] = a['new'] or any(o['new'] and o['p'] == a['p'] for o in T['alerts'])
        T['alerts'] = A
    T['late'] = sorted(late, key=lambda x: (x['st'] != 'Out', not x['main'])); T['checked'] = NOW.isoformat(timespec='minutes'); save(os.path.join(SITE, 'tonight.json'), T)
    body = [f"{x['p']} ({x['t']}) is out" + (', drop him from your picks' if x['main'] else '') for x in new]
    for a in stars:
        for y in a['up'][:2]:
            m, x0, x1 = y['s'][0][:3]; body.append(f"{a['p']} ({a['t']}) out: {y['p']} {m} {x0} → {x1} without him")
    print(f"check: {len(late)} listed, {len(new)} newly out, {len(stars)} new stars out")
    if body: notify('Late injury news', '\n'.join(body), True)
if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else 'auto'
    if mode == 'auto':
        T = load(os.path.join(SITE, 'tonight.json')) or {}; ready = dt.datetime.fromisoformat(D + 'T15:45').replace(tzinfo=ET); mode = 'full' if NOW >= ready and (T.get('date') != D or dt.datetime.fromisoformat(T['built']) < ready) else 'check'
    print(D, mode); full() if mode == 'full' else check()

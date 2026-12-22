"""grade.py — grade every finished prop from final box scores (user 2026-12-21: one daily run at 4 PM grades last night and builds tonight).
Usage: python3 grade.py <today YYYY-MM-DD> results.json [unders.json] [lsphist.json]
  Grades every Pending (or result-less) row dated before <today> in results.json (overs: Hit if stat > line), unders.json (Hit if stat < line)
  and lsphist.json (each leg Hit/Miss/Void at its own line; parlay Miss if a leg missed, Hit if all hit, Void if a leg is Void and none missed).
  Did not play, or not in the box score of his team's final game = Void. Rows whose game isn't final, or player not found in a final box score, stay Pending (counted in the summary).
  Also writes gamelog_new.json: every player's line from those box scores (NBA pts reb a tpm min fga tpa team; NHL g a sog toi blk ppp team).
Sources (free, reachable from the shell): NHL api-web.nhle.com score + boxscore (PPP from the player game log, only for PPP rows);
NBA ESPN scoreboard + summary (UTC dates: also checks the next day and keeps games on the Eastern date)."""
import json, sys, re, unicodedata, subprocess, datetime, concurrent.futures as cf
TODAY = sys.argv[1]; F_RES = sys.argv[2]; F_UND = sys.argv[3] if len(sys.argv) > 3 else None; F_LSP = sys.argv[4] if len(sys.argv) > 4 else None
def get(u):
    o = subprocess.run(['curl', '-s', '--max-time', '25', u], capture_output=True, text=True).stdout
    try: return json.loads(o)
    except Exception: return {}
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or ''); n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return re.sub(r'\s+', ' ', n).strip()
def short(n):
    p = norm(n).split(' '); return (p[0][:1] + ' ' + ' '.join(p[1:])) if len(p) > 1 else norm(n)
def load(f):
    if not f: return None, None
    try: x = json.load(open(f))
    except Exception: return None, None
    return x, (x.get('rows', x) if isinstance(x, dict) else x)
def tmin(s):
    try: m, sec = str(s).split(':'); return round(int(m) + int(sec) / 60, 1)
    except Exception: return None
# ---------- box scores ----------
NHL = {}; NBA = {}; FINAL = {'NHL': set(), 'NBA': set()}; GL = []
def nhl_day(d):
    sc = get(f'https://api-web.nhle.com/v1/score/{d}')
    for g in sc.get('games', []):
        if g.get('gameState') not in ('OFF', 'FINAL'): continue
        b = get(f"https://api-web.nhle.com/v1/gamecenter/{g['id']}/boxscore").get('playerByGameStats', {})
        for side, tk in (('awayTeam', g['awayTeam']['abbrev']), ('homeTeam', g['homeTeam']['abbrev'])):
            FINAL['NHL'].add((d, tk))
            for grp in ('forwards', 'defense', 'goalies'):
                for p in b.get(side, {}).get(grp, []):
                    s = dict(Goals=p.get('goals'), Assists=p.get('assists'), Points=p.get('points', (p.get('goals') or 0) + (p.get('assists') or 0)), SOG=p.get('sog'), Blocks=p.get('blockedShots'), Saves=p.get('saves'), _ppg=p.get('powerPlayGoals'), _id=p['playerId'], _toi=p.get('toi'), _team=tk)
                    played = tmin(p.get('toi')) not in (None, 0.0)
                    rec = dict(s, _played=played)
                    NHL[(d, str(p['playerId']))] = rec; k = (d, 'n:' + short(p['name']['default']))
                    if k in NHL and NHL[k] is not None and NHL[k]['_id'] != p['playerId']: NHL[k] = None   # two players share the short name (e.g. two E. Petterssons): match by id only
                    elif k not in NHL: NHL[k] = rec
                    if played and grp != 'goalies': GL.append(dict(key=f"{p['playerId']}_{d}", player=p['name']['default'], team=tk, date=d, g=s['Goals'], a=s['Assists'], sog=s['SOG'], toi=p.get('toi'), blk=s['Blocks']))
EA = {'SA': 'SAS', 'GS': 'GSW', 'NY': 'NYK', 'NO': 'NOP', 'UTAH': 'UTA', 'WSH': 'WAS', 'PHO': 'PHX'}
def nba_day(d):
    seen = set()
    for dd in (d, (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()):
        sb = get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=' + dd.replace('-', ''))
        for e in sb.get('events', []):
            if e['id'] in seen: continue
            try: et = (datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00')) - datetime.timedelta(hours=5)).date().isoformat()
            except Exception: continue
            if et != d or not e.get('status', {}).get('type', {}).get('completed'): continue
            seen.add(e['id'])
            s = get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=' + e['id'])
            for tb in s.get('boxscore', {}).get('players', []):
                tk = EA.get(tb['team']['abbreviation'], tb['team']['abbreviation']); FINAL['NBA'].add((d, tk))
                for st in tb.get('statistics', [])[:1]:
                    nm = st.get('names') or st.get('keys') or []
                    for a in st.get('athletes', []):
                        name = a['athlete']['displayName']; v = dict(zip(nm, a.get('stats') or []))
                        if a.get('didNotPlay') or not a.get('stats'):
                            NBA[(d, norm(name))] = dict(_played=False, _team=tk); continue
                        f = lambda k: float(v.get(k, 0) or 0)
                        try: tpm, tpa = [float(x) for x in str(v.get('3PT', '0-0')).split('-')]; fgm, fga = [float(x) for x in str(v.get('FG', '0-0')).split('-')]
                        except Exception: tpm = tpa = fga = 0.0
                        P, R, A = f('PTS'), f('REB'), f('AST')
                        rec = dict(Points=P, Rebounds=R, Assists=A, Threes=tpm, PRA=P + R + A, PR=P + R, PA=P + A, RA=R + A, Steals=f('STL'), Blocks=f('BLK'), _played=f('MIN') > 0, _team=tk)
                        NBA[(d, norm(name))] = rec
                        if rec['_played']: GL.append(dict(key=f"{a['athlete']['id']}_{d}", player=name, team=tk, date=d, pts=P, reb=R, a=A, tpm=tpm, min=f('MIN'), fga=fga, tpa=tpa))
PPP = {}
def ppp(pid, d):
    k = (pid, d)
    if k not in PPP:
        PPP[k] = None
        for g in get(f'https://api-web.nhle.com/v1/player/{pid}/game-log/now').get('gameLog', []):
            if g.get('gameDate') == d: PPP[k] = g.get('powerPlayPoints')
    return PPP[k]
MK = {'3PM': 'Threes', 'Shots': 'SOG', 'Blocked Shots': 'Blocks'}
def stat(r):
    sp = r.get('sport') or 'NHL'; d = r.get('date'); m = MK.get(r.get('market'), r.get('market'))
    if sp == 'NHL':
        pid = str(r.get('player_id') or ''); rec = NHL.get((d, pid)) or NHL.get((d, 'n:' + short(r.get('player'))))
        if rec is None and NHL.get((d, 'n:' + short(r.get('player'))), 0) is None: return None, False   # ambiguous name: leave Pending
        if not rec: return None, (d, r.get('team')) in FINAL['NHL']
        if not rec['_played']: return 'DNP', True
        if m == 'PPP': v = ppp(rec['_id'], d); return v, True
        return rec.get(m), True
    rec = NBA.get((d, norm(r.get('player'))))
    if not rec: return None, (d, r.get('team')) in FINAL['NBA']
    if not rec['_played']: return 'DNP', True
    return rec.get(m), True
def grade(r, under=False):
    v, fin = stat(r)
    if v is None and fin and r.get('team'): v = 'DNP'   # his team's game is final and he isn't in the box score = inactive
    if v is None: return False
    if v == 'DNP': r['result'] = 'Void'; r['actual'] = None; return True
    L = float(r['line']); r['actual'] = v; r['result'] = ('Hit' if v < L else 'Miss') if under else ('Hit' if v > L else 'Miss'); return True
# ---------- which nights ----------
RX, R = load(F_RES); UX, U = load(F_UND); LX, LP = load(F_LSP)
pend = lambda x: x.get('result') in (None, '', 'Pending') and x.get('date') and x['date'] < TODAY
nights = sorted({x['date'] for x in (R or []) + (U or []) if pend(x)} | {x['date'] for x in (LP or []) if pend(x)})
with cf.ThreadPoolExecutor(6) as ex: list(ex.map(lambda d: (nhl_day(d), nba_day(d)), nights))
cnt = {'res': [0, 0], 'und': [0, 0], 'lsp': [0, 0]}
for x in R or []:
    if pend(x): cnt['res'][0 if grade(x) else 1] += 1
for x in U or []:
    if pend(x): cnt['und'][0 if grade(x, under=True) else 1] += 1
for p in LP or []:
    if not pend(p): continue
    ok = True
    for lg_ in p.get('legs', []):
        if lg_.get('r') in ('Hit', 'Miss', 'Void'): continue
        q = dict(lg_, date=p['date'], sport=lg_.get('sport') or p.get('sport'))
        if grade(q): lg_['r'] = q['result']; lg_['a'] = q.get('actual')
        else: ok = False
    rs = [l.get('r') for l in p.get('legs', [])]
    if 'Miss' in rs: p['result'] = 'Miss'
    elif ok and rs and all(x == 'Hit' for x in rs): p['result'] = 'Hit'
    elif ok and 'Void' in rs: p['result'] = 'Void'
    cnt['lsp'][0 if p.get('result') not in (None, '', 'Pending') else 1] += 1
for f, X in ((F_RES, RX), (F_UND, UX), (F_LSP, LX)):
    if f and X is not None: json.dump(X, open(f, 'w'), separators=(',', ':'))
json.dump(GL, open('gamelog_new.json', 'w'), separators=(',', ':'))
def rec(rows, ds):
    g = [x for x in rows or [] if x.get('date') in ds]; return f"{sum(x.get('result') == 'Hit' for x in g)}-{sum(x.get('result') == 'Miss' for x in g)}"
by = ' · '.join(f"{d}: NHL {rec([x for x in R or [] if (x.get('sport') or 'NHL') == 'NHL'], {d})} NBA {rec([x for x in R or [] if x.get('sport') == 'NBA'], {d})}" for d in nights)
print(f"grade: nights {', '.join(nights) or 'none'} · overs graded {cnt['res'][0]} (still pending {cnt['res'][1]}) · unders {cnt['und'][0]} ({cnt['und'][1]}) · parlays {cnt['lsp'][0]} ({cnt['lsp'][1]}) · box scores NHL {len(FINAL['NHL'])//2} NBA {len(FINAL['NBA'])//2} games · {by}")

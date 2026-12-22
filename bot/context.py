"""Game-context check (user 2026-11-16, ideas #2-#7). Run right after adjust.py, before line movement / tagging.
Usage: python3 context.py out_v6.json out_nba.json context.json career.json <YYYY-MM-DD> [weights.json]
2026-11-17: each reason is multiplied by weights.json w[<reason>] (learn.py, monthly) and saved with its size: ctx items = {t, d, k, x}.
context.json (built by the daily run from its web lookups; any key may be missing — that check is then skipped). Team codes = the rows' team/opp codes:
  {"nba_pace": {"BOS": 98.4, ...},                                   # possessions per game (season)
   "opp_form": {"NBA": {"BOS": {"season": 112.0, "recent": 117.5}},   # points allowed per game: season vs last 3-5
                "NHL": {"BOS": {"season": 29.1, "recent": 32.0}}},    # shots on goal allowed per game: season vs last 3-5
   "opp_out": {"NBA": {"BOS": {"starters_out": 2, "c_out": true}}},   # opponent starters ruled Out tonight
   "refs": {"NBA": {"BOS": 0.06}, "NHL": {"BOS": -0.10}},             # tonight's crew vs league average (NBA free throws, NHL power plays), keyed by both teams
   "nhl_lines": {"Auston Matthews": {"line": 1, "pp": 1, "prev_line": 1, "prev_pp": 1, "pp_toi": 3.4}},   # tonight's line / PP unit, last game's, PP minutes a game
   "goalies": {"BOS": {"name": "Jeremy Swayman", "sv_l5": 0.905, "sv_all": 0.912, "backup": false}},   # probable starter by HIS team (espn_feed.py)
   "game_totals": {"NBA": {"BOS": 228.5}, "NHL": {"BOS": 6.5}},   # tonight's over/under, keyed by both teams (espn_feed.py)
   "matchup": {"NBA": {"BOS": {"G": {"pts": 1.06, "reb": 0.97, "ast": 1.1, "tpm": 1.02}}}, "NHL": {"BOS": {"F": {"sog": 1.04, "g": 0.95, "a": 1.0}}}}}   # season allowed vs league, by position group
Checks (overs only; each move small, total capped at +/-0.05):
  #2 median vs average   #3 hot / cold streak (likely to cool / bounce back)   #4 pace (NBA)   #5 opponent's recent defense + opponent starters out
  #6 travel: 3rd game in 4 nights, time-zone jump since the last game, altitude (DEN / UTA / COL) for visitors   #7 referee crew
Rows get median, avg, ctx (list of {t, d: up|down}), and the notes go into adj. A real-priced row that no longer beats its price becomes Skip."""
import json, sys, statistics, datetime as dt
f6, fnba, fctx, fcar, D = sys.argv[1:6]; FW = sys.argv[6] if len(sys.argv) > 6 else None
def load(f):
    try: return json.load(open(f))
    except Exception: return None
o6, onba, C, car = load(f6), load(fnba), load(fctx) or {}, load(fcar) or {}
WK = ((load(FW) or {}).get('w') or {}) if FW else {}
def rows_of(o): return (o.get('rows') if isinstance(o, dict) else o) or []
impl = lambda o: 100/(o + 100) if o > 0 else -o/(-o + 100)
amer = lambda p: round(-100*p/(1 - p)) if p >= .5 else round(100*(1 - p)/p)
clamp = lambda x, a, b: max(a, min(b, x))
TZ = {}
for c in 'ANA LAK LA SJS SJ SEA VAN VGK VGS LV LAL LAC GSW GS SAC POR'.split(): TZ[c] = -8
for c in 'CGY EDM UTA UTAH COL DEN PHX PHO ARI'.split(): TZ[c] = -7
for c in 'DAL MIN WPG CHI NSH STL OKC HOU SAS SA MEM NOP NO MIL'.split(): TZ[c] = -6
ALT = {'NBA': {'DEN', 'UTA', 'UTAH'}, 'NHL': {'COL', 'UTA', 'UTAH'}}
tz = lambda t: TZ.get((t or '').upper(), -5)
def recent(r):
    rc = r.get('recent') or []
    if isinstance(rc, str):
        try: rc = json.loads(rc)
        except Exception: rc = []
    return [q for q in rc if isinstance(q, dict) and q.get('v') is not None]
def baseline(r, g):
    ty = [q['v'] for q in g[5:] if not q.get('ly')]
    if len(ty) >= 5: return sum(ty)/len(ty)
    c = (car.get(r['player']) or {}).get('seasons') or []
    nba = r.get('sport') == 'NBA'; m = r['market']; vals = []
    for s in c[:3]:
        gp = float(s.get('gp') or 0)
        if gp < 10: continue
        try:
            if nba: v = (float(s['pts']) + float(s['reb']) + float(s['ast'])) if m == 'PRA' else float(s[{'Points': 'pts', 'Rebounds': 'reb', 'Assists': 'ast', 'Threes': 'tpm'}[m]])
            else: v = float(s[{'Points': 'p', 'Goals': 'g', 'Assists': 'a', 'SOG': 'sog'}[m]])/gp
            vals.append(v)
        except Exception: pass
    if vals: return sum(vals)/len(vals)
    allv = [q['v'] for q in g[5:]]
    return sum(allv)/len(allv) if len(allv) >= 5 else None
PACE = C.get('nba_pace') or {}
PACE_AVG = (sum(PACE.values())/len(PACE)) if PACE else None
OF, OO, RF = C.get('opp_form') or {}, C.get('opp_out') or {}, C.get('refs') or {}
NL = C.get('nhl_lines') or {}   # 2026-11-26: {player: {line, pp, prev_line, prev_pp, pp_toi}} from line combos + NHL stats (PP TOI per game, minutes)
today = dt.date.fromisoformat(D)
cnt = dict(median=0, hot=0, cold=0, pace=0, form=0, out=0, travel=0, refs=0, line=0, pp=0, goalie=0, total=0, matchup=0, skip=0)
for r in rows_of(o6) + rows_of(onba):
    if r.get('side', 'Over') != 'Over' or r.get('model_pct') is None or r.get('market') == 'Saves': continue
    sp = r.get('sport') or 'NHL'; m = r['market']; L = float(r['line']); g = recent(r); ctx = []; sh = 0.0
    def add(x, t, k):
        global sh
        x *= float(WK.get(k, 1.0)); sh += x; ctx.append({'t': t, 'd': 'up' if x > 0 else 'down' if x < 0 else 'info', 'k': k, 'x': round(x, 3)}); cnt[k] += 1
    vals = [q['v'] for q in g[:20]]
    # #2 median vs average
    if len(vals) >= 8:
        med, avg = statistics.median(vals), sum(vals)/len(vals); r['median'] = med; r['avg'] = round(avg, 2)
        if avg > L and med < L: add(-.03, f"Typical night {med:g} is under {L:g} — the {avg:.1f} average is pulled up by big games", 'median')
        elif med > L and avg < L: add(.01, f"Typical night {med:g} clears {L:g} — a few bad games drag the average", 'median')
    # #3 hot / cold
    if len(vals) >= 5:
        l5 = sum(vals[:5])/5; base = baseline(r, g)
        if base and base > 0:
            if l5 >= 1.35*base and sum(v > L for v in vals[:5]) >= 4 and m in ('Threes', 'Goals', 'Points', 'SOG', 'Assists', 'PRA', 'Rebounds'):
                r['hot'] = 'hot'; add(-.02, f"Hot streak: {l5:.1f} last 5 vs {base:.1f} normal — likely to cool", 'hot')
            elif l5 <= .7*base and not r.get('mins_down') and base > L:
                r['hot'] = 'cold'; add(.01, f"Cold streak: {l5:.1f} last 5 vs {base:.1f} normal — due to bounce back", 'cold')
    team, opp = r.get('team'), r.get('opp')
    # #4 pace (NBA counting stats)
    if sp == 'NBA' and PACE_AVG and team in PACE and opp in PACE and m in ('Points', 'Rebounds', 'Assists', 'PRA', 'Threes'):
        f = (PACE[team] + PACE[opp])/2/PACE_AVG; r['pace_f'] = round(f, 3)
        if abs(f - 1) >= .015: add(clamp((f - 1)*.8, -.03, .03), f"{'Fast' if f > 1 else 'Slow'} game: pace {(f - 1)*100:+.1f}% vs average", 'pace')
    # #5 opponent's recent defense + starters out
    fo = (OF.get(sp) or {}).get(opp)
    if fo and fo.get('season') and fo.get('recent') and ((sp == 'NBA' and m in ('Points', 'PRA', 'Threes', 'Assists')) or (sp == 'NHL' and m in ('SOG', 'Points'))):
        ratio = float(fo['recent'])/float(fo['season']); r['opp_form'] = round(ratio, 3)
        if abs(ratio - 1) >= .04: add(clamp((ratio - 1)*.6, -.02, .02), f"{opp} allowing {(ratio - 1)*100:+.0f}% {'points' if sp == 'NBA' else 'shots'} lately vs their season", 'form')
    oo = (OO.get(sp) or {}).get(opp) or {}
    if sp == 'NBA' and oo:
        n = int(oo.get('starters_out') or 0)
        if n and m in ('Points', 'PRA', 'Assists'): add(min(.02, .01*n), f"{opp} missing {n} starter{'s' if n > 1 else ''}", 'out')
        if oo.get('c_out') and m == 'Rebounds' and r.get('dvp_pos') in ('C', 'PF'): add(.02, f"{opp}'s starting center is out", 'out')
    # #6 travel / fatigue
    ty = [q for q in g if not q.get('ly') and q.get('d')]
    try: days = [(today - dt.date.fromisoformat(q['d'][:10])).days for q in ty]
    except Exception: days = []
    if sum(1 for x in days if 1 <= x <= 3) >= 2: add(-.02 if sp == 'NBA' else -.015, "3rd game in 4 nights", 'travel')
    if ty and days and days[0] <= 2:
        last = ty[0]; lastv = team if last.get('h') else last.get('opp'); tonight = team if r.get('venue') == 'Home' else opp
        if abs(tz(lastv) - tz(tonight)) >= 2: add(-.01, f"Long trip: {lastv} → {tonight} ({abs(tz(lastv) - tz(tonight))} time zones) since his last game", 'travel')
    if r.get('venue') != 'Home' and (opp or '').upper() in ALT.get(sp, set()): add(-.01, f"Playing at altitude in {opp}", 'travel')
    # #9 NHL line combos + power play (2026-11-26, user): promotions / demotions since his last game, PP1 with real PP ice time
    nl = NL.get(r['player']) if sp == 'NHL' else None
    if nl and m in ('Points', 'Assists', 'SOG', 'Goals'):
        ln, pl, pp, ppp = nl.get('line'), nl.get('prev_line'), nl.get('pp'), nl.get('prev_pp')
        try:
            if ln and pl and int(ln) < int(pl): add(.015, f"Moved up to line {ln} (was {pl})", 'line')
            elif ln and pl and int(ln) > int(pl): add(-.015, f"Moved down to line {ln} (was {pl})", 'line')
            if pp == 1 and ppp not in (1, None): add(.02, "Promoted to the top power-play unit", 'line')
            elif ppp == 1 and pp != 1: add(-.02, "Dropped off the top power-play unit", 'line')
        except Exception: pass
        pt = nl.get('pp_toi')
        if pt and pp == 1 and float(pt) >= 3.0 and m in ('Points', 'Assists'): add(.01, f"{float(pt):.1f} min of power-play time a game", 'pp')
    # #10 opposing goalie (2026-11-30, user): probable starter's form from ESPN box scores (espn_feed.py -> context.json goalies {team: {name, sv_l5, sv_all, backup}})
    gk = (C.get('goalies') or {}).get(opp) if sp == 'NHL' else None
    if gk and m in ('Goals', 'Points', 'Assists') and gk.get('sv_l5'):
        sv5 = float(gk['sv_l5'])
        if sv5 <= .885: add(.015, f"Facing {gk.get('name', 'their goalie')} — .{round(sv5*1000):03d} save % his last 5 starts", 'goalie')
        elif sv5 >= .925: add(-.015, f"Facing a hot goalie: {gk.get('name', '')} .{round(sv5*1000):03d} save % his last 5", 'goalie')
        if gk.get('backup'): add(.01, f"{gk.get('name', 'Their goalie')} is the backup", 'goalie')
    # #11 game total (2026-12-01, user): high over/under games produce more overs, low ones fewer (ESPN odds via espn_feed.py -> context.json game_totals {sport: {team: total}})
    gt = (C.get('game_totals') or {}).get(sp) or {}
    if team in gt and len(gt) >= 8:
        tot = float(gt[team]); avg = sum(gt.values()) / len(gt)
        if sp == 'NBA' and m in ('Points', 'PRA', 'PR', 'PA', 'Threes', 'Assists', 'Rebounds', 'RA'):
            x = clamp((tot / avg - 1) * (.3 if m in ('Rebounds', 'RA') else .6), -.02, .02)
            if abs(x) >= .005: add(x, f"Game total {tot:g} ({'high' if tot > avg else 'low'} tonight, avg {avg:.0f}) — {'more' if tot > avg else 'less'} scoring", 'total')
        elif sp == 'NHL' and m in ('Goals', 'Points', 'Assists', 'SOG', 'PPP'):
            x = clamp((tot - avg) * (.01 if m == 'SOG' else .02), -.015, .015)
            if abs(x) >= .005: add(x, f"Game total {tot:g} goals ({'high' if tot > avg else 'low'} tonight)", 'total')
    # #12 season matchup rating (2026-12-01, user): what tonight's opponent allows this season to his position group vs the league (espn_feed.py -> context.json matchup)
    mu = ((C.get('matchup') or {}).get(sp) or {}).get(opp) or {}
    if mu and not (sp == 'NBA' and r.get('dvp_rank')):   # NBA rows that already have DvP keep it (no double count)
        if sp == 'NBA':
            dp = str(r.get('dvp_pos') or ((C.get('positions') or {}).get('NBA') or {}).get(r['player']) or '').upper(); grp = 'C' if dp == 'C' else 'G' if 'G' in dp else 'F' if dp else None
            W = {'Points': {'pts': 1}, 'Rebounds': {'reb': 1}, 'Assists': {'ast': 1}, 'Threes': {'tpm': 1}, 'PRA': {'pts': .6, 'reb': .25, 'ast': .15},
                 'PR': {'pts': .7, 'reb': .3}, 'PA': {'pts': .75, 'ast': .25}, 'RA': {'reb': .6, 'ast': .4}}.get(m)
            NM = {'G': 'guards', 'F': 'forwards', 'C': 'centers'}
        else:
            p_ = str(((C.get('positions') or {}).get('NHL') or {}).get(r['player']) or (NL.get(r['player']) or {}).get('pos') or 'F').upper(); grp = 'D' if p_ == 'D' else 'F'
            W = {'SOG': {'sog': 1}, 'Goals': {'g': 1}, 'Assists': {'a': 1}, 'Points': {'g': .5, 'a': .5}, 'PPP': {'g': .5, 'a': .5}}.get(m)
            NM = {'F': 'forwards', 'D': 'defensemen'}
        st = mu.get(grp) if grp else None
        if st and W and all(k in st for k in W):
            ratio = sum(st[k] * w for k, w in W.items())
            if abs(ratio - 1) >= .06:
                x = clamp((ratio - 1) * (.075 if (sp == 'NHL' and m == 'SOG') else .15), -.02, .02)
                add(x, f"{opp} allows {(ratio - 1) * 100:+.0f}% {m if m not in ('PRA', 'PR', 'PA', 'RA') else 'production'} to {NM.get(grp, grp)} this season", 'matchup')
    # 2026-12-02 (user): ALWAYS show his position and how tonight's opponent defends it for this stat (info only — the chance moves in #12 above)
    try:
        PSN = ((C.get('positions') or {}).get(sp) or {})
        if sp == 'NBA':
            dp = str(r.get('dvp_pos') or PSN.get(r['player']) or '').upper(); g2 = 'C' if dp == 'C' else 'G' if 'G' in dp else 'F' if dp else None
            W2 = {'Points': {'pts': 1}, 'Rebounds': {'reb': 1}, 'Assists': {'ast': 1}, 'Threes': {'tpm': 1}, 'PRA': {'pts': .6, 'reb': .25, 'ast': .15},
                  'PR': {'pts': .7, 'reb': .3}, 'PA': {'pts': .75, 'ast': .25}, 'RA': {'reb': .6, 'ast': .4}}.get(m)
            GN = {'G': 'guards', 'F': 'forwards', 'C': 'centers'}
        else:
            dp = str(PSN.get(r['player']) or (NL.get(r['player']) or {}).get('pos') or '').upper(); g2 = 'D' if dp == 'D' else 'F' if dp else None
            W2 = {'SOG': {'sog': 1}, 'Goals': {'g': 1}, 'Assists': {'a': 1}, 'Points': {'g': .5, 'a': .5}, 'PPP': {'g': .5, 'a': .5}}.get(m)
            GN = {'F': 'forwards', 'D': 'defensemen'}
        if dp: r['pos'] = dp
        MU = (C.get('matchup') or {}).get(sp) or {}
        if g2 and W2 and opp in MU:
            def wr(t):
                st_ = (MU.get(t) or {}).get(g2) or {}
                return sum(st_[k] * w for k, w in W2.items()) if all(k in st_ for k in W2) else None
            mine = wr(opp); allr = sorted([x for x in (wr(t) for t in MU) if x is not None], reverse=True)
            if mine is not None and allr:
                rk = allr.index(mine) + 1
                r['vs_pos'] = {'grp': GN.get(g2, g2), 'pct': round((mine - 1) * 100), 'rank': rk, 'of': len(allr),
                               'tier': 'soft' if mine >= 1.06 else 'tough' if mine <= .94 else 'average'}
    except Exception: pass
    # #7 referee crew
    rf = (RF.get(sp) or {}).get(team, (RF.get(sp) or {}).get(opp))
    if rf is not None and abs(float(rf)) >= .04:
        rf = float(rf); r['ref_f'] = rf
        if sp == 'NBA' and m in ('Points', 'PRA'): add(clamp(rf*.3, -.02, .02), f"Ref crew calls {rf*100:+.0f}% free throws vs average", 'refs')
        elif sp == 'NHL' and r.get('pp1') and m in ('Points', 'SOG', 'Assists'): add(clamp(rf*.3, -.015, .015), f"Ref crew calls {rf*100:+.0f}% power plays vs average (he's on PP1)", 'refs')
    if not ctx: continue
    sh = clamp(sh, -.05, .05); p = clamp(float(r['model_pct']) + sh, .03, .97)
    r['ctx'] = ctx; r['adj'] = (r.get('adj') or []) + [f"context {sh:+.2f}"]
    r['model_pct'] = round(p, 3); r['p_over'] = round(p, 3); r['p_under'] = round(1 - p, 3); r['fair_odds'] = amer(p)
    if r.get('best_book') and r.get('price_used') and p <= impl(int(r['price_used'])) and not r.get('skip'):
        r['skip'] = True; cnt['skip'] += 1
        if isinstance(r.get('cons'), list): r['cons'].insert(0, "After the game-context check the bot no longer beats this price — skip.")
json.dump(o6, open(f6, 'w')) if o6 is not None else None
json.dump(onba, open(fnba, 'w')) if onba is not None else None
print("context: " + " · ".join(f"{k} {v}" for k, v in cnt.items()))

"""tune.py — learn from graded results before tagging (user 2026-12-20: "lean toward FanDuel", "favor 60-70% picks", "fix props it gets wrong", "adjust how combo props are judged").
Usage: python3 tune.py out_v6.json out_nba.json results_current.json [YYYY-MM-DD]
Run after sanity.py and before otherbooks.py / top4.py / tagging. Keeps model_pct (the bot's own chance); adds model_pct_cal (calibrated + leaned toward FanDuel).
Backtest (Oct 12 - Dec 19, FanDuel-priced overs where the bot beat the price): bot 60-72% made money in both sports (last 28 nights NHL 48-26, NBA 102-76);
bot 50-60% lost (NHL 48-45, NBA 142-183, mostly NBA combos 80-118). Replacing the bot's chance with the calibrated one removed most winning picks, so the
calibrated chance is only a floor for bets (under 55% = no bet) and is shown for reference.

For each sport and prop (NBA combos PR/PA/RA/PRA share a 'combo' parent; ladder lines get their own group) it fits, on every graded over:
    final = sigmoid( a + b*logit(bot) + c*(logit(FanDuel) - logit(bot)) )
  a, b = calibration (fixes props the bot rates too high or too low), c = how far to lean toward FanDuel's price (0 = ignore FanDuel, 1 = copy it).
  Rows with no FanDuel price use only a and b. Each group is pulled toward its parent (prop -> sport -> no change), so small groups move little.
  Recent nights count more (half-life 30 days). Nights before the last 7 are used to fit; the last 7 nights are a check that the change helps.
Then the zones (on the bot's own chance): 60-72% get a rank boost (edge_score +0.03); 50-60% drop (edge_score -0.05, NBA combos -0.08) and get bet=False, no_bet, no_card.
Writes tune.json (every group's a/b/c and sample size) and prints one summary line."""
import json, sys, math, datetime
import numpy as np
f6, fn, fr = sys.argv[1:4]
D = sys.argv[4] if len(sys.argv) > 4 else None
COMBO = {'PR', 'PA', 'RA', 'PRA'}
cl = lambda p: min(.97, max(.03, float(p)))
lg = lambda p: math.log(cl(p) / (1 - cl(p)))
sg = lambda z: 1 / (1 + math.exp(-z))
imp = lambda o: (100 / (o + 100) if o > 0 else -o / (-o + 100))
def fdp(r):
    for k in ('fanduel_odds',):
        try:
            o = float(r.get(k));
            if abs(o) >= 100: return imp(o)
        except Exception: pass
    if r.get('price_source') == 'FanDuel' or r.get('best_book') == 'FanDuel':
        try:
            o = float(r.get('price_used'))
            if abs(o) >= 100 and o <= 2000: return imp(o)
        except Exception: pass
    return None
def keys(r):
    sp = r.get('sport') or 'NHL'; m = r.get('market') or '?'; lad = bool(r.get('ladder_option') or '_L' in str(r.get('key', '')))
    par = sp + '|combo' if sp == 'NBA' and m in COMBO else None
    k = sp + '|' + m
    out = [sp] + ([par] if par else []) + [k] + ([k + '|ladder'] if lad else [])
    return out
def load(f):
    try: x = json.load(open(f))
    except Exception: return []
    return x.get('rows', x) if isinstance(x, dict) else x
H = [r for r in load(fr) if r.get('result') in ('Hit', 'Miss') and (r.get('side') or 'Over') == 'Over' and r.get('model_pct') not in (None, '')]
dates = sorted({r['date'] for r in H}); last = dates[-1] if dates else None
hold = set(dates[-7:]) if len(dates) > 20 else set()
def feats(r):
    lm = lg(r['model_pct']); f = fdp(r)
    return [1.0, lm, (lg(f) - lm) if f is not None else 0.0]
def wt(r):
    try: age = (datetime.date.fromisoformat(last) - datetime.date.fromisoformat(r['date'])).days
    except Exception: age = 0
    return 0.5 ** (age / 30)
def fit(rs, prior, lam):
    th = np.array(prior, float)
    if not rs: return th
    X = np.array([feats(r) for r in rs]); y = np.array([1.0 if r['result'] == 'Hit' else 0.0 for r in rs]); w = np.array([wt(r) for r in rs])
    P = np.array(prior, float)
    for _ in range(25):
        p = 1 / (1 + np.exp(-X @ th)); g = X.T @ (w * (p - y)) + 2 * lam * (th - P)
        Hm = (X * (w * p * (1 - p))[:, None]).T @ X + 2 * lam * np.eye(3)
        step = np.linalg.solve(Hm, g); th = th - step
        if np.abs(step).max() < 1e-6: break
    th[2] = min(1.0, max(0.0, th[2])); return th
def build(rows):
    groups = {}
    for r in rows:
        for k in keys(r): groups.setdefault(k, []).append(r)
    par = {}
    for k in sorted(groups, key=lambda s: s.count('|')):
        parts = k.split('|')
        if len(parts) == 1: pk = None
        elif parts[-1] == 'ladder': pk = '|'.join(parts[:-1])
        else: pk = (parts[0] + '|combo') if parts[0] == 'NBA' and parts[1] in COMBO and parts[1] != 'combo' else parts[0]
        prior = par[pk] if pk in par else np.array([0.0, 1.0, 0.0])
        par[k] = fit(groups[k], prior, 25.0 if pk is None else 40.0)
    return par, groups
def apply(par, r):
    for k in reversed(keys(r)):
        if k in par: th = par[k]; break
    else: return float(r['model_pct']), None
    return sg(float(np.dot(th, feats(r)))), th
def ll(rs, f):
    s = 0.0
    for r in rs: p = min(.995, max(.005, f(r))); s += -math.log(p if r['result'] == 'Hit' else 1 - p)
    return s / max(1, len(rs))
chk = ''
if hold:
    tr = [r for r in H if r['date'] not in hold]; te = [r for r in H if r['date'] in hold]
    p0, _ = build(tr)
    a = ll(te, lambda r: float(r['model_pct'])); b = ll(te, lambda r: apply(p0, r)[0])
    hit = lambda rs: sum(r['result'] == 'Hit' for r in rs)
    z0 = [r for r in te if .6 <= float(r['model_pct']) < .72]; z1 = [r for r in te if .6 <= apply(p0, r)[0] < .72]
    chk = f" · check on last 7 nights ({len(te)} picks): log loss {a:.3f} -> {b:.3f} ({'better' if b < a else 'WORSE - kept old chances'}) · 60-72% zone {hit(z0)}/{len(z0)} -> {hit(z1)}/{len(z1)}"
    ok = b < a
else: ok = True
par, groups = build(H)
n_t = 0; zs = {'sweet': 0, 'coin': 0, 'floor': 0}
for f in (f6, fn):
    rows = load(f)
    if not rows: continue
    for r in rows:
        if r.get('model_pct') in (None, '') or (D and r.get('date') not in (None, D)) or (r.get('side') or 'Over') != 'Over': continue
        if r.get('zone'): continue
        p0 = float(r['model_pct'])
        q, th = apply(par, r) if ok else (p0, None)
        r['model_pct_cal'] = round(q, 4)
        if th is not None: r['tune'] = {'cal': [round(float(th[0]), 3), round(float(th[1]), 3)], 'fd_w': round(float(th[2]), 2)}
        es = r.get('edge_score'); es = float(es) if es not in (None, '') else p0
        combo = (r.get('sport') == 'NBA' and r.get('market') in COMBO)
        if .60 <= p0 < .72: zs['sweet'] += 1; r['zone'] = '60-70'; r['edge_score'] = round(es + .03, 4)
        elif .50 <= p0 < .60:
            zs['coin'] += 1; r['zone'] = '50-60'; r['edge_score'] = round(es - (.08 if combo else .05), 4)
            r['bet'] = False; r['no_bet'] = 'coin-flip zone (50-60%)'; r['no_card'] = True
        if q < .55 and p0 >= .60 and not r.get('no_bet'): zs['floor'] += 1; r['no_bet'] = 'calibrated chance under 55%'; r['bet'] = False
        n_t += 1
    json.dump(rows, open(f, 'w'))
rep = {k: dict(n=len(groups[k]), a=round(float(v[0]), 3), b=round(float(v[1]), 3), fd_w=round(float(v[2]), 2)) for k, v in par.items()}
json.dump(dict(date=D or last, trained_on=len(H), nights=len(dates), applied=ok, groups=rep), open('tune.json', 'w'), indent=1)
top = sorted([(k, v) for k, v in rep.items() if k.count('|') == 1 and v['n'] >= 80], key=lambda kv: -kv[1]['n'])[:6]
print(f"tune: {len(H)} graded overs over {len(dates)} nights · {n_t} tonight rows · {zs['sweet']} in the 60-70% zone (boosted) · {zs['coin']} coin-flips 50-60% (ranked lower, never bets/cards) · {zs['floor']} blocked as bets (calibrated chance under 55%)" + chk + " · lean to FanDuel: " + ', '.join(f"{k.replace('|', ' ')} {v['fd_w']:.0%}" for k, v in top))

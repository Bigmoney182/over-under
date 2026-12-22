"""Monthly self-check (user 2026-11-17, idea #7). Usage: python3 learn.py results.json weights.json > learn.txt
Reads graded Over rows that carry drv (reason -> chance points), p_old and p_new (written by edge.py / context.py from 2026-11-17 on).
1. blend_new: the mix of the old model and the edge projection with the lowest Brier score (0..1 in 0.1 steps, needs 100+ rows; moves at most 0.15 a month).
2. Each reason k (min, opp, wowy, recency, median, hot, cold, pace, form, out, travel, refs, pin): over rows where it moved the pick by 0.5+ pts (40+ rows),
   if picks it pushed UP hit less often than the bot said (or picks it pushed DOWN hit more), it is over-weighted -> w[k] x0.75; if it under-sold -> x1.10.
   Weights stay between 0 and 1.5. A reason at 0 is effectively switched off.
3. Backtest: Brier score of the final chance with and without each reason, so any change is checked on past results before it counts.
Writes weights.json {blend_new, w:{k: weight}, updated, n} and prints a short report."""
import json, sys, datetime as dt
fr, fw = sys.argv[1:3]
try: W = json.load(open(fw))
except Exception: W = {}
w = dict(W.get('w') or {}); bw0 = float(W.get('blend_new', .35))
rows = [r for r in json.load(open(fr)) if r.get('result') in ('Hit', 'Miss') and r.get('side', 'Over') == 'Over' and r.get('model_pct') is not None]
y = lambda r: 1.0 if r['result'] == 'Hit' else 0.0
brier = lambda xs, f: sum((f(r) - y(r))**2 for r in xs)/len(xs) if xs else None
out = [f"learn.py · {len(rows)} graded rows"]
both = [r for r in rows if r.get('p_old') is not None and r.get('p_new') is not None]
if len(both) >= 100:
    best = min((brier(both, lambda r, b=b/10: (1 - b)*r['p_old'] + b*r['p_new']), b/10) for b in range(11))
    bw = max(bw0 - .15, min(bw0 + .15, best[1]))
    out.append(f"blend_new {bw0:.2f} -> {bw:.2f} (best on {len(both)} rows: {best[1]:.1f}, Brier {best[0]:.4f}; old model alone {brier(both, lambda r: r['p_old']):.4f}, edge alone {brier(both, lambda r: r['p_new']):.4f})")
else:
    bw = bw0; out.append(f"blend_new stays {bw:.2f} (only {len(both)} rows with both chances; needs 100)")
withd = [r for r in rows if isinstance(r.get('drv'), dict)]
keys = sorted({k for r in withd for k in r['drv']})
for k in keys:
    xs = [r for r in withd if abs(float(r['drv'].get(k, 0))) >= .5]
    if len(xs) < 40: out.append(f"  {k}: {len(xs)} rows — not enough yet (40)"); continue
    s = sum((y(r) - float(r['model_pct']))*(1 if r['drv'][k] > 0 else -1) for r in xs)/len(xs)   # >0 = reason under-sold, <0 = over-sold
    b_with = brier(xs, lambda r: float(r['model_pct'])); b_wo = brier(xs, lambda r: min(.99, max(.01, float(r['model_pct']) - float(r['drv'][k])/100)))
    old = float(w.get(k, 1.0)); new = old*.75 if s < -.03 else old*1.10 if s > .03 else old; new = round(max(0.0, min(1.5, new)), 2); w[k] = new
    out.append(f"  {k}: {len(xs)} rows · hit vs bot {s*100:+.1f} pts in its direction · Brier with {b_with:.4f} / without {b_wo:.4f} · weight {old:.2f} -> {new:.2f}")
json.dump({'blend_new': round(bw, 2), 'w': w, 'updated': dt.date.today().isoformat(), 'n': len(rows)}, open(fw, 'w'), indent=1)
print("\n".join(out))

"""Market sanity check (2026-12-02) + FanDuel lines only (2026-12-04, user: "stick with FanDuel's lines only").
Run after edge.py, before line movement / tagging.
Usage: python3 sanity.py out_v6.json out_nba.json
Step 1 - FanDuel only: every row is priced at FanDuel's price (fanduel_odds, or best_book FanDuel). The old best price
  is kept as alt_book / alt_price. A row FanDuel hasn't priced loses best_book, gets no_fd=true, skip=true
  (skip_reason "not on FanDuel") and can never be a bet. Every later step (grades, bets, cards, parlays, message) sees FanDuel only.
Step 2 - market sanity: the bot can't be far above what FanDuel says.
  gap = bot chance - FanDuel's implied chance.
  - core rows: the gap is capped at 20 pts (anything past 12 pts keeps only a quarter of the extra)
  - more_option / fewer than 10 games logged: the gap is capped at 10 pts (past 6 pts keeps a quarter)
  Capped rows get mkt_cap=true, a ctx chip and an adj note. A row that doesn't beat FanDuel's price becomes Skip,
  and a bet needs 7+ pts over FanDuel's price (else bet=false)."""
import json, sys
f6, fnba = sys.argv[1:3]
def load(f):
    try: return json.load(open(f))
    except Exception: return None
def rows_of(o): return (o.get('rows') if isinstance(o, dict) else o) or []
impl = lambda o: 100 / (o + 100) if o > 0 else -o / (-o + 100)
amer = lambda p: round(-100 * p / (1 - p)) if p >= .5 else round(100 * (1 - p) / p)
def odds(v):
    try:
        v = int(float(v)); return v if abs(v) >= 100 else None
    except (TypeError, ValueError): return None
def fd_of(r):
    v = odds(r.get('fanduel_odds'))
    if v is not None: return v
    return odds(r.get('price_used')) if r.get('best_book') == 'FanDuel' else None
o6, onba = load(f6), load(fnba); n = cut = sk = fdn = nofd = unbet = 0
ROWS = rows_of(o6) + rows_of(onba)
for r in ROWS:   # step 1: FanDuel only
    if r.get('side', 'Over') != 'Over': continue
    fd = fd_of(r)
    if fd is not None:
        if r.get('best_book') and r.get('best_book') != 'FanDuel': r['alt_book'], r['alt_price'] = r['best_book'], r.get('price_used')
        r['best_book'] = 'FanDuel'; r['price_used'] = fd; r['price_source'] = 'FanDuel'; r['n_books'] = 1; fdn += 1
    elif r.get('best_book') or r.get('bet'):
        if r.get('best_book'): r['alt_book'], r['alt_price'] = r['best_book'], r.get('price_used')
        r['best_book'] = None; r['no_fd'] = True; r['skip'] = True; r['skip_reason'] = 'not on FanDuel'
        if r.get('bet'): r['bet'] = False; r['stake'] = None; unbet += 1
        nofd += 1
for r in ROWS:   # step 2: sanity vs FanDuel's price
    if r.get('side', 'Over') != 'Over' or r.get('model_pct') is None or r.get('best_book') != 'FanDuel': continue
    o = odds(r.get('price_used'))
    try: p = float(r['model_pct'])
    except (TypeError, ValueError): continue
    if o is None: continue
    n += 1; im = impl(o); gap = p - im
    rc = r.get('recent') or []
    if isinstance(rc, str):
        try: rc = json.loads(rc)
        except Exception: rc = []
    thin = bool(r.get('more_option')) or len([q for q in rc if isinstance(q, dict) and q.get('v') is not None]) < 10
    soft, hard = (.06, .10) if thin else (.12, .20)
    if gap > soft:
        new = im + min(hard, soft + (gap - soft) * .25)
        r['model_pct'] = round(new, 3); r['p_over'] = round(new, 3); r['p_under'] = round(1 - new, 3); r['fair_odds'] = amer(new); r['mkt_cap'] = True; cut += 1
        note = f"Bot was {round(p * 100)}% vs {round(im * 100)}% FanDuel implied — pulled toward the market ({round(new * 100)}%){' · thin data' if thin else ''}"
        r['adj'] = (r.get('adj') or []) + [f"market cap {new - p:+.2f}"]
        ctx = r.get('ctx') or []
        if isinstance(ctx, list): ctx.append({'t': note, 'd': 'down', 'k': 'mkt_cap', 'x': round(new - p, 3)}); r['ctx'] = ctx
        p = new; gap = p - im
    if gap <= 0 and not r.get('skip'): r['skip'] = True; r['skip_reason'] = 'FanDuel price too short'; sk += 1
    if r.get('bet') and gap < .07: r['bet'] = False; r['stake'] = None; unbet += 1
json.dump(o6, open(f6, 'w')) if o6 is not None else None
json.dump(onba, open(fnba, 'w')) if onba is not None else None
print(f"FanDuel only: {fdn} rows on FanDuel's price · {nofd} not on FanDuel (skipped, never bets) · sanity: {n} checked · {cut} pulled toward the market · {sk} new skips · {unbet} bets dropped")

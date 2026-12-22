"""Keep the results tracker small (the page refuses files over 8 MB). Usage: python3 slim_results.py in.json out.json [max_mb=6.5]
Keeps only the fields grading, the results page and calibrate.py use. Consistent tag = cons_tag (cons is the red-flags list).
2026-11-16: also keeps the situation fields (matchup, role, minutes, PP1, blowout), gradeA_min, close_price (beat-the-close) and the game-context flags.
2026-11-17: also drv (reason -> chance points), p_old, p_new, proj2, min_proj for learn.py (monthly self-check).
2026-12-07 (file hit 8.4 MB): two tiers. Recent rows (last RECENT_DAYS days, and every Pending row) keep the full KEEP set.
Older graded rows keep only LEAN (record, $ profit, calibration, prop-type pruning, top players, learn.py's drv/p_old/p_new).
If the file is still over max_mb, the recent window shrinks (21 -> 14 -> 7 -> 3 -> 0 days), then old rows drop drv too.
Nothing is ever deleted: every row stays, with its result, price and chance."""
import json, sys, datetime as dt
KEEP = {'key','date','sport','player','player_id','team','opp','game','home','away','start','venue','market','side','line','actual','result',
        'model','model_pct','p_over','confidence','band','tier','rank','edge_score','proj','price_used','price_source','fair_odds','fanduel_odds',
        'novig_odds','best_book','line_source','long_shot','ls_cover','ladder_option','more_option','info_only','skip','bet','stake','card65','cons_tag',
        'core','b2b','form_ok','venue_weak','card80','l10_hits','l10_n','last5_hits','last5_n','ty_hits','ty_n','team_total',
        'gradeA_min','close_price','late_note','dvp_rank','dvp_pos','tough','role_up','new_starter','mins_down','pp1','blowout_risk',
        'median','hot','pace_f','opp_form','ref_f','drv','p_old','p_new','proj2','min_proj',
        'ver','line_moved','skip_reason','extra'}   # 2026-11-30: bot version, line-moved flag, why skipped
LEAN = {'key','date','sport','player','team','opp','venue','market','side','line','actual','result','model_pct','price_used','fanduel_odds',
        'best_book','long_shot','ladder_option','more_option','skip','bet','stake','card65','cons_tag','core','card80','gradeA_min',
        'close_price','line_moved','ver','extra','tier','edge_score','drv','p_old','p_new'}
src, dst = sys.argv[1], sys.argv[2]
MAX = float(sys.argv[3]) if len(sys.argv) > 3 else 6.5
rows = json.load(open(src))
if isinstance(rows, dict): rows = rows.get('rows', [])
def rnd(v):
    if isinstance(v, float): return round(v, 4)
    if isinstance(v, dict): return {k: rnd(x) for k, x in v.items()}
    return v
def build(days, drop_drv):
    cut = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    out = []
    for r in rows:
        recent = str(r.get('date', '')) >= cut or r.get('result') in (None, '', 'Pending')
        keep = KEEP if recent else (LEAN - {'drv'} if drop_drv else LEAN)
        s = {k: rnd(v) for k, v in r.items() if k in keep and v is not None}
        if r.get('cons') is True: s['cons_tag'] = True
        out.append(s)
    return out, json.dumps(out, separators=(',', ':'))
for days, dd in ((21, False), (14, False), (7, False), (3, False), (0, False), (0, True)):
    out, txt = build(days, dd)
    mb = len(txt.encode()) / 1e6
    if mb <= MAX: break
open(dst, 'w').write(txt)
print(f"{len(out)} rows · {mb:.2f} MB (full detail kept for the last {days} days{', old rows without drv' if dd else ''})")

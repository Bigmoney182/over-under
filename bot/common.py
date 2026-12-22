"""Small helpers shared by the runner scripts."""
import json, re, subprocess, unicodedata
def get(u, tries=3):
    for _ in range(tries):
        try: return json.loads(subprocess.run(['curl', '-s', '-L', '-m', '25', '--compressed', u], capture_output=True, text=True).stdout)
        except Exception: pass
    return {}
def norm(n):
    n = re.sub(r'\s*\([A-Z]{2,4}\)\s*$', '', n or ''); n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower()
    n = re.sub(r"[.'’]", '', n); n = re.sub(r'\b(jr|sr|ii|iii|iv)\b', '', n); return re.sub(r'[\s-]+', ' ', n).strip()
def load(f, d=None):
    try: return json.load(open(f, encoding='utf-8'))
    except Exception: return d
def save(f, o): json.dump(o, open(f, 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False)
def rows_of(o): return (o.get('rows') if isinstance(o, dict) else o) or []
BREF = {'PHX': 'PHO', 'BKN': 'BRK', 'CHA': 'CHO'}   # the NBA model's team codes
def bref(t): return BREF.get(t, t)
OUT = ('Out', 'Doubtful', 'Injured Reserve', 'Suspension', 'Suspended')
def injuries(sp):
    """{team name: ...} from ESPN's league feed -> {normalized player: (name, status, note, when, team name)}"""
    path = 'basketball/nba' if sp == 'NBA' else 'hockey/nhl'; res = {}
    for t in get(f'https://site.api.espn.com/apis/site/v2/sports/{path}/injuries').get('injuries', []):
        for i in t.get('injuries', []):
            n = (i.get('athlete') or {}).get('displayName')
            if n: res[norm(n)] = (n, i.get('status') or '', (i.get('shortComment') or '')[:220], i.get('date'), t.get('displayName'))
    return res

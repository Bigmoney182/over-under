"""feed.json (parlay_lines.py) -> {"prices": {"Player|Market|line": {"books": {...}}}, "main_lines": {"Player|Market": line}} split by sport.
Usage: python3 feed_prices.py feed.json nba|nhl > out.json   (names are already normalized; both builders normalize with the same rule)"""
import json, sys
F = json.load(open(sys.argv[1])); sp = sys.argv[2]
M = {'nba': ('Points', 'Rebounds', 'Assists', 'PRA', 'Threes'), 'nhl': ('SOG', 'Points', 'Assists', 'Goals')}[sp]
# NHL and NBA both use "Points"/"Assists": a name only appears in one league's feed rows, so a shared key is fine
out = dict(prices={k: v for k, v in F['prices'].items() if k.split('|')[1] in M}, main_lines={k: v for k, v in F['main'].items() if k.split('|')[1] in M})
print(json.dumps(out))

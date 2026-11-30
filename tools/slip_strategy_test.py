"""Which slip strategy actually wins? Simulated day by day over the backtest.

Every fixture is priced with the same model the site uses, using past matches
only, then each day's slips are built and settled against the real score.

Strategies compared:
  published  only the pick the site would have printed, no leg cap
  capped4    the whole market book, at most four legs
  capped8    the whole market book, at most eight legs (today's behaviour)
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backtest as bt
from wakamaria import slips

MARGIN = 1.06


def book(probs):
    options = [{"tip": t, "odds": round(1.0 / (p * MARGIN), 2), "confidence": round(p, 4)}
               for t, p in probs.items() if p > 0.02]
    options.sort(key=lambda o: o["odds"])
    return json.dumps(options)


def main():
    matches = bt.load_matches()
    matches.sort(key=lambda m: (m["date"], m["league"]))
    engines, played = {}, {}
    by_day = collections.defaultdict(list)

    for m in matches:
        lg = m["league"]
        eng = engines.setdefault(lg, bt.Ratings(opponent_adjusted=True, decay=True))
        played[lg] = played.get(lg, 0) + 1
        if played[lg] > 1:
            r = eng.rate(m["date"])
            h = r.get(m["home"], (1.0, 1.0))
            a = r.get(m["away"], (1.0, 1.0))
            ah, aa = eng.league_averages(m["date"])
            share = ah / (ah + aa) if (ah + aa) else 0.55
            lh, la = bt.expected_goals(h, a, ah + aa, share)
            probs = bt.market_probabilities(bt.score_grid(lh, la, -0.08))
            tip = max(probs, key=probs.get)
            by_day[str(m["date"])[:10]].append({
                "name": f"{m['home']}|{m['away']}",
                "league": lg,
                "home_team": m["home"], "away_team": m["away"],
                "kickoff": f"{m['date']} 15:00:00",
                "prediction": tip,
                "odds": round(1.0 / (probs[tip] * MARGIN), 2),
                "confidence": probs[tip],
                "markets": book(probs),
                "result_confirmed": 1,
                "outcome": "Win" if bt.outcome(tip, m["hg"], m["ag"]) else "Lose",
                "home_score": m["hg"], "away_score": m["ag"],
            })
        eng.add(m)

    strategies = {"published": None, "capped4": 4, "capped8": 8}
    tally = {(s, t): [0, 0] for s in strategies for t in slips.TARGETS}   # built, won
    days_used = 0

    for day, rows in by_day.items():
        if len(rows) < 6:
            continue
        days_used += 1
        for name, cap in strategies.items():
            pool = rows if name != "published" else [slips.published_only(r) for r in rows]
            for group in slips.build_all(pool, limit=3, cap=cap if cap else 20):
                for slip in group["slips"]:
                    cell = tally[(name, group["target"])]
                    cell[0] += 1
                    if slips.settled(slip):
                        cell[1] += 1

    print(f"{days_used} days simulated\n")
    print(f"{'target':>7}  {'published':>18}{'cap 4 legs':>18}{'cap 8 legs':>18}")
    for target in slips.TARGETS:
        line = f"{target:>7.1f}  "
        for name in ("published", "capped4", "capped8"):
            built, won = tally[(name, target)]
            rate = f"{100*won/built:5.1f}%" if built else "    -"
            line += f"{won:>7}/{built:<5}{rate:>5}  "
        print(line)

    print(f"\n{'all targets':>18}")
    for name in ("published", "capped4", "capped8"):
        built = sum(v[0] for (s, t), v in tally.items() if s == name)
        won = sum(v[1] for (s, t), v in tally.items() if s == name)
        print(f"  {name:<10} {won:>6}/{built:<6} {100*won/built:>5.1f}%")


if __name__ == "__main__":
    main()

"""Does a goals guard help? Compare the model with and without it.

The guard: never pick Under 4.5 (or Under 3.5) for a match where the two
teams' recent matches average N goals or more, for several values of N.
Everything else is identical, and every prediction uses past matches only.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backtest as bt

THRESHOLDS = (3.0, 3.5, 4.0, 4.5, 5.0)
GUARDED = {"Under 4.5", "Under 3.5"}


def recent(hist, team, n=5):
    games = hist.get(team, [])[-n:]
    return sum(games) / n if len(games) >= n else None


def pick_ben(probs, allowed):
    return max((t for t in probs if t in allowed), key=lambda t: probs[t], default=None)


def pick_grace(probs, allowed):
    floor = [t for t in allowed if probs.get(t, 0) >= 0.80]
    if floor:
        return min(floor, key=lambda t: probs[t])
    return pick_ben(probs, allowed)


def main():
    matches = bt.load_matches()
    matches.sort(key=lambda m: (m["date"], m["league"]))
    engines, played, hist = {}, {}, {}
    rows = []

    for m in matches:
        league = m["league"]
        eng = engines.setdefault(league, bt.Ratings(opponent_adjusted=True, decay=True))
        played[league] = played.get(league, 0) + 1

        if played[league] > 1:
            ratings = eng.rate(m["date"])
            home = ratings.get(m["home"], (1.0, 1.0))
            away = ratings.get(m["away"], (1.0, 1.0))
            avg_h, avg_a = eng.league_averages(m["date"])
            share = avg_h / (avg_h + avg_a) if (avg_h + avg_a) else 0.55
            lam_h, lam_a = bt.expected_goals(home, away, avg_h + avg_a, share)
            probs = bt.market_probabilities(bt.score_grid(lam_h, lam_a, -0.08))

            rh, ra = recent(hist, m["home"]), recent(hist, m["away"])
            combined = (rh + ra) / 2 if (rh is not None and ra is not None) else None

            record = {"combined": combined, "hg": m["hg"], "ag": m["ag"], "picks": {}}
            for threshold in THRESHOLDS:
                cut = combined is not None and combined >= threshold
                allowed = set(probs) - GUARDED if cut else set(probs)
                for name, picker in (("ben", pick_ben), ("grace", pick_grace)):
                    tip = picker(probs, allowed)
                    record["picks"][(threshold, name)] = (
                        tip, bt.outcome(tip, m["hg"], m["ag"]), probs[tip], cut)
            # the untouched baseline
            for name, picker in (("ben", pick_ben), ("grace", pick_grace)):
                tip = picker(probs, set(probs))
                record["picks"][(None, name)] = (
                    tip, bt.outcome(tip, m["hg"], m["ag"]), probs[tip], False)
            rows.append(record)

        eng.add(m)
        hist.setdefault(m["home"], []).append(m["hg"] + m["ag"])
        hist.setdefault(m["away"], []).append(m["hg"] + m["ag"])

    n = len(rows)
    print(f"matches: {n}\n")

    def rate(threshold, name):
        return sum(1 for r in rows if r["picks"][(threshold, name)][1]) / n

    print(f"{'guard at':<10}{'touched':>9}{'Ben':>10}{'Grace':>10}{'Ben price':>11}")
    print(f"{'none':<10}{0:>9}{100*rate(None,'ben'):>9.1f}%{100*rate(None,'grace'):>9.1f}%"
          f"{sum(1/max(r['picks'][(None,'ben')][2],1e-9) for r in rows)/n:>11.3f}")
    for threshold in THRESHOLDS:
        touched = sum(1 for r in rows if r["picks"][(threshold, "ben")][3])
        price = sum(1/max(r["picks"][(threshold, "ben")][2], 1e-9) for r in rows) / n
        print(f"{threshold:<10.1f}{touched:>9}{100*rate(threshold,'ben'):>9.1f}%"
              f"{100*rate(threshold,'grace'):>9.1f}%{price:>11.3f}")

    print("\nonly the matches a 3.5 guard touches:")
    sub = [r for r in rows if r["picks"][(3.5, "ben")][3]]
    for name in ("ben", "grace"):
        before = sum(1 for r in sub if r["picks"][(None, name)][1])
        after = sum(1 for r in sub if r["picks"][(3.5, name)][1])
        print(f"  {name:<6} today {100*before/len(sub):5.1f}%   guarded {100*after/len(sub):5.1f}%   n={len(sub)}")

    swaps = {}
    for r in rows:
        b = r["picks"][(None, "ben")][0]
        a = r["picks"][(3.5, "ben")][0]
        if b != a:
            swaps[(b, a)] = swaps.get((b, a), 0) + 1
    print("\nwhat the guard switches to:")
    for (b, a), c in sorted(swaps.items(), key=lambda x: -x[1])[:6]:
        print(f"  {b:<10} -> {a:<10} {c:>5}")


if __name__ == "__main__":
    main()

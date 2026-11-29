"""Build a slip that reaches a total-odds target from one day's predictions.

The picker is deliberately dumb about leagues and markets and smart about one
thing only: chance. For a fixed number of legs, taking the most likely options
maximises the chance of the slip coming in, and all prices are above 1, so the
first number of legs that reaches the target is the fewest that can. Fewest legs
is the same as highest chance, so the search stops there.

Pure: no Frappe, no network, no clock. Given rows and a target, returns legs.
"""

TARGETS = (1.5, 2.0, 3.0, 4.0, 5.0, 10.0)
MAX_SLIPS = 5   # how many alternative slips to offer per target


def _odds(row):
    try:
        value = float(row.get("odds") or 0)
    except (TypeError, ValueError):
        return 0.0
    return value if value > 1.0 else 0.0


def _chance(row):
    try:
        return float(row.get("confidence") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def eligible(rows):
    """Fixtures we can put on a slip at all."""
    out = []
    for row in rows or []:
        if not row.get("prediction") or _odds(row) <= 1.0:
            continue
        out.append(row)
    return out


def build(rows, target):
    """Return a slip reaching `target` odds, or None if the day cannot supply it.

    Two steps. First, find the fewest legs that can reach the target at all —
    every price is above 1, so that is simply the shortest run of the longest
    prices. Fewest legs is the highest chance of the slip landing, which is the
    thing being maximised.

    Second, improve the chance inside that leg count: repeatedly swap the least
    likely chosen fixture for an unchosen one that is more likely, as long as
    the total still reaches the target. That never adds a leg, so the chance can
    only go up.
    """
    pool = eligible(rows)
    if not pool:
        return None

    by_odds = sorted(pool, key=lambda r: (-_odds(r), -_chance(r)))
    reach = 1.0
    legs = None
    for index, row in enumerate(by_odds, 1):
        reach *= _odds(row)
        if reach >= target:
            legs = by_odds[:index]
            break

    if legs is None:
        # Even every fixture on the day cannot reach this target.
        total = 1.0
        for row in by_odds:
            total *= _odds(row)
        return {"target": target, "odds": round(total, 2),
                "legs": sorted(by_odds, key=lambda r: -_chance(r)), "short": True}

    chosen_ids = {id(row) for row in legs}
    while True:
        legs.sort(key=lambda r: -_chance(r))
        weakest = legs[-1]
        total = 1.0
        for row in legs:
            total *= _odds(row)
        better = None
        for candidate in pool:
            if id(candidate) in chosen_ids:
                continue
            if _chance(candidate) <= _chance(weakest):
                continue
            if total / _odds(weakest) * _odds(candidate) >= target - 1e-9:
                if better is None or _chance(candidate) > _chance(better):
                    better = candidate
        if better is None:
            break
        legs.remove(weakest)
        chosen_ids.discard(id(weakest))
        legs.append(better)
        chosen_ids.add(id(better))

    total = 1.0
    for row in legs:
        total *= _odds(row)
    return {"target": target, "odds": round(total, 2),
            "legs": sorted(legs, key=lambda r: -_chance(r)), "short": False}


def build_many(rows, target, limit=MAX_SLIPS):
    """Several DIFFERENT slips for the same target.

    One slip can lose while another wins, so a busy day should offer more than
    one way to reach the same odds. Each slip is taken out of the pool before
    the next is built, so no two ever share a fixture — they are genuinely
    separate bets, not the same bet twice.
    """
    pool = eligible(rows)
    out = []
    while len(out) < limit:
        slip = build(pool, target)
        if not slip or slip["short"]:
            break
        out.append(slip)
        used = {id(leg) for leg in slip["legs"]}
        pool = [row for row in pool if id(row) not in used]
    return out


def build_all(rows, targets=TARGETS, limit=MAX_SLIPS):
    """Every reachable target with the slips that can be built for it."""
    out = []
    for target in targets:
        slips = build_many(rows, target, limit=limit)
        if slips:
            out.append({"target": target, "slips": slips})
    return out


def outcome_of(leg, home_score, away_score):
    """Whether a leg won, reusing rules.evaluate without importing Frappe."""
    from wakamaria.rules import evaluate
    return evaluate(leg.get("prediction"), home_score, away_score)


def settled(slip):
    """Did the slip win? None while any leg is undecided."""
    won = True
    for leg in slip["legs"]:
        result = leg.get("outcome")
        if result not in ("Win", "Lose"):
            return None
        if result == "Lose":
            won = False
    return won

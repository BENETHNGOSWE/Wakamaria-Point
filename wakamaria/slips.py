"""Build a slip that reaches a total-odds target from one day's fixtures.

Two rules shape this.

The owner's rule: a slip for 1, 2 or 3 odds may use at most four matches.
Above that the leg count is allowed to grow, because a 10-odds slip cannot be
honest with four legs.

The arithmetic: total odds multiply, so k legs priced about target**(1/k) each
land exactly on the target. A 2-odds slip wants two legs near 1.41 -- not nine
legs near 1.08. That is why slips read the whole market book for each fixture
and not just the single published pick, which is always the safest option on
the card and therefore always the shortest price.

Chance is maximised by using as few legs as can reach the target, and by
picking, for each leg, the cheapest option that is still long enough. Nothing
here changes what the site publishes.
"""

import json
import math

# The targets the site offers. 5 and 10 were removed at the owner's request:
# they cannot be honest in a short slip, and a slip that loses five times in ten
# is not more useful because it says 10 on the button.
#
# 3 and 4 were removed for the same reason, with numbers behind it. Four legs of
# ~1.44 win about a third of the time however good the model is, so those slips
# lost steadily and taught readers nothing. A 1.5 slip is roughly a coin flip
# and a 2.0 slip about one in two -- that is the range where the page can be
# trusted. The builder for longer totals still exists (build_risky, build with
# an explicit target); the site simply no longer sells them as the daily slip.
TARGETS = (1.5, 2.0)

# Slips are the published Grace pick and nothing else. Grace already takes the
# best price among the options it rates at 80% or better, so its legs are longer
# than Ben's and fewer of them are needed for the same target.
GRACE_MAX_LEGS = 6

# The high-risk block: two or three matches, over 4 odds. These legs are the
# longest prices the model still rates at 30%, which is a deliberately less
# certain option than Grace would ever publish.
# High-risk slips are not aimed at 5, 7, 9 or 20: any total between these two
# is in range, whatever the matches give.
RISK_MIN_ODDS = 5.0
RISK_MAX_ODDS = 25.0
RISK_FLOOR = 0.40
RISK_MIN_PRICE = 1.80
RISK_MAX_PRICE = 3.20
RISK_MAX_LEGS = 3
# Fewer, better slips. Five slips a day on a 50% market is three losers a day
# by arithmetic, which is what readers actually saw.
MAX_SLIPS = 3

# Legs allowed per target. 1-3 odds: four matches, the owner's rule.
MAX_LEGS = {1.5: 4, 2.0: 4, 3.0: 4, 4.0: 6, 5.0: 6, 10.0: 8}


def max_legs(target):
    """Legs allowed for a target, following the nearest listed target."""
    nearest = min(MAX_LEGS, key=lambda t: abs(t - float(target)))
    return MAX_LEGS[nearest]


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def options_of(row):
    """Every priced option for a fixture, longest price last.

    Falls back to the single published pick when a fixture was stored before
    the market book existed.
    """
    raw = row.get("markets") if isinstance(row, dict) else None
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = []
        clean = []
        for option in parsed or []:
            price = _number(option.get("odds"))
            if price > 1.0 and option.get("tip"):
                clean.append({"tip": option["tip"], "odds": price,
                              "confidence": _number(option.get("confidence"))})
        if clean:
            return sorted(clean, key=lambda o: o["odds"])

    price = _number(row.get("odds"))
    if row.get("prediction") and price > 1.0:
        return [{"tip": row["prediction"], "odds": price,
                 "confidence": _number(row.get("confidence"))}]
    return []


def eligible(rows):
    """Fixtures that can go on a slip at all."""
    return [row for row in (rows or []) if options_of(row)]


def _fit(options, ideal):
    """The leg we would use on this fixture for an ideal price.

    The cheapest option that still reaches the leg's share of the target. The
    old rule took whatever price sat closest to the ideal, which sometimes went
    *below* it and forced another leg to cover the gap with a longer, less
    likely price. Never going below means every leg is the shortest one that
    does its job, and since short prices are safe prices, the slip's combined
    chance goes up while its total stays on target.
    """
    at_or_above = [o for o in options if o["odds"] >= ideal]
    if at_or_above:
        return min(at_or_above, key=lambda o: (o["odds"], -o["confidence"]))
    # A fixture priced entirely below its share: its longest option has to do.
    return max(options, key=lambda o: o["odds"])


def _leg(row, option):
    leg = dict(row)
    leg["prediction"] = option["tip"]
    leg["odds"] = option["odds"]
    leg["confidence"] = option["confidence"]
    return leg


def _attempt(pool, target, legs_wanted):
    """One slip using exactly `legs_wanted` legs, or None if short."""
    ideal = float(target) ** (1.0 / legs_wanted)
    fitted = []
    for row in pool:
        options = options_of(row)
        if not options:
            continue
        best = _fit(options, ideal)
        fitted.append((abs(math.log(best["odds"] / ideal)), -best["confidence"], row, best))
    if len(fitted) < legs_wanted:
        return None

    fitted.sort(key=lambda item: (item[0], item[1]))
    chosen = fitted[:legs_wanted]
    total = 1.0
    for _, _, _, option in chosen:
        total *= option["odds"]

    # Prices rarely sit exactly on the ideal, so nudge the shortest leg up if
    # the product falls under the target.
    spare = fitted[legs_wanted:]
    while total < target and spare:
        shortest = min(range(len(chosen)), key=lambda i: chosen[i][3]["odds"])
        best_swap, best_total = None, total
        for index, candidate in enumerate(spare):
            trial = total / chosen[shortest][3]["odds"] * candidate[3]["odds"]
            if trial > best_total:
                best_swap, best_total = index, trial
        if best_swap is None:
            break
        total = best_total
        chosen[shortest] = spare.pop(best_swap)

    if total < target:
        return None
    legs = [_leg(row, option) for _, _, row, option in chosen]
    legs.sort(key=lambda leg: -leg["confidence"])
    return {"target": float(target), "odds": round(total, 2), "legs": legs, "short": False}


def build(rows, target, cap=None):
    """The best slip for this target, or None if the day cannot supply one.

    A slip is at least two matches; one leg is just a single bet. Among the leg
    counts allowed for the target, the one that lands closest to the target
    wins, so a 5-odds slip is 5.64 rather than 11.56.

    `cap` overrides the leg limit, which only the review uses: it asks what the
    published picks would have done with no four-match rule in the way.
    """
    pool = eligible(rows)
    if not pool:
        return None
    best = None
    limit_on_legs = max_legs(target) if cap is None else cap
    for legs_wanted in range(2, limit_on_legs + 1):
        slip = _attempt(pool, target, legs_wanted)
        if slip and (best is None or (round(slip["odds"], 2), legs_wanted) < (round(best["odds"], 2), len(best["legs"]))):
            best = slip
    return best


def build_many(rows, target, limit=MAX_SLIPS, cap=None):
    """Several different slips for the same target.

    One slip can lose while another wins, so a busy day offers more than one
    way to reach the same odds. Each slip takes its fixtures out of the pool
    before the next is built, so no two share a match.
    """
    pool = eligible(rows)
    out = []
    while len(out) < limit:
        slip = build(pool, target, cap=cap)
        if not slip:
            break
        out.append(slip)
        used = {leg["name"] for leg in slip["legs"]}
        pool = [row for row in pool if row.get("name") not in used]
    return out


def build_all(rows, targets=TARGETS, limit=MAX_SLIPS, cap=None):
    """Every reachable target, with the slips that can be built for it."""
    out = []
    for target in targets:
        slips = build_many(rows, target, limit=limit, cap=cap)
        if slips:
            out.append({"target": target, "slips": slips})
    return out


def outcome_of(leg):
    """Win/Lose/Pending for one slip leg, from the final score."""
    if not leg.get("result_confirmed"):
        return None
    home, away = leg.get("home_score"), leg.get("away_score")
    if home is None or away is None:
        return None
    from wakamaria.rules import evaluate
    return evaluate(leg.get("prediction"), home, away)


def settled(slip):
    """Did the whole slip come in? None while any leg is undecided."""
    won = True
    for leg in slip["legs"]:
        result = outcome_of(leg)
        if result not in ("Win", "Lose"):
            return None
        if result == "Lose":
            won = False
    return won

def published_only(row):
    """The fixture with only its published pick available."""
    copy = dict(row)
    copy["markets"] = json.dumps([{
        "tip": row.get("prediction"),
        "odds": _number(row.get("odds")),
        "confidence": _number(row.get("confidence")),
    }])
    return copy


def review(rows, targets=TARGETS, limit=MAX_SLIPS, cap=None):
    """How would slips have done yesterday, two ways?

    `published` uses only the pick the site published for each fixture.
    `market` uses the whole market book, which is what the builder does now.

    `cap` lifts the four-match rule so the published-pick version can reach a
    target at all: nine 1.09 legs are needed for 2 odds, and the rule forbids
    that. Returns one row per target and mode.
    """
    report = []
    for target in targets:
        for mode in ("published", "market"):
            pool = rows if mode == "market" else [published_only(r) for r in rows]
            # The lifted cap exists only so the published-pick version can reach
            # a target at all. The market version must keep the real four-match
            # rule, or the review rebuilds slips the site never showed.
            built = build_many(pool, target, limit=limit,
                               cap=cap if mode == "published" else None)
            wins = losses = pending = 0
            for slip in built:
                result = settled(slip)
                if result is True:
                    wins += 1
                elif result is False:
                    losses += 1
                else:
                    pending += 1
            report.append({
                "target": float(target), "mode": mode, "built": len(built),
                "wins": wins, "losses": losses, "pending": pending,
                "legs": [len(s["legs"]) for s in built],
            })
    return report


def review_text(report):
    """The review as a plain table, for the bench."""
    lines = [f"{'target':>7}  {'pick':<10}{'slips':>6}{'won':>5}{'lost':>5}{'open':>5}  legs"]
    for row in report:
        legs = ",".join(str(n) for n in row["legs"]) or "-"
        lines.append(f"{row['target']:>7.1f}  {row['mode']:<10}{row['built']:>6}"
                     f"{row['wins']:>5}{row['losses']:>5}{row['pending']:>5}  {legs}")
    return "\n".join(lines)

def swap_review(rows, targets=TARGETS, limit=MAX_SLIPS):
    """The slips we made, with every leg swapped for the published pick.

    The review above builds different slips; this one keeps the matches that
    were actually on the site and asks what would have happened if each leg had
    been the fixture's published prediction instead of the market the slip
    chose.
    """
    from wakamaria.rules import evaluate

    by_name = {row.get("name"): row for row in rows}
    report = []
    for target in targets:
        entries = []
        for slip in build_many(rows, target, limit=limit):
            legs = []
            won = True
            open_leg = False
            for leg in slip["legs"]:
                row = by_name.get(leg["name"], {})
                pick = row.get("prediction")
                home, away = row.get("home_score"), row.get("away_score")
                if row.get("result_confirmed") and home is not None and away is not None:
                    result = evaluate(pick, home, away)
                else:
                    result = None
                legs.append({
                    "fixture": f"{leg.get('home_team')} v {leg.get('away_team')}",
                    "slip_pick": leg["prediction"], "slip_odds": leg["odds"],
                    "published": pick, "published_odds": row.get("odds"),
                    "published_result": result,
                    "score": f"{home}-{away}" if home is not None else "",
                })
                if result == "Lose":
                    won = False
                elif result not in ("Win", "Lose"):
                    open_leg = True
            entries.append({"legs": legs,
                            "won": None if open_leg else won,
                            "slip_odds": slip["odds"]})
        report.append({"target": float(target), "slips": entries})
    return report


def swap_text(report):
    """A one-line summary per target, then each slip underneath."""
    lines = []
    for group in report:
        slips_ = group["slips"]
        if not slips_:
            lines.append(f"{group['target']:>5} odds: no slips")
            continue
        won = sum(1 for s in slips_ if s["won"] is True)
        lines.append(f"{group['target']:>5} odds: {won} of {len(slips_)} would win "
                     f"with the published pick")
        for index, slip in enumerate(slips_):
            mark = "WIN " if slip["won"] else "lose"
            picks = " | ".join(f"{l['fixture']}: {l['slip_pick']} -> {l['published']} "
                               f"({l['published_result'] or 'open'} {l['score']})"
                               for l in slip["legs"])
            lines.append(f"   slip {index + 1} [{mark}] {picks}")
    return "\n".join(lines)


def grace_rows(rows):
    """Each fixture with only its Grace pick available.

    A Grace slip must be built from what the site actually published on the
    Grace view, because a slip that quietly uses a different market is a
    different opinion from the one on the page.
    """
    out = []
    for row in rows or []:
        pick = row.get("grace_prediction")
        price = _number(row.get("grace_odds"))
        if not pick or price <= 1.0:
            continue
        copy = dict(row)
        copy["prediction"] = pick
        copy["odds"] = price
        copy["confidence"] = _number(row.get("grace_confidence"))
        copy["markets"] = json.dumps([{
            "tip": pick, "odds": price, "confidence": copy["confidence"]}])
        out.append(copy)
    return out


def build_grace_all(rows, targets=TARGETS, limit=MAX_SLIPS, cap=GRACE_MAX_LEGS):
    """Grace-only slips for every target."""
    return build_all(grace_rows(rows), targets=targets, limit=limit, cap=cap)


def _hits(history, test):
    return sum(1 for match in (history or []) if test(match))


def form_allows(tip, row):
    """Does the fixture's own record support this market?

    A long price is usually long because the thing is unlikely. Ranking purely
    by price produced legs nobody believes -- `Away Over 1.5` on a side that
    never scores twice, `BTTS No` on a match where one team scores every week.
    This is the reality check the price cannot give.

    Unknown history counts as a no: an unguarded long leg is the failure this
    function exists to prevent.
    """
    home = row.get("_home_form") or []
    away = row.get("_away_form") or []
    if not home or not away:
        return tip in ("Under 4.5",)     # the one market that needs no record

    scored_two = lambda m: m["gf"] >= 2
    scored_one = lambda m: m["gf"] >= 1
    blanked = lambda m: m["gf"] == 0
    total = lambda m: m["gf"] + m["ga"]

    if tip == "Home Over 1.5":
        return _hits(home, scored_two) >= 3
    if tip == "Away Over 1.5":
        return _hits(away, scored_two) >= 3
    if tip == "BTTS Yes":
        return _hits(home, scored_one) >= 4 and _hits(away, scored_one) >= 4
    if tip == "BTTS No":
        # A No bet wins if either side fails to score, so it rests on one team
        # blanking. When the other team scores in every game there is only that
        # single route left and the leg is thinner than its price suggests --
        # the Barcelona case.
        if _hits(away, blanked) >= 3 and _hits(home, scored_one) < 6:
            return True
        if _hits(home, blanked) >= 3 and _hits(away, scored_one) < 6:
            return True
        return False
    if tip in ("Under 2.5", "Under 3.5"):
        return _hits(home, lambda m: total(m) <= 3) >= 4 and \
               _hits(away, lambda m: total(m) <= 3) >= 4
    if tip == "Over 1.5":
        return _hits(home, lambda m: total(m) >= 2) >= 4 and \
               _hits(away, lambda m: total(m) >= 2) >= 4
    if tip in ("Over 2.5", "Over 3.5"):
        return _hits(home, lambda m: total(m) >= 3) >= 3 and \
               _hits(away, lambda m: total(m) >= 3) >= 3
    return True


def risky_rows(rows):
    """Fixtures with only their long-priced, believable options available."""
    out = []
    for row in rows or []:
        options = [option for option in options_of(row)
                   if option["confidence"] >= RISK_FLOOR
                   and RISK_MIN_PRICE <= option["odds"] <= RISK_MAX_PRICE
                   and form_allows(option["tip"], row)]
        if not options:
            continue
        copy = dict(row)
        copy["markets"] = json.dumps(options)
        out.append(copy)
    return out


def build_risky(rows, lo=RISK_MIN_ODDS, hi=RISK_MAX_ODDS, limit=3, form=None):
    """High-risk slips: two or three believable matches, total between lo and hi.

    There is no ladder of targets here. The slip is in range or it is not, and
    the ones offered are spread across the range so they are not all the same
    bet at a different price.
    """
    form = form or {}
    prepared = []
    for row in rows or []:
        copy = dict(row)
        copy["_home_form"] = form.get(row.get("home_team"))
        copy["_away_form"] = form.get(row.get("away_team"))
        prepared.append(copy)

    pool = risky_rows(prepared)
    if not pool:
        return []

    middle = (lo * hi) ** 0.5
    out, used = [], set()
    for legs_wanted in (2, 3, 2, 3):
        if len(out) >= limit:
            break
        for target in (lo, middle, hi):
            available = [row for row in pool if row.get("name") not in used]
            attempt = _attempt(available, target, legs_wanted)
            if not attempt or not (lo <= attempt["odds"] <= hi):
                continue
            out.append(attempt)
            used |= {leg["name"] for leg in attempt["legs"]}
            break
    return out[:limit]

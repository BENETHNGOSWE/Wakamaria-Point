"""The slip builder: reach the target with few legs, and multiply, never add."""

import json
import unittest
from pathlib import Path

from wakamaria import slips

ROOT = Path(__file__).resolve().parents[1]

RICH = [
    {"tip": "Under 4.5", "odds": 1.09, "confidence": 0.90},
    {"tip": "Over 1.5", "odds": 1.12, "confidence": 0.88},
    {"tip": "1X", "odds": 1.15, "confidence": 0.86},
    {"tip": "BTTS No", "odds": 1.42, "confidence": 0.70},
    {"tip": "Over 2.5", "odds": 1.78, "confidence": 0.55},
    {"tip": "1", "odds": 2.05, "confidence": 0.48},
    {"tip": "X", "odds": 3.40, "confidence": 0.29},
    {"tip": "2", "odds": 3.80, "confidence": 0.26},
]


def book(name="M", prediction="Under 4.5", odds=1.09, confidence=0.9,
         outcome=None, home_score=None, away_score=None, rich=True):
    row = {"name": name, "league": "Bundesliga", "home_team": f"Home {name}",
           "away_team": f"Away {name}", "prediction": prediction, "odds": odds,
           "confidence": confidence, "kickoff": "2026-11-29 15:00:00",
           "result_confirmed": outcome is not None,
           "outcome": outcome, "home_score": home_score, "away_score": away_score}
    if rich:
        row["markets"] = json.dumps(RICH)
    return row


def day(count=30, **kwargs):
    return [book(name=f"M{i}", **kwargs) for i in range(count)]


class TestLegCount(unittest.TestCase):
    def test_a_slip_is_never_a_single_match(self):
        for target in slips.TARGETS:
            slip = slips.build(day(), target)
            self.assertGreaterEqual(len(slip["legs"]), 2, f"{target} odds used one leg")

    def test_one_to_three_odds_never_use_more_than_four_matches(self):
        """The owner's rule: 'for 1 to 3 odds team max to be 4'."""
        for target in (1.5, 2.0, 3.0):
            for slip in slips.build_many(day(), target):
                self.assertLessEqual(len(slip["legs"]), 4, f"{target} odds used {len(slip['legs'])} matches")

    def test_two_odds_can_be_two_matches(self):
        slip = slips.build(day(), 2.0)
        self.assertEqual(len(slip["legs"]), 2)

    def test_three_odds_can_be_two_matches(self):
        slip = slips.build(day(), 3.0)
        self.assertLessEqual(len(slip["legs"]), 3)

    def test_a_ten_odds_slip_is_not_sixteen_matches(self):
        slip = slips.build(day(), 10.0)
        self.assertLessEqual(len(slip["legs"]), slips.MAX_LEGS[10.0])

    def test_the_slip_lands_close_to_the_target(self):
        for target in slips.TARGETS:
            slip = slips.build(day(), target)
            self.assertGreaterEqual(slip["odds"], target)
            self.assertLess(slip["odds"], target * 1.5, f"{target} slipped to {slip['odds']}")


class TestOddsMultiply(unittest.TestCase):
    def test_the_total_is_the_product_of_the_legs(self):
        """Odds multiply at every bookmaker. Adding them would be a lie."""
        for target in slips.TARGETS:
            for slip in slips.build_many(day(), target):
                product = 1.0
                for leg in slip["legs"]:
                    product *= leg["odds"]
                self.assertAlmostEqual(slip["odds"], round(product, 2), places=2)

    def test_the_total_is_never_the_sum(self):
        for target in slips.TARGETS:
            for slip in slips.build_many(day(), target):
                total = sum(leg["odds"] for leg in slip["legs"])
                self.assertNotAlmostEqual(slip["odds"], round(total, 2), places=2)


class TestChoice(unittest.TestCase):
    def test_a_fixture_appears_once_per_slip(self):
        slip = slips.build(day(), 3.0)
        names = [leg["name"] for leg in slip["legs"]]
        self.assertEqual(len(names), len(set(names)))

    def test_no_two_slips_share_a_fixture(self):
        for group in slips.build_all(day(40)):
            seen = set()
            for slip in group["slips"]:
                names = {leg["name"] for leg in slip["legs"]}
                self.assertFalse(names & seen, f"target {group['target']} repeats a fixture")
                seen |= names

    def test_the_number_of_slips_is_capped(self):
        group = [g for g in slips.build_all(day(60)) if g["target"] == 2.0][0]
        self.assertLessEqual(len(group["slips"]), slips.MAX_SLIPS)

    def test_a_day_without_long_prices_cannot_reach_a_big_target(self):
        plain = [book(name=f"M{i}", rich=False) for i in range(30)]   # every price 1.09
        self.assertIsNone(slips.build(plain, 3.0))
        self.assertIsNone(slips.build(plain, 10.0))

    def test_fixtures_without_a_market_book_cannot_make_a_short_slip(self):
        """Every plain pick is priced ~1.09, so four of them reach only 1.41.
        Under the four-match rule that day simply cannot build a 1.5 slip."""
        plain = [book(name=f"M{i}", rich=False) for i in range(20)]
        self.assertIsNone(slips.build(plain, 1.5))
        self.assertEqual(slips.build_all(plain), [])

    def test_an_empty_day_returns_nothing(self):
        self.assertIsNone(slips.build([], 2.0))
        self.assertEqual(slips.build_all([]), [])


class TestOptions(unittest.TestCase):
    def test_the_whole_market_book_is_read(self):
        options = slips.options_of(book())
        self.assertGreater(len(options), 5)

    def test_the_published_pick_is_the_fallback(self):
        options = slips.options_of(book(rich=False))
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0]["tip"], "Under 4.5")

    def test_a_broken_market_book_falls_back(self):
        row = book()
        row["markets"] = "{not json"
        self.assertEqual(len(slips.options_of(row)), 1)

    def test_an_option_without_a_price_is_dropped(self):
        row = book()
        row["markets"] = json.dumps([{"tip": "X", "odds": 0}, {"tip": "1X", "odds": 1.5}])
        self.assertEqual([o["tip"] for o in slips.options_of(row)], ["1X"])


class TestLegShape(unittest.TestCase):
    """The API copies legs by key; a Frappe row supports both, a plain dict
    only supports by-key access, and dict(row) makes a plain dict."""

    def test_a_leg_carries_every_field_the_page_needs(self):
        leg = slips.build(day(6), 2.0)["legs"][0]
        for key in ("name", "league", "home_team", "away_team", "kickoff", "prediction", "odds"):
            self.assertIn(key, leg)

    def test_legs_are_plain_dicts_so_by_key_access_is_the_only_safe_one(self):
        leg = slips.build(day(6), 2.0)["legs"][0]
        self.assertIs(type(leg), dict)
        self.assertFalse(hasattr(leg, "name"))


class TestReview(unittest.TestCase):
    def test_published_mode_uses_one_option_per_fixture(self):
        row = book()
        self.assertEqual(len(slips.options_of(slips.published_only(row))), 1)

    def test_the_review_reports_every_target_in_both_modes(self):
        report = slips.review(day(20), cap=12)
        self.assertEqual(len(report), 2 * len(slips.TARGETS))
        self.assertEqual({r["mode"] for r in report}, {"published", "market"})

    def test_the_review_counts_wins_and_losses(self):
        # single-pick rows, so every leg is the pick that won 1-0
        good = [book(name=f"M{i}", rich=False, home_score=1, away_score=0, outcome="Win")
                for i in range(10)]
        report = slips.review(good, limit=5, cap=12)
        wins = sum(r["wins"] for r in report)
        losses = sum(r["losses"] for r in report)
        self.assertGreater(wins, 0)
        self.assertEqual(losses, 0)

    def test_an_open_slip_is_counted_as_open(self):
        rows = [book(name=f"M{i}", outcome=None) for i in range(10)]
        report = slips.review(rows, limit=2, cap=12)
        self.assertTrue(any(r["pending"] for r in report))

    def test_published_picks_need_longer_slips_than_the_market_book(self):
        rows = day(20)
        report = {(r["target"], r["mode"]): r for r in slips.review(rows, cap=12)}
        published = report[(2.0, "published")]["legs"]
        market = report[(2.0, "market")]["legs"]
        self.assertTrue(published and market)
        self.assertGreater(min(published), max(market))

    def test_the_market_slips_keep_the_four_match_rule_when_the_cap_is_lifted(self):
        """The lifted cap is for the published picks only. Applying it to the
        market book rebuilt slips the site never showed, and reported them as
        losses the site never had."""
        # 3.0 is no longer a published target; the review is asked for it by name.
        report = {(r["target"], r["mode"]): r
                  for r in slips.review(day(30), targets=(1.5, 2.0, 3.0), cap=20)}
        for target in (1.5, 2.0, 3.0):
            legs = report[(target, "market")]["legs"]
            self.assertTrue(legs, f"no market slips at {target}")
            self.assertLessEqual(max(legs), 4, f"market slip at {target} had {legs} legs")

    def test_published_slips_may_exceed_four_legs(self):
        report = {(r["target"], r["mode"]): r
                  for r in slips.review(day(30), targets=(1.5, 2.0, 3.0), cap=20)}
        self.assertGreater(max(report[(3.0, "published")]["legs"]), 4)

    def test_the_text_table_lists_every_row(self):
        text = slips.review_text(slips.review(day(10), cap=8))
        self.assertEqual(len(text.splitlines()), 1 + 2 * len(slips.TARGETS))


class TestSwapReview(unittest.TestCase):
    def test_the_same_matches_are_kept(self):
        rows = day(20)
        original = slips.build_many(rows, 2.0)
        swapped = slips.swap_review(rows, targets=(2.0,))[0]["slips"]
        self.assertEqual(len(original), len(swapped))
        for before, after in zip(original, swapped):
            self.assertEqual(len(before["legs"]), len(after["legs"]))
            for leg, entry in zip(before["legs"], after["legs"]):
                self.assertEqual(entry["fixture"], f"{leg['home_team']} v {leg['away_team']}")
                self.assertEqual(entry["slip_pick"], leg["prediction"])

    def test_a_swap_records_the_published_pick_and_its_result(self):
        rows = [book(name=f"M{i}", home_score=1, away_score=0, outcome="Win") for i in range(8)]
        entry = slips.swap_review(rows, targets=(2.0,))[0]["slips"][0]
        leg = entry["legs"][0]
        self.assertEqual(leg["published"], "Under 4.5")
        self.assertEqual(leg["published_result"], "Win")

    def test_a_slip_wins_only_if_every_published_pick_wins(self):
        good = [book(name=f"M{i}", home_score=1, away_score=0, outcome="Win") for i in range(8)]
        self.assertTrue(all(s["won"] for s in slips.swap_review(good, targets=(2.0,))[0]["slips"]))

        mixed = [book(name=f"M{i}", home_score=5 if i == 0 else 1, away_score=0,
                      outcome="Win" if i else "Lose") for i in range(8)]
        results = slips.swap_review(mixed, targets=(2.0,))[0]["slips"]
        self.assertTrue(any(s["won"] is False for s in results))

    def test_the_text_lists_a_line_per_target_and_per_slip(self):
        text = slips.swap_text(slips.swap_review(day(20), targets=(1.5, 2.0)))
        self.assertIn("1.5 odds:", text)
        self.assertIn("2.0 odds:", text)


class TestSettlement(unittest.TestCase):
    def test_a_leg_is_settled_from_the_score_not_the_stored_pick(self):
        """A slip leg can be a different market from the published pick."""
        leg = book(prediction="Over 2.5", home_score=3, away_score=1)
        leg["result_confirmed"] = True
        self.assertEqual(slips.outcome_of(leg), "Win")

    def test_an_unplayed_leg_is_pending(self):
        leg = book(outcome=None)
        self.assertIsNone(slips.outcome_of(leg))

    def test_a_slip_with_a_lost_leg_is_lost(self):
        slip = {"legs": [book(name="A", home_score=1, away_score=0, outcome="Win"),
                         book(name="B", prediction="Over 2.5", home_score=0, away_score=0, outcome="Lose")]}
        self.assertFalse(slips.settled(slip))

    def test_a_slip_wins_only_when_every_leg_wins(self):
        slip = {"legs": [book(name="A", home_score=1, away_score=0, outcome="Win"),
                         book(name="B", home_score=1, away_score=0, outcome="Win")]}
        self.assertTrue(slips.settled(slip))

    def test_an_unsettled_leg_leaves_the_slip_pending(self):
        slip = {"legs": [book(name="A", home_score=1, away_score=0, outcome="Win"),
                         book(name="B", outcome=None)]}
        self.assertIsNone(slips.settled(slip))


if __name__ == "__main__":
    unittest.main()


class TestGraceSlips(unittest.TestCase):
    def rows(self):
        out = []
        for i in range(8):
            row = book(name=f"G{i}", home_score=1, away_score=0, outcome="Win")
            row["grace_prediction"] = "1X"
            row["grace_odds"] = 1.30
            row["grace_confidence"] = 0.82
            out.append(row)
        return out

    def test_a_grace_leg_is_the_published_grace_pick(self):
        group = slips.build_grace_all(self.rows(), targets=(2.0,))[0]
        for slip in group["slips"]:
            for leg in slip["legs"]:
                self.assertEqual(leg["prediction"], "1X")
                self.assertEqual(leg["odds"], 1.30)

    def test_grace_legs_are_chained_until_the_target_is_met(self):
        group = slips.build_grace_all(self.rows(), targets=(2.0,))[0]
        first = group["slips"][0]
        # 1.30 x 1.30 = 1.69 is short of 2, so a third leg is needed.
        self.assertEqual(len(first["legs"]), 3)
        self.assertGreaterEqual(first["odds"], 2.0)

    def test_a_fixture_without_a_grace_pick_is_not_used(self):
        rows = self.rows()
        rows[0]["grace_prediction"] = None
        for group in slips.build_grace_all(rows, targets=(1.5,)):
            for slip in group["slips"]:
                self.assertNotIn("G0", [leg["name"] for leg in slip["legs"]])


class TestHighRiskSlips(unittest.TestCase):
    def rows(self):
        out = []
        for i in range(8):
            out.append({
                "name": f"R{i}", "league": "E0", "home_team": f"H{i}", "away_team": f"A{i}",
                "kickoff": "2026-11-29 15:00:00", "prediction": "Under 4.5", "odds": 1.12,
                "confidence": 0.87, "result_confirmed": 1, "home_score": 1, "away_score": 0,
                "outcome": "Win",
                "markets": json.dumps([
                    {"tip": "Under 4.5", "odds": 1.12, "confidence": 0.87},
                    {"tip": "Away Over 1.5", "odds": 2.75, "confidence": 0.45},
                    {"tip": "BTTS Yes", "odds": 1.95, "confidence": 0.55},
                ]),
            })
        return out

    def form(self, rows, home_two_in=6, away_two_in=3):
        out = {}
        for row in rows:
            out[row["home_team"]] = [{"gf": 2 if i < home_two_in else 0, "ga": 1} for i in range(6)]
            out[row["away_team"]] = [{"gf": 2 if i < away_two_in else 0, "ga": 1} for i in range(6)]
        return out

    def test_risk_legs_are_long_prices_only(self):
        rows = self.rows()
        for slip in slips.build_risky(rows, form=self.form(rows)):
            for leg in slip["legs"]:
                    self.assertGreaterEqual(leg["odds"], slips.RISK_MIN_PRICE)
                    self.assertLessEqual(leg["odds"], slips.RISK_MAX_PRICE)

    def test_a_risk_slip_is_two_or_three_matches_between_five_and_twenty_five(self):
        """The owner: not 5, 7, 9, 20 as targets -- any total from 5 to 25."""
        rows = self.rows()
        built = slips.build_risky(rows, form=self.form(rows))
        self.assertTrue(built)
        for slip in built:
            self.assertIn(len(slip["legs"]), (2, 3))
            self.assertGreaterEqual(slip["odds"], slips.RISK_MIN_ODDS)
            self.assertLessEqual(slip["odds"], slips.RISK_MAX_ODDS)

    def test_the_slips_spread_across_the_range_instead_of_repeating_one_shape(self):
        rows = self.rows()
        built = slips.build_risky(rows, form=self.form(rows))
        self.assertGreater(len({slip["odds"] for slip in built}), 1)

    def test_a_safe_leg_never_reaches_the_risk_block(self):
        rows = self.rows()
        for row in rows:
            row["markets"] = json.dumps([{"tip": "Under 4.5", "odds": 1.12, "confidence": 0.87}])
        self.assertEqual(slips.build_risky(rows, form=self.form(rows)), [])

    def test_a_side_that_never_scores_twice_is_never_used_for_away_over_one_five(self):
        """The Leeds leg: Away Over 1.5 on a team that has not scored twice."""
        rows = self.rows()
        form = self.form(rows, away_two_in=0)
        row = dict(rows[0], _home_form=form[rows[0]["home_team"]],
                   _away_form=form[rows[0]["away_team"]])
        self.assertFalse(slips.form_allows("Away Over 1.5", row))
        for slip in slips.build_risky(rows, form=form):
            self.assertNotIn("Away Over 1.5", [leg["prediction"] for leg in slip["legs"]])

    def test_btts_no_is_refused_when_one_side_scores_every_week(self):
        """The Barcelona leg: BTTS No against a team that always scores."""
        row = {"home_team": "A", "away_team": "B",
               "_home_form": [{"gf": 3, "ga": 1}] * 6,     # scores every game
               "_away_form": [{"gf": 0, "ga": 2}] * 3 + [{"gf": 1, "ga": 1}] * 3}
        self.assertFalse(slips.form_allows("BTTS No", row))

    def test_an_unknown_record_is_not_enough_for_a_long_leg(self):
        self.assertFalse(slips.form_allows("Away Over 1.5", {}))
        self.assertTrue(slips.form_allows("Under 4.5", {}))

    def test_a_leg_the_model_thinks_is_a_one_in_three_shot_is_refused(self):
        rows = self.rows()
        for row in rows:
            row["markets"] = json.dumps([{"tip": "Away Over 1.5", "odds": 3.05, "confidence": 0.33}])
        self.assertEqual(slips.build_risky(rows, form=self.form(rows)), [])

    def test_five_and_ten_are_no_longer_slip_targets(self):
        self.assertNotIn(5.0, slips.TARGETS)
        self.assertNotIn(10.0, slips.TARGETS)


class TestSlipEndpoint(unittest.TestCase):
    def test_slips_is_whitelisted(self):
        """A missing decorator returns no `message`, and the page shows
        "0 matches" instead of an error. That happened once; pin it."""
        source = (ROOT / "wakamaria" / "api.py").read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(source):
            if line.startswith("def slips("):
                context = "\n".join(source[max(0, index - 3):index])
                self.assertIn("@frappe.whitelist", context)
                return
        self.fail("api.slips not found")

"""The slip builder: reach the target with few legs, and multiply, never add."""

import json
import unittest

from wakamaria import slips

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

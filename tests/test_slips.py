"""The slip builder: reach the target, use as few legs as possible."""

import unittest

from wakamaria import slips


def row(prediction, odds, confidence=0.9, name="M", outcome=None):
    return {"name": name, "prediction": prediction, "odds": odds,
            "confidence": confidence, "kickoff": "2026-11-29 15:00:00",
            "outcome": outcome, "home_score": None, "away_score": None}


class TestBuild(unittest.TestCase):
    def test_a_single_leg_reaches_a_low_target(self):
        slip = slips.build([row("Over 1.5", 1.60)], 1.5)
        self.assertEqual(len(slip["legs"]), 1)
        self.assertFalse(slip["short"])

    def test_it_adds_legs_until_the_target_is_met(self):
        rows = [row("A", 1.10, 0.95), row("B", 1.10, 0.90),
                row("C", 1.10, 0.85), row("D", 1.10, 0.80)]
        slip = slips.build(rows, 1.4)          # 1.10 -> 1.21 -> 1.331 -> 1.464
        self.assertEqual(len(slip["legs"]), 4)
        self.assertGreaterEqual(slip["odds"], 1.4)
        self.assertFalse(slip["short"])

    def test_a_day_that_cannot_reach_the_target_is_flagged(self):
        rows = [row("A", 1.10, 0.95), row("B", 1.10, 0.90)]   # max 1.21
        slip = slips.build(rows, 1.5)
        self.assertTrue(slip["short"])

    def test_it_stops_at_the_fewest_legs(self):
        rows = [row("A", 2.00, 0.60), row("B", 1.10, 0.99), row("C", 1.10, 0.98)]
        # The most likely leg is 1.10, but two of them still fall short of 2.0
        # while the 2.00 leg gets there alone. Fewest legs wins.
        slip = slips.build(rows, 2.0)
        self.assertEqual(len(slip["legs"]), 1)

    def test_the_most_likely_fixtures_are_taken_first(self):
        rows = [row("A", 1.10, 0.50, "low"), row("B", 1.10, 0.99, "high")]
        slip = slips.build(rows, 1.15)
        self.assertEqual(slip["legs"][0]["name"], "high")

    def test_a_fixture_cannot_appear_twice(self):
        rows = [row("A", 1.10, 0.9, "x")]
        slip = slips.build(rows, 1.15)
        self.assertTrue(slip["short"])
        self.assertEqual(len(slip["legs"]), 1)

    def test_an_unreachable_target_is_flagged_not_faked(self):
        slip = slips.build([row("A", 1.10, 0.9)], 10.0)
        self.assertTrue(slip["short"])
        self.assertLess(slip["odds"], 10.0)

    def test_rows_without_a_price_are_ignored(self):
        rows = [row("A", 0), row("B", None), row("C", 1.10, 0.9)]
        slip = slips.build(rows, 1.05)
        self.assertEqual([leg["prediction"] for leg in slip["legs"]], ["C"])

    def test_rows_without_a_prediction_are_ignored(self):
        rows = [{"odds": 5.0, "confidence": 0.9, "name": "no pick"}, row("A", 1.10, 0.9)]
        self.assertEqual(len(slips.eligible(rows)), 1)

    def test_an_empty_day_returns_nothing(self):
        self.assertIsNone(slips.build([], 2.0))
        self.assertEqual(slips.build_all([]), [])

    def test_every_target_is_offered_when_the_day_is_big_enough(self):
        rows = [row(f"P{i}", 1.10, 0.9 - i * 0.01, f"M{i}") for i in range(40)]
        groups = slips.build_all(rows)
        self.assertEqual([g["target"] for g in groups], list(slips.TARGETS))
        for group in groups:
            for slip in group["slips"]:
                self.assertGreaterEqual(slip["odds"], slip["target"])

    def test_a_busy_day_offers_several_slips_for_the_same_target(self):
        rows = [row(f"P{i}", 1.10, 0.9, f"M{i}") for i in range(30)]
        group = [g for g in slips.build_all(rows) if g["target"] == 2.0][0]
        self.assertGreater(len(group["slips"]), 1, "one slip per target is not enough")

    def test_slips_for_one_target_never_share_a_fixture(self):
        """Two slips that repeat a leg are the same bet twice."""
        rows = [row(f"P{i}", 1.10, 0.9, f"M{i}") for i in range(30)]
        for group in slips.build_all(rows):
            seen = set()
            for slip in group["slips"]:
                names = {leg["name"] for leg in slip["legs"]}
                self.assertFalse(names & seen, f"target {group['target']} repeats a fixture")
                seen |= names

    def test_the_number_of_slips_is_capped(self):
        rows = [row(f"P{i}", 1.10, 0.9, f"M{i}") for i in range(60)]
        group = [g for g in slips.build_all(rows) if g["target"] == 1.5][0]
        self.assertLessEqual(len(group["slips"]), slips.MAX_SLIPS)

    def test_a_big_target_gets_fewer_slips_than_a_small_one(self):
        rows = [row(f"P{i}", 1.10, 0.9, f"M{i}") for i in range(30)]
        groups = {g["target"]: g["slips"] for g in slips.build_all(rows)}
        self.assertGreater(len(groups[1.5]), len(groups[10.0]))

    def test_a_short_day_skips_the_targets_it_cannot_reach(self):
        rows = [row(f"P{i}", 1.10, 0.9, f"M{i}") for i in range(3)]   # max 1.331
        self.assertEqual(slips.build_all(rows), [])


class TestSettlement(unittest.TestCase):
    def test_a_slip_with_a_lost_leg_is_lost(self):
        slip = {"legs": [row("A", 1.1, outcome="Win"), row("B", 1.1, outcome="Lose")]}
        self.assertFalse(slips.settled(slip))

    def test_a_slip_wins_only_when_every_leg_wins(self):
        slip = {"legs": [row("A", 1.1, outcome="Win"), row("B", 1.1, outcome="Win")]}
        self.assertTrue(slips.settled(slip))

    def test_an_unsettled_leg_leaves_the_slip_pending(self):
        slip = {"legs": [row("A", 1.1, outcome="Win"), row("B", 1.1, outcome=None)]}
        self.assertIsNone(slips.settled(slip))


if __name__ == "__main__":
    unittest.main()

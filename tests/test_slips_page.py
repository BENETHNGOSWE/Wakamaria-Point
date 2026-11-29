"""Guards the slips page and its endpoint wiring."""

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class TestSlipsPage(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / "wakamaria" / "www" / "slips.html").read_text(encoding="utf-8")

    def test_the_page_exists_and_calls_the_endpoint(self):
        self.assertIn("wakamaria.api.slips", self.html)

    def test_all_six_targets_are_offered(self):
        for target in ("1.5", "2", "3", "4", "5", "10"):
            self.assertIn(f"{target}", self.html)
        self.assertIn("TARGETS = [1.5, 2, 3, 4, 5, 10]", self.html)

    def test_the_three_days_are_present(self):
        for day in ("Yesterday", "Today", "Tomorrow"):
            self.assertIn(day, self.html)

    def test_several_slips_can_be_shown_per_target(self):
        self.assertIn("groups", self.html)
        self.assertIn("Slip", self.html)

    def test_no_win_chance_is_shown(self):
        """The owner asked for odds only on the slip, no probability figure."""
        lowered = self.html.lower()
        self.assertNotIn("win chance", lowered)
        self.assertNotIn("probability", lowered)
        self.assertNotIn("chance", lowered)

    def test_the_other_pages_link_to_slips(self):
        main = (ROOT / "wakamaria" / "www" / "wakamaria.html").read_text(encoding="utf-8")
        self.assertIn('href="/slips"', main)


if __name__ == "__main__":
    unittest.main()

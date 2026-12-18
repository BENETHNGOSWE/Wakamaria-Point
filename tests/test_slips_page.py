"""The slips view lives inside the predictions page, not on a page of its own."""

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class TestSlipsView(unittest.TestCase):
    def setUp(self):
        self.page = (ROOT / "wakamaria" / "www" / "wakamaria.html").read_text(encoding="utf-8")
        self.js = (ROOT / "wakamaria" / "public" / "js" / "website.js").read_text(encoding="utf-8")

    def test_there_is_no_separate_slips_page(self):
        self.assertFalse((ROOT / "wakamaria" / "www" / "slips.html").exists())

    def test_slips_is_a_nav_item_beside_predictions_and_results(self):
        self.assertIn('id="slips-link"', self.page)
        self.assertNotIn('href="/slips"', self.page)  # nothing links out to a separate page

    def test_slips_renders_inside_the_predictions_shell(self):
        self.assertIn('id="slips-view"', self.page)
        self.assertIn('id="predictions-view"', self.page)
        self.assertIn('setView', self.js)

    def test_the_heading_becomes_football_slip(self):
        self.assertIn("Football slip", self.js)
        self.assertIn('id="section-title"', self.page)

    def test_the_page_compiles_as_a_jinja_template(self):
        """Frappe renders www pages through Jinja. A CSS rule such as
        "@media(...){#slips-view" opens a Jinja comment and breaks the page."""
        import jinja2
        for path in sorted((ROOT / "wakamaria" / "www").glob("*.html")):
            source = path.read_text(encoding="utf-8")
            try:
                jinja2.Environment().parse(source)
            except jinja2.TemplateSyntaxError as exc:
                self.fail(f"{path.name} does not compile: {exc}")

    def test_no_jinja_comment_or_expression_tokens_in_css(self):
        for token in ("{#", "{{", "{%"):
            self.assertNotIn(token, self.page, f"{token} in the page will be read by Jinja")

    def test_the_sidebar_stays_on_every_view(self):
        """The owner: "sidebar must remain to all pages"."""
        self.assertNotIn("slips-mode", self.page)
        self.assertNotIn("slips-mode", self.js)

    def test_the_grace_targets_are_offered_and_five_and_ten_are_gone(self):
        """The owner removed 5 and 10, then 3 and 4: a slip above 2 odds loses
        more often than it wins, however good the model is."""
        self.assertIn("SLIP_TARGETS=[1.5,2]", self.js)
        self.assertNotIn("SLIP_TARGETS=[1.5,2,3,4]", self.js)
        self.assertNotIn("SLIP_TARGETS=[1.5,2,3,4,5,10]", self.js)
        from wakamaria import slips
        self.assertEqual(slips.TARGETS, (1.5, 2.0))

    def test_the_high_risk_block_is_a_separate_choice(self):
        self.assertIn("High risk", self.js)
        self.assertIn("RISK_KEY", self.js)
        # The owner asked for the explanatory line to be removed from the page.
        self.assertNotIn("meant to lose more often", self.js)

    def test_the_three_days_are_present(self):
        for day in ("Yesterday", "Today", "Tomorrow"):
            self.assertIn(day, self.js)

    def test_several_slips_can_be_shown_per_target(self):
        self.assertIn("slipCard(slip,i,group.slips.length)", self.js)

    def test_a_failed_load_says_so_instead_of_looking_empty(self):
        self.assertIn("data.failed", self.js)
        self.assertIn("Could not load slips", self.js)

    def test_no_win_chance_is_shown(self):
        """The owner asked for odds only on a slip, no probability figure."""
        lowered = self.js.lower()
        for word in ("win chance", "probability", "chance"):
            self.assertNotIn(word, lowered)


if __name__ == "__main__":
    unittest.main()

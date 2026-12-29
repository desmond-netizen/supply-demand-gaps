import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gapfinder as g

CITY = {"city": "Testville", "state": "OH", "lat": 40.0, "lon": -83.0, "people_20mi": 200_000}
TRADE = {"trade": "well drilling", "us_companies_per_100k_people": 2.0}


def answers(**kw):
    return {"people_20mi": "200000", "real_companies": "3", "lead_sites": "0",
            "nearby_trade_does_it": "no", "company_to_call": "yes", **kw}


class Gaps(unittest.TestCase):
    def test_counts_only_companies_within_20_miles(self):
        near, far = ("Near", 40.1, -83.0), ("Far", 40.0, -82.0)
        row = g.find_gaps([CITY], [TRADE], {}, {"well drilling": [near, far]})[0]
        self.assertEqual((row["listed_companies"], row["normal_for_this_size"]), (1, 4.0))

    def test_well_served_market_is_left_out(self):
        many = [(f"Co {i}", 40.0, -83.0) for i in range(3)]
        self.assertEqual(g.find_gaps([CITY], [TRADE], {}, {"well drilling": many}), [])

    def test_search_estimate_uses_population_share(self):
        row = g.find_gaps([CITY], [TRADE], {"well drilling": 34_180}, {"well drilling": []})[0]
        self.assertEqual(row["est_searches_month"], 20)

    def test_formula_like_names_are_made_safe(self):
        gaps = g.find_gaps([CITY], [TRADE], {}, {"well drilling": [("=cmd()", 40.0, -83.0)]})
        self.assertTrue(g.shortlist(gaps, 5, 3)[0]["names_listed"].startswith("'="))


class Verdicts(unittest.TestCase):
    def test_rules(self):
        for change, want in [
            ({}, "keep"), ({"real_companies": "5"}, "keep"), ({"real_companies": "6"}, "reject"),
            ({"people_20mi": "500000", "real_companies": "9"}, "keep"),
            ({"people_20mi": "500000", "real_companies": "10"}, "reject"),
            ({"people_20mi": "2000000", "real_companies": "14"}, "keep"),
            ({"people_20mi": "2000000", "real_companies": "15"}, "reject"),
            ({"lead_sites": "1"}, "keep"), ({"lead_sites": "2"}, "reject"),
            ({"nearby_trade_does_it": "Yes"}, "reject"), ({"company_to_call": "no"}, "reject"),
            ({"real_companies": ""}, "not checked"), ({"real_companies": "a few"}, "not checked"),
            ({"company_to_call": "maybe"}, "not checked")]:
            with self.subTest(change):
                self.assertEqual(g.verdict(answers(**change))[0], want)


if __name__ == "__main__":
    unittest.main()

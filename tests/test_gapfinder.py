import argparse
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gapfinder as g

CITY = {"city": "Testville", "state": "OH", "lat": 40.0, "lon": -83.0, "people_20mi": 200_000}
TRADE = {"trade": "well drilling", "times_checked": 10, "times_real": 3}
WEAK = {"trade": "chimney sweep", "times_checked": 24, "times_real": 0}


def firms(n, lat=40.0, lon=-83.0):
    return [(f"id{i}", f"Co {i}", lat, lon) for i in range(n)]


def answers(**kw):
    return {"people_20mi": "200000", "real_companies": "3", "lead_sites": "0",
            "nearby_trade_does_it": "no", "company_to_call": "yes", **kw}


class Gaps(unittest.TestCase):
    def test_counts_companies_within_30_miles_once_each(self):
        listed = [("a", "Near", 40.4, -83.0), ("a", "Near, second branch", 40.1, -83.0), ("b", "Far", 40.0, -82.4)]
        row = g.find_gaps([CITY], [TRADE], {}, {"well drilling": listed})[0]
        self.assertEqual(row["listed_30mi"], 1)

    def test_crowded_market_is_left_out(self):
        self.assertEqual(len(g.find_gaps([CITY], [TRADE], {}, {"well drilling": firms(8)})), 1)
        self.assertEqual(g.find_gaps([CITY], [TRADE], {}, {"well drilling": firms(9)}), [])

    def test_proven_trades_and_one_to_three_listed_come_first(self):
        self.assertGreater(g.score(TRADE, 2), g.score(TRADE, 0))
        self.assertEqual(g.score(TRADE, 0), g.score(TRADE, 6))
        rows = g.find_gaps([CITY], [WEAK, TRADE], {}, {"well drilling": firms(6), "chimney sweep": firms(1)})
        self.assertEqual([r["trade"] for r in rows], ["well drilling", "chimney sweep"])

    def test_searches_never_lift_a_weak_trade_but_tiny_ones_sink(self):
        both = {"well drilling": firms(2), "chimney sweep": firms(2)}
        busy = g.find_gaps([CITY], [TRADE, WEAK], {"well drilling": 50_000, "chimney sweep": 900_000}, both)
        self.assertEqual((busy[0]["trade"], busy[0]["est_searches_month"]), ("well drilling", 29))
        tiny = g.find_gaps([CITY], [TRADE, WEAK], {"well drilling": 500, "chimney sweep": 900_000}, both)
        self.assertEqual((tiny[0]["trade"], bool(tiny[1]["note"])), ("chimney sweep", True))

    def test_similar_trades_share_one_slot_per_town(self):
        a, b = {**TRADE, "family": "wells"}, {**TRADE, "trade": "water well service", "family": "wells"}
        gaps = g.find_gaps([CITY], [a, b], {}, {"well drilling": [], "water well service": []})
        self.assertEqual(len(g.shortlist(gaps, 5, 3)), 1)

    def test_one_trade_does_not_fill_the_top(self):
        towns = [{**CITY, "city": f"Town {i}"} for i in range(3)]
        gaps = g.find_gaps(towns, [TRADE, {**TRADE, "trade": "pond cleaning", "times_real": 2}], {},
                           {"well drilling": [], "pond cleaning": []})
        self.assertEqual({r["trade"] for r in g.shortlist(gaps, 2, 3)}, {"well drilling", "pond cleaning"})
        self.assertEqual(len(g.shortlist(gaps, 99, 2)), 4)

    def test_formula_like_names_are_made_safe(self):
        gaps = g.find_gaps([CITY], [TRADE], {}, {"well drilling": [("a", "=cmd()", 40.0, -83.0)]})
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


class Grade(unittest.TestCase):
    def test_keeps_columns_the_user_added(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.csv"
            row = {"trade": "t", "city": "c", "state": "OH", **answers(), "my_notes": "called"}
            g.write_csv(path, [row], list(row))
            with contextlib.redirect_stdout(io.StringIO()):
                g.grade(argparse.Namespace(file=str(path)))
            after = g.read_csv(path)[0]
        self.assertEqual((after["my_notes"], after["verdict"]), ("called", "keep"))


if __name__ == "__main__":
    unittest.main()

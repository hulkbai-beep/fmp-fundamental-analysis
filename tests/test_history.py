"""
Offline tests of scripts/history.py: the last quarters beside what analysts expected, the next report's date and the
long record. No API key needed:

    python -m unittest discover -s tests

Every case is a handful of periods with round figures, so the expected values are worked out by hand; that analyze.py
hands in the right periods is checked on the synthetic companies in test_facts.py and test_cli.py.
"""
from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import history as H  # noqa: E402

ENDS = ("03-31", "06-30", "09-30", "12-31")


def period(date, label="", revenue=100.0, om=0.20, gm=0.50, **more):
    """A period as analyze.py reads one: 10% of the revenue is net income, 8% free cash flow."""
    return dict({"date": date, "label": label or date, "currency": "USD", "revenue": revenue, "gross_margin": gm,
                 "operating_income": revenue * om, "operating_margin": om, "net_income": revenue * 0.10,
                 "fcf": revenue * 0.08, "eps": revenue * 0.01, "shares": 10.0}, **more)


def quarters(revenues, first_year=2023, **more):
    """Calendar quarters from Q1 of first_year on, one for each revenue."""
    return [period(f"{first_year + i // 4}-{ENDS[i % 4]}", f"Q{i % 4 + 1} FY{first_year + i // 4}", r, **more)
            for i, r in enumerate(revenues)]


def year(fy, revenue, **more):
    return period(f"{fy}-12-31", f"FY{fy}", revenue, **more)


def report(date, eps=None, expected=None, revenue=None, revenue_expected=None):
    """A row of FMP's earnings calendar."""
    return {"date": date, "epsActual": eps, "epsEstimated": expected, "revenueActual": revenue,
            "revenueEstimated": revenue_expected}


class Quarters(unittest.TestCase):
    def test_the_last_eight_with_their_growth_on_the_year_before(self):
        q = H.quarters(quarters([100, 100, 100, 100, 110, 120, 90, 100, 121, 0]), "quarters", [], [])
        self.assertEqual((q["status"], q["basis"], len(q["rows"])), ("ok", "quarters", 8))
        self.assertEqual([r["label"] for r in q["rows"]][0::7], ["Q3 FY2023", "Q2 FY2025"])
        yoy = [r["revenue_yoy"] for r in q["rows"]]
        self.assertEqual(yoy[:2], [None, None])         # no quarter a year before them
        for got, want in zip(yoy[2:], [0.10, 0.20, -0.10, 0.0, 0.10, -1.0]):
            self.assertAlmostEqual(got, want)

    def test_what_the_company_announced_is_the_report_after_the_quarter(self):
        rows = quarters([100, 100, 100])
        calendar = [report("2023-04-03", 9.9, 9.9),                                  # three days after the end: not it
                    report("2023-04-25", 1.10, 1.00, 101.0, 100.0),
                    report("2023-07-20", 1.20, 1.25), report("2023-08-20", 1.30, 1.25),    # two reports: which one?
                    report("2024-01-04", 1.40, 1.30)]                                # 96 days after the end: too late
        q = H.quarters(rows, "quarters", [], calendar)["rows"]
        self.assertEqual([r["report_date"] for r in q], ["2023-04-25", None, None])
        self.assertEqual([q[0][k] for k in ("eps_announced", "eps_estimate", "revenue_announced", "revenue_estimate")],
                         [1.10, 1.00, 101.0, 100.0])
        self.assertEqual([r["eps_announced"] for r in q[1:]], [None, None])
        self.assertEqual([r["report_date"] for r in H.quarters(rows, "quarters", [], None)["rows"]], [None] * 3)

    def test_quarters_that_add_up_to_another_figure_than_the_year(self):
        """Honeywell: the annual statement was restated for a business spun off, the quarters were not."""
        rows = quarters([100] * 4 + [110] * 4 + [60])
        years = [year(2023, 400), year(2024, 400)]       # 440 in the quarters of 2024, 10% more
        q = H.quarters(rows, "quarters", years, [])
        self.assertEqual([(g["fy"], g["field"], g["periods"], g["annual"]) for g in q["sum_gaps"] if g["field"] ==
                          "revenue"], [("FY2024", "revenue", 440.0, 400.0)])
        self.assertEqual([r["revenue_yoy"] for r in q["rows"]], [None] * 8)   # each side of a comparison is unclear
        self.assertNotIn("ends", q["sum_gaps"][0])
        # 2% off is rounding or a late adjustment
        near = H.quarters(quarters([100] * 4 + [101.9] * 4), "quarters", [year(2023, 400), year(2024, 400)], [])
        self.assertEqual(near["sum_gaps"], [])
        self.assertAlmostEqual(near["rows"][-1]["revenue_yoy"], 0.019)

    def test_a_profit_that_does_not_add_up(self):
        """More than 10% of the figure and more than 1% of the year's revenue."""
        rows = quarters([100] * 4)                       # operating income 20 each, net income 10, FCF 8

        def fields(**annual):
            return [g["field"] for g in H.quarters(rows, "quarters", [year(2023, 400, **annual)], [])["sum_gaps"]]
        self.assertEqual(fields(), [])
        self.assertEqual(fields(operating_income=73.0), [])                  # 80 against 73: 9.6%
        self.assertEqual(fields(operating_income=72.0), ["operating_income"])    # 11%, and 2% of the revenue
        self.assertEqual(fields(net_income=37.0, fcf=20.0), ["fcf"])         # 40 against 37 is 8%, 32 against 20 is 60%
        small = quarters([100] * 4, net_income=0.5)                          # 2 against 1: half a percent of revenue
        self.assertEqual(H.quarters(small, "quarters", [year(2023, 400, net_income=1.0)], [])["sum_gaps"], [])
        # half-years: two of them, not four
        halves = [period("2023-06-30", "H1 FY2023", 200), period("2023-12-31", "H2 FY2023", 260)]
        self.assertEqual([(g["periods"], g["annual"]) for g in
                          H.quarters(halves, "half_years", [year(2023, 400)], [])["sum_gaps"] if g["field"] ==
                          "revenue"], [(460.0, 400.0)])
        # a year of which a quarter is missing is not compared, nor one that ended before the quarters
        self.assertEqual(H.quarters(rows[1:], "quarters", [year(2023, 400), year(2020, 1)], [])["sum_gaps"], [])

    def test_a_gross_margin_that_jumps_alone_is_withheld(self):
        def margins(*pairs):
            rows = [dict(p, gross_margin=g, operating_margin=o) for p, (g, o) in zip(quarters([100] * 9), pairs)]
            q = H.quarters(rows, "quarters", [], [])
            return q["withheld"], [r["gross_margin"] for r in q["rows"]]
        # Oracle: 70% in one quarter and 55% in the next, with the same operating margin
        self.assertEqual(margins((0.70, 0.30), (0.55, 0.30), (0.70, 0.31)), (["gross_margin"], [None] * 3))
        # Micron: both rise with the prices
        self.assertEqual(margins((0.40, 0.20), (0.55, 0.36))[0], [])
        self.assertEqual(margins((0.40, 0.20), (0.49, 0.20)), ([], [0.40, 0.49]))
        # the operating margin going the other way does not explain it, one going part of the way may
        self.assertEqual(margins((0.40, 0.20), (0.52, 0.10))[0], ["gross_margin"])
        self.assertEqual(margins((0.40, 0.20), (0.52, 0.23))[0], [])
        # a margin that is not known, and a jump before the quarters shown
        self.assertEqual(margins((0.40, 0.20), (None, 0.20), (0.60, 0.20))[0], [])
        self.assertEqual(margins((0.70, 0.30), *[(0.55, 0.30)] * 8)[0], [])


class NextReport(unittest.TestCase):
    TODAY = dt.date(2024, 5, 10)

    def test_the_first_date_without_an_announced_eps(self):
        calendar = [report("2024-10-24", None, 1.4), report("2024-07-25", None, 1.3, None, 120.0),
                    report("2024-04-25", 1.2, 1.1, 101.0, 99.0), report("2024-01-25", None, 1.0), {"date": None}, "x"]
        rows = H.quarters(quarters([100] * 5), "quarters", [], calendar)["rows"]
        self.assertEqual(H.next_report(calendar, self.TODAY, rows),
                         {"date": "2024-07-25", "eps_estimate": 1.3, "revenue_estimate": 120.0})
        self.assertEqual(H.next_report(calendar, dt.date(2024, 7, 25), rows)["date"], "2024-07-25")   # today's own
        self.assertEqual(H.next_report(calendar, dt.date(2024, 7, 26), rows)["date"], "2024-10-24")
        self.assertIsNone(H.next_report(calendar, dt.date(2024, 10, 25), rows))
        self.assertIsNone(H.next_report(None, self.TODAY))

    def test_expected_revenue_on_another_basis_is_left_out(self):
        """Alibaba: FMP's calendar is in dollars, or in yuan, or in both; without announced revenue near the
        statements' there is nothing to say what the expected one is."""
        ahead = report("2024-07-25", None, 1.3, None, 850.0)
        for announced, want in ((700.0, None), (100.0, 850.0), (None, None)):
            calendar = [ahead, report("2024-04-25", 1.2, 1.1, announced, announced)]
            rows = H.quarters(quarters([100] * 5), "quarters", [], calendar)["rows"]
            self.assertEqual(H.next_report(calendar, self.TODAY, rows)["revenue_estimate"], want, announced)


class LongRecord(unittest.TestCase):
    def years(self, first, last, **changed):
        """Fiscal years with a revenue of 100 more each year; changed: {"y2019": {...}} changes one."""
        return [dict(year(fy, 100.0 * (fy - 2000)), **changed.get(f"y{fy}", {})) for fy in range(first, last + 1)]

    def record(self, shown=5, **changed):
        rows = self.years(2014, 2024, **changed)
        return H.long_history(rows[-shown:], rows[:-shown])

    def test_all_the_years_in_a_row(self):
        h = self.record()
        self.assertEqual((h["status"], h["per_share_from"], h["withheld"]), ("ok", None, []))
        self.assertEqual([y["label"] for y in h["rows"]], [f"FY{y}" for y in range(2014, 2025)])
        self.assertEqual([h["rows"][0]["revenue"], h["rows"][-1]["revenue"]], [1400.0, 2400.0])

    def test_it_goes_back_to_a_break(self):
        for change in ({"currency": "EUR"}, {"revenue": None}, {"date": "2016-06-30"}):
            h = self.record(y2016=change)
            self.assertEqual([y["label"] for y in h["rows"]][0::7], ["FY2017", "FY2024"], change)
        # the main tables' own years do not make a record: seven at least, and two more than those
        self.assertEqual(self.record(y2018={"revenue": None}), {"status": "not_longer", "rows": []})
        self.assertEqual(self.record(shown=10), {"status": "not_longer", "rows": []})
        self.assertEqual(self.record(shown=9)["status"], "ok")
        self.assertEqual(H.long_history(self.years(2020, 2024), []), {"status": "not_longer", "rows": []})

    def test_eps_and_shares_from_the_year_they_compare(self):
        """Roblox, TKO: a listing or a merger makes the earlier share counts another thing; a split of 2 for 1 that FMP
        did not adjust for halves them."""
        before = {f"y{fy}": {"shares": 5.0} for fy in range(2014, 2019)}
        h = self.record(**before)
        self.assertEqual(h["per_share_from"], "FY2019")
        self.assertEqual([y["shares"] for y in h["rows"]], [None] * 5 + [10.0] * 6)
        self.assertEqual([y["eps"] is None for y in h["rows"]], [True] * 5 + [False] * 6)
        self.assertEqual(h["rows"][0]["revenue"], 1400.0)
        issued = {f"y{fy}": {"shares": 5.6} for fy in range(2014, 2019)}     # 1.79 times: new shares, not a split
        self.assertIsNone(self.record(**issued)["per_share_from"])

    def test_gross_margin_is_withheld_as_in_the_quarters(self):
        h = self.record(y2017={"gross_margin": 0.30})
        self.assertEqual((h["withheld"], {y["gross_margin"] for y in h["rows"]}), (["gross_margin"], {None}))


if __name__ == "__main__":
    unittest.main()

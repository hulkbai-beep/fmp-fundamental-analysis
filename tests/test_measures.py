"""
Offline tests of the measures of methods 2.2.0 and 2.4.0 and of the standard models, each against figures worked out by
hand from the inputs:

  - EBIT is operating income and EBITDA adds D&A to it, from whichever statement has it; a lender keeps FMP's own;
  - the items outside operating income, and the P/E without them;
  - a media company's content amortization is a running cost, not D&A;
  - the forward P/E's history uses the EPS the company announced when it adds up to the analysts' figure, and the
    forward EV/EBITDA gets no history when the analysts measure another EBITDA;
  - a quarter without its cash flow statement leaves the last complete twelve months, a fiscal year without one keeps
    its P/E, and cached statements are asked for again once the company has reported;
  - the automatic peers are US listings of other companies, topped up from the company's industry;
  - the DCF starts from capex at its average share of revenue, deducts stock-based compensation, and counts interest and
    operating leases once;
  - the DCF, the reverse DCF, the Piotroski and Altman scores and the CAPM rate.

    python -m unittest discover -s tests
"""
from __future__ import annotations

import copy
import datetime as dt
import os
import statistics
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import analyze as A  # noqa: E402
import facts_report as R  # noqa: E402
import fake_fmp  # noqa: E402
import fmp_client as C  # noqa: E402
import macro as M  # noqa: E402
from test_corrections import Checked, run  # noqa: E402

LAST = fake_fmp.LAST_FY
FY, FY_BEFORE, FY_END = f"FY{LAST}", f"FY{LAST - 1}", f"{LAST}-12-31"


def period(inc, bs=None, cf=None):
    """One period's figures and ratios from FMP's rows of the three statements."""
    return A.derive(A.extract(inc, bs or {}, cf or {}), None)


def patched(sym, **changes):
    """The synthetic company with some of its data replaced, for the duration of a `with`."""
    return mock.patch.dict(fake_fmp.SCENARIOS[sym], changes)


def recording():
    """An offline client class that logs every request as (endpoint, parameters), and that log."""
    log = []

    class Client(fake_fmp.FakeClient):
        def _fetch(self, endpoint, params):
            log.append((endpoint, dict(params)))
            return super()._fetch(endpoint, params)
    return Client, log


def analysed(*argv):
    """(fa-2.0 document, requests) of one offline analysis."""
    client, log = recording()
    with mock.patch.object(A, "FMPClient", client):
        return A.run(A.parse_args(list(argv)))[0], log


# ---------------------------------------------------------------------------- EBITDA
class Ebitda(Checked):
    # Alphabet's twelve months to September 2026, in millions: most of the pre-tax profit is gains on investments
    ALPHABET = {"revenue": 471098.0, "operatingIncome": 156976.0, "interestExpense": 3076.0,
                "incomeBeforeTax": 287637.0, "incomeTaxExpense": 51943.0, "netIncome": 235694.0,
                "depreciationAndAmortization": 27995.0, "ebit": 290713.0, "ebitda": 318708.0}

    def test_operating_income_plus_depreciation(self):
        y = period(self.ALPHABET)
        self.assertEqual((y["ebit"], y["da"], y["ebitda"]), (156976.0, 27995.0, 184971.0))   # FMP: 290,713 and 318,708
        self.assertAlmostEqual(y["ebitda_margin"], 184971 / 471098)                          # 39.3%, not 67.7%
        self.assertAlmostEqual(y["interest_coverage"], 156976 / 3076)                        # 51x, not 94.5x
        y = period(self.ALPHABET, {"totalDebt": 141917.0, "cashAndShortTermInvestments": 265098.0})
        self.assertAlmostEqual(y["net_debt_to_ebitda"], -123181 / 184971)
        self.assertAlmostEqual(A.multiples(1.0, 3520846.0, y)["ev_ebitda"], 3397665 / 184971)    # 18.4x, not 10.7x

    def test_depreciation_from_the_statement_that_has_it(self):
        inc = {"operatingIncome": 100.0, "depreciationAndAmortization": 25.0}
        self.assertEqual(period(inc, cf={"depreciationAndAmortization": 30.0})["ebitda"], 125.0)
        for missing in (0, None):       # FMP leaves one of the two at 0 for some quarters
            inc["depreciationAndAmortization"] = missing
            self.assertEqual(period(inc, cf={"depreciationAndAmortization": 30.0})["ebitda"], 130.0)
            y = period(inc, cf={"depreciationAndAmortization": 0})
            self.assertEqual((y["ebit"], y["da"], y["ebitda"]), (100.0, None, None))         # not 100

    def test_without_operating_income_fmps_own(self):
        y = period({"ebit": 90.0, "ebitda": 110.0, "depreciationAndAmortization": 20.0})
        self.assertEqual((y["ebit"], y["ebitda"]), (90.0, 110.0))

    def test_a_lender_keeps_fmps_own(self):
        """A bank's operating income is after interest expense, its cost of sales: no interest to take off again."""
        y = period({"revenue": 100.0, "operatingIncome": 30.0, "interestExpense": 40.0, "incomeBeforeTax": 30.0,
                    "incomeTaxExpense": 6.0, "netIncome": 24.0, "depreciationAndAmortization": 5.0, "ebit": 70.0,
                    "ebitda": 75.0})
        A.financial_earnings([y], None)
        self.assertEqual((y["ebit"], y["ebitda"]), (70.0, 75.0))
        self.assertEqual((y["non_operating_income"], y["operating_earnings"]), (0.0, 24.0))

    def test_the_twelve_months_add_each_quarters_own(self):
        ends = ["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]
        inc = [{"date": d, "revenue": 200.0, "operatingIncome": 50.0, "depreciationAndAmortization": v}
               for d, v in zip(ends, (10.0, 11.0, 12.0, 0))]
        cf = [{"date": d, "depreciationAndAmortization": v} for d, v in zip(ends, (10.0, 99.0, 0, 14.0))]
        t = A.build_ttm(inc, cf, [{"date": ends[-1], "totalAssets": 1.0}])
        self.assertEqual((t["da"], t["ebitda"]), (10.0 + 11.0 + 12.0 + 14.0, 247.0))
        cf[-1]["depreciationAndAmortization"] = 0     # one quarter in neither statement: no sum of three
        t = A.build_ttm(inc, cf, [{"date": ends[-1], "totalAssets": 1.0}])
        self.assertEqual((t["da"], t["ebitda"], t["ebit"]), (None, None, 200.0))


# ---------------------------------------------------------------------------- items outside operating income
class NonOperating(Checked):
    def pe(self, cap, **inc):
        """(the period, its P/E, its P/E on operating profit) at a market cap of `cap`."""
        names = {"op": "operatingIncome", "interest": "interestExpense", "pretax": "incomeBeforeTax",
                 "tax": "incomeTaxExpense", "net": "netIncome", "discontinued": "netIncomeFromDiscontinuedOperations"}
        y = period({names[k]: v for k, v in inc.items()})
        m = A.multiples(1.0, cap, y)
        return y, m["pe"], m["pe_operating"]

    def test_gains_on_investments(self):
        """Alphabet: 287,637 + 3,076 - 156,976 = 133,737 of the pre-tax profit is not from operations (46.5%).
        (156,976 - 3,076) x (1 - 18.06%) = 126,108 is; 3,520,846 / 126,108 = 27.9."""
        y, pe, on_operations = self.pe(3520846.0, op=156976.0, interest=3076.0, pretax=287637.0, tax=51943.0,
                                       net=235694.0)
        self.assertEqual(y["non_operating_income"], 133737.0)
        self.assertAlmostEqual(y["non_operating_share"], 0.46495061)
        self.assertAlmostEqual(y["effective_tax_rate"], 0.18058525)
        self.assertAlmostEqual(y["operating_earnings"], 126107.929787, places=5)
        self.assertAlmostEqual(pe, 14.93820801)
        self.assertAlmostEqual(on_operations, 27.91930694)

    def test_minority_interests_get_their_part(self):
        """TKO: 949.6 - 117.2 = 832.4 after tax, of which 287.2 is the shareholders'. The other 545.2 is not theirs in
        the P/E on operating profit either: (1,238.3 - 138.9) x (1 - 12.3%) - 545.2 = 418.5."""
        y, pe, on_operations = self.pe(15965.8, op=1238.3, interest=138.9, pretax=949.6, tax=117.2, net=287.2)
        self.assertAlmostEqual(y["non_operating_income"], -149.8)
        self.assertAlmostEqual(y["operating_earnings"], 1099.4 * 832.4 / 949.6 - 545.2)
        self.assertAlmostEqual(pe, 55.59, places=2)
        self.assertAlmostEqual(on_operations, 38.15, places=2)

    def test_discontinued_operations_are_left_out(self):
        """Sony after its financial arm was spun off (billions of yen): 1,724.7 - 443.8 = 1,280.9 after tax, 1,386.2
        lost on the arm and 28.7 to minority interests, a net loss of 134. Operations: 1,745 x (1 - 25.7%) - 28.7."""
        y, pe, on_operations = self.pe(24935.0, op=1877.6, interest=132.6, pretax=1724.7, tax=443.8, net=-134.0,
                                       discontinued=-1386.2)
        self.assertAlmostEqual(y["operating_earnings"], 1745 * 1280.9 / 1724.7 - 28.7)
        self.assertIsNone(pe)
        self.assertAlmostEqual(on_operations, 19.68, places=2)

    def test_a_one_time_tax_item_is_not_carried_over(self):
        """Qualcomm's FY2026: a tax benefit of 4,214 on a profit of 9,414. A tax rate outside 0-50% is replaced."""
        y, pe, on_operations = self.pe(176710.0, op=8658.0, interest=689.0, pretax=9414.0, tax=-4214.0, net=13628.0)
        self.assertAlmostEqual(y["effective_tax_rate"], -0.44763119)
        self.assertEqual(y["tax_rate"], 0.21)
        self.assertAlmostEqual(on_operations, 176710 / (7969 * 0.79))       # 28.1x; the P/E of 13.0x rests on the tax
        for tax, rate in ((0.0, 0.0), (5000.0, 0.5), (5001.0, 0.21), (-1.0, 0.21)):
            y, _, _ = self.pe(1.0, op=10000.0, pretax=10000.0, tax=tax, net=10000.0 - tax)
            self.assertEqual(y["tax_rate"], rate, tax)
        y, _, _ = self.pe(1.0, op=100.0, pretax=-20.0, tax=5.0, net=-25.0)         # no profit, no rate
        self.assertEqual((y["effective_tax_rate"], y["tax_rate"], y["non_operating_share"]), (None, 0.21, None))
        self.assertEqual((R.USUAL_TAX_RATES, R.STANDARD_TAX_RATE), (A.USUAL_TAX_RATES, A.STANDARD_TAX_RATE))

    def test_interest_fmp_gives_as_negative_is_income(self):
        y, _, _ = self.pe(1.0, op=100.0, interest=-30.0, pretax=130.0, tax=26.0, net=104.0)
        self.assertEqual((y["non_operating_income"], y["operating_earnings"]), (30.0, 80.0))

    def test_losses_and_missing_figures(self):
        self.assertIsNone(self.pe(1000.0, op=-77.0, pretax=143.0, tax=5.0, net=138.0)[2])     # no operating profit
        y, _, on_operations = self.pe(1000.0, pretax=50.0, tax=10.0, net=40.0)                 # no operating income
        self.assertEqual((y["non_operating_income"], y["non_operating_share"], on_operations), (None, None, None))
        y, _, on_operations = self.pe(790.0, op=100.0, net=30.0)                               # no tax to go by
        self.assertAlmostEqual(on_operations, 10.0)

    def test_no_yield_without_a_cash_flow_statement(self):
        m = A.multiples(10.0, 1000.0, period({"netIncome": 50.0}))
        self.assertEqual((m["dividend_yield"], m["shareholder_yield"]), (None, None))
        m = A.multiples(10.0, 1000.0, period({}, cf={"commonDividendsPaid": 0, "commonStockRepurchased": -30.0,
                                                     "commonStockIssuance": 10.0}))
        self.assertEqual((m["dividend_yield"], m["shareholder_yield"]), (0.0, 0.02))


# ---------------------------------------------------------------------------- media companies
class ContentAmortization(Checked):
    OWN = {"netincomeloss": 10981.0, "depreciationdepletionandamortization": 333.0,
           "costofservicesamortizationofstreamingcontentassets": 16422.0, "amortizationofdebtdiscountpremium": 9.0,
           "depreciationandamortizationdiscontinuedoperations": 50.0}

    def rows(self, total, own=None):
        d = "2025-12-31"
        return [{"date": d, "depreciationAndAmortization": total}], [], [{"date": d, "data": own or self.OWN}]

    def test_the_two_lines_in_the_companys_own_statement(self):
        self.assertEqual(A._da_lines({"data": self.OWN}), (333.0, 16422.0))
        self.assertEqual(A._da_lines({"data": {"amortizationofbroadcastrights": 121.0,
                                               "programrightsamortization": 9.0}}), (None, 130.0))
        self.assertEqual(A._da_lines(None), (None, None))

    def test_only_when_fmps_figure_is_the_sum_of_the_two(self):
        self.assertAlmostEqual(A.content_share(*self.rows(16755.0)), 333 / 16755)            # Netflix FY2025
        self.assertIsNone(A.content_share(*self.rows(333.0)))                                # FMP did not add it
        halves = dict(self.OWN, depreciationdepletionandamortization=16422.0)
        self.assertAlmostEqual(A.content_share(*self.rows(32844.0, halves)), 0.5)
        self.assertIsNone(A.content_share(*self.rows(21000.0, halves)))
        self.assertIsNone(A.content_share(*self.rows(25000.0)))                              # something else is in it
        self.assertIsNone(A.content_share(*self.rows(16755.0, {"depreciation": 333.0})))     # no content line

    def test_the_split_and_a_period_without_its_lines(self):
        inc, cf, own = self.rows(16755.0)
        inc.append({"date": "2026-03-31", "depreciationAndAmortization": 4000.0})
        split = A.split_content(inc, cf, own, 0.02)
        self.assertEqual([(r["depreciationAndAmortization"], r["contentAmortization"]) for r in split],
                         [(333.0, 16422.0), (80.0, 3920.0)])
        self.assertEqual(inc[0]["depreciationAndAmortization"], 16755.0)     # the rows given stay as they are

    def test_a_streaming_company_end_to_end(self):
        """MDIA: D&A of its own is 1% of revenue, the amortization of its programmes 36%, and FMP adds the two."""
        doc, report = run("MDIA")
        self.well_formed(doc, report)
        c, st = fake_fmp.SCENARIOS["MDIA"], doc["statements"]
        for i, r in enumerate(c["inc"]):
            self.assertAlmostEqual(st["depreciation_amortization"][i] / (r["revenue"] * 0.01), 1)
            self.assertAlmostEqual(st["content_amortization"][i] / (r["revenue"] * 0.36), 1)
            self.assertAlmostEqual(st["ebitda"][i] / (r["operatingIncome"] + r["revenue"] * 0.01), 1)
        quarters = c["quarters"]["income-statement"][-4:]
        revenue, op = (sum(q[k] for q in quarters) for k in ("revenue", "operatingIncome"))
        self.assertAlmostEqual(doc["ttm"]["ebitda"] / (op + revenue * 0.01), 1)
        self.assertAlmostEqual(doc["ttm"]["content_amortization"] / (revenue * 0.36), 1)
        self.assertAlmostEqual(doc["valuation"]["now"]["ev_ebitda"],
                               doc["company"]["enterprise_value"] / (op + revenue * 0.01))
        # the gain of 2.8B in the last fiscal year is in three of the four quarters
        self.assertAlmostEqual(doc["ttm"]["non_operating_income"], 2.8e9 * (0.75 + 1.1 / 4), delta=1)

    def test_what_a_media_company_asks_for(self):
        def as_reported(*argv):
            doc, log = analysed(*argv)
            return doc, sorted((p["symbol"], p["period"], p["limit"]) for e, p in log
                               if e == "cash-flow-statement-as-reported")
        self.assertEqual(as_reported("MDIA", "--peers", "none")[1], [("MDIA", "annual", 5), ("MDIA", "quarter", 8)])
        self.assertEqual(as_reported("MDIA", "--peers", "none", "--no-ttm")[1], [("MDIA", "annual", 5)])
        self.assertEqual(as_reported("QTRS", "--peers", "none")[1], [])
        doc, asked = as_reported("QTRS", "--peers", "MDIA,UTIL")
        self.assertEqual(asked, [("MDIA", "annual", 2)])
        c, last = fake_fmp.SCENARIOS["MDIA"], fake_fmp.SCENARIOS["MDIA"]["inc"][-1]
        ev = c["profile"]["marketCap"] + 15e9 - 8e9
        self.assertAlmostEqual(doc["peers"][0]["ev_ebitda"], ev / (last["operatingIncome"] + last["revenue"] * 0.01))
        # a media company with little D&A has no content in it
        self.assertFalse(A.may_hold_content({"industry": "Entertainment"},
                                            [{"revenue": 100.0, "depreciationAndAmortization": 5.0}]))
        self.assertTrue(A.may_hold_content({"industry": "Broadcasting"},
                                           [{"revenue": 100.0, "depreciationAndAmortization": 5.1}]))


# ---------------------------------------------------------------------------- the forward multiples' history
def day(text):
    return dt.date.fromisoformat(text)


class ForwardHistory(Checked):
    REPORTS = [("2025-02-04", 9.9), ("2025-04-24", 1.0), ("2025-07-24", 1.1), ("2025-10-23", 1.2),
               ("2026-01-29", 1.3), ("2026-04-23", 7.7)]     # of a company whose fiscal years end on December 31

    def test_the_four_quarters_of_a_fiscal_year(self):
        reports = [(day(d), v) for d, v in self.REPORTS]
        year = day("2024-12-31"), day("2025-12-31")
        self.assertAlmostEqual(A.announced_eps(reports, *year), 1.0 + 1.1 + 1.2 + 1.3)
        self.assertIsNone(A.announced_eps(reports[:2] + reports[3:], *year))        # the July report is missing
        self.assertIsNone(A.announced_eps(reports + [(day("2025-08-01"), 1.0)], *year))
        # NVIDIA: the year to January 25, 2026, reported in May, August, November and February
        nvidia = [(day(d), v) for d, v in (("2025-02-26", 0.89), ("2025-05-28", 0.81), ("2025-08-27", 1.05),
                                           ("2025-11-19", 1.30), ("2026-02-25", 1.62), ("2026-05-20", 1.9))]
        self.assertAlmostEqual(A.announced_eps(nvidia, day("2025-01-26"), day("2026-01-25")), 4.78)
        halves = [(day("2025-08-01"), 2.0), (day("2026-02-20"), 2.5)]
        self.assertAlmostEqual(A.announced_eps(halves, *year), 4.5)
        self.assertIsNone(A.announced_eps(halves[:1], *year))

    def test_which_eps_the_reported_years_take(self):
        years = [{"date": "2024-12-31", "label": "FY2024", "eps": 3.0}, {"date": "2025-12-31", "label": "FY2025",
                                                                        "eps": 3.9}]
        calendar = [{"date": d, "epsActual": v} for d, v in self.REPORTS] + [{"date": "2026-07-23", "epsActual": None}]

        def history(estimate=4.6, start="2025-06-01", rows=calendar, **kw):
            h = A.eps_history(rows, years, estimate, start, **kw)
            return h["basis"], h["reason"], [(label, round(v, 9)) for _, label, v in h["eps"]]
        diluted = [("FY2025", 3.9)]
        self.assertEqual(history(), ("analysts", None, [("FY2025", 4.6)]))
        self.assertEqual(history(4.6 / 1.099), ("analysts", None, [("FY2025", 4.6)]))      # within 10%
        self.assertEqual(history(4.6 / 1.101), ("reported", "off_estimate", diluted))
        self.assertEqual(history(None), ("reported", "no_estimate", diluted))
        self.assertEqual(history(-1.0), ("reported", "no_estimate", diluted))
        self.assertEqual(history(rows=None), ("reported", "no_announcements", diluted))
        self.assertEqual(history(same_currency=False), ("reported", "other_currency", diluted))
        # every year in the window needs its quarters: 2024's are not in the calendar
        self.assertEqual(history(start="2024-06-01"), ("reported", "quarters_missing", [("FY2024", 3.0)] + diluted))
        self.assertEqual(history(start="2026-06-01"), ("reported", None, []))

    def test_the_forward_pe_day_by_day(self):
        """ADJE announces, and its analysts forecast, 1.6 times its diluted EPS. Each day's multiple is the close over
        the EPS of the year in progress and the next, weighted by the days left in the first."""
        c = fake_fmp.SCENARIOS["ADJE"]
        eps = {int(r["fiscalYear"]): r["epsDiluted"] * 1.6 for r in c["inc"]}
        eps.update({int(e["date"][:4]): e["epsAvg"] for e in c["est"] if int(e["date"][:4]) > LAST})
        start = (fake_fmp.TODAY - dt.timedelta(days=round(365.25 * 3))).isoformat()
        multiples = []
        for d, px in c["prices"]:
            if d >= start:
                left = (dt.date(day(d).year, 12, 31) - day(d)).days / 365.25
                multiples.append(px / (left * eps[day(d).year] + (1 - left) * eps[day(d).year + 1]))
        doc, _ = run("ADJE")
        band = doc["valuation"]["forward_band"]
        self.assertEqual((band["pe"]["n"], band["eps_history"]["basis"]), (len(multiples), "analysts"))
        self.assertAlmostEqual(band["pe"]["median"], statistics.median(multiples))
        now = c["profile"]["price"] / (sum(w * eps[y] for w, y in self.weights()))
        self.assertAlmostEqual(band["pe"]["now"], now)
        self.assertAlmostEqual(band["pe"]["pctile"], sum(m <= now + 1e-9 for m in multiples) / len(multiples))
        history = band["eps_history"]
        self.assertEqual(history["period"], [f"FY{y}" for y in (LAST - 2, LAST - 1, LAST)])
        for got, year in zip(history["eps"], (LAST - 2, LAST - 1, LAST)):
            self.assertAlmostEqual(got, eps[year])

    def weights(self):
        """[(weight, year)] of today's next twelve months."""
        today = fake_fmp.TODAY
        left = (dt.date(today.year, 12, 31) - today).days / 365.25
        return [(left, today.year), (1 - left, today.year + 1)]

    def test_a_blend_across_a_loss_year_gives_nothing(self):
        at = A._ntm([("2025-12-31", 2.0), ("2026-12-31", 4.0), ("2027-12-31", -1.0)])
        self.assertIsNone(at("2026-07-01"))
        self.assertAlmostEqual(at("2025-12-31"), 4.0)                     # the last day of a year: all of the next
        self.assertAlmostEqual(at("2025-10-01"), 2.0 * 91 / 365.25 + 4.0 * (1 - 91 / 365.25))

    def test_an_ebitda_of_another_kind_gets_no_history(self):
        """More than 25% between the analysts' EBITDA for the last reported year and operating income plus D&A."""
        c = fake_fmp.SCENARIOS["QUAL"]
        last, own = c["inc"][-1], c["inc"][-1]["operatingIncome"] + c["inc"][-1]["depreciationAndAmortization"]
        for ratio, status in ((1.24, "ok"), (1.26, "other_basis"), (0.76, "ok"), (0.74, "other_basis")):
            row = {"symbol": "QUAL", "date": FY_END, "epsAvg": last["epsDiluted"], "revenueAvg": last["revenue"],
                   "ebitdaAvg": own * ratio}
            with patched("QUAL", est=c["est"] + [row]):
                doc, report = run("QUAL")
            self.well_formed(doc, report)
            v = doc["valuation"]
            self.assertEqual(v["forward_band"]["ev_ebitda"]["status"], status, ratio)
            self.assertEqual(v["forward_band"]["ev_ebitda"]["median"] is None, status != "ok")
            self.assertAlmostEqual(doc["consensus"]["vs_reported"]["ebitda"]["gap"], ratio - 1)
            self.assertIsNotNone(v["forward"]["ev_ebitda_ntm"])            # today's multiple stays, with the note
            self.assertEqual((v["forward_band"]["pe"]["status"], v["forward_band"]["eps_history"]["basis"]),
                             ("ok", "analysts"))


# ---------------------------------------------------------------------------- statements that are not all there yet
class NewestStatements(Checked):
    def test_the_last_complete_twelve_months(self):
        """LAGS: no cash flow statement for the newest quarter, and 0 for the D&A of the one before."""
        doc, report = run("LAGS")
        self.well_formed(doc, report)
        q = fake_fmp.SCENARIOS["LAGS"]["quarters"]
        inc, cf = q["income-statement"][-5:-1], q["cash-flow-statement"][-4:]
        t, end = doc["ttm"], f"{LAST + 1}-03-31"
        self.assertEqual((t["end"], doc["statements_through"], [r["date"] for r in cf][-1]), (end, end, end))
        self.assertEqual(doc["data_quality"]["cash_flow_awaited"], f"{LAST + 1}-06-30")
        for got, rows, key in ((t["revenue"], inc, "revenue"), (t["net_income"], inc, "netIncome"),
                               (t["fcf"], cf, "freeCashFlow"), (t["depreciation_amortization"], cf,
                                                                "depreciationAndAmortization")):
            self.assertAlmostEqual(got / sum(r[key] for r in rows), 1, msg=key)
        self.assertEqual(t["debt"], q["balance-sheet-statement"][-2]["totalDebt"])    # not the newest quarter's
        self.assertEqual(doc["data_quality"]["borrowed_depreciation"], [])

    def test_never_back_to_the_last_fiscal_year(self):
        ends = [dt.date(y, m, 28 if m == 2 else 30).isoformat() for y, m in
                ((2025, 6), (2025, 9), (2025, 12), (2026, 3))]
        inc = [{"date": d, "revenue": 1.0, "operatingIncome": 1.0} for d in ["2025-03-30"] + ends]
        cf = [{"date": d, "operatingCashFlow": 1.0} for d in ["2025-03-30"] + ends[:-1]]
        bs = [{"date": d, "totalAssets": 1.0} for d in ends]
        self.assertIsNone(A.build_ttm(inc, cf, bs, [{"date": "2025-12-30"}]))         # the fiscal year itself
        self.assertEqual(A.build_ttm(inc, cf, bs, [{"date": "2025-06-30"}])["date"], "2025-12-30")

    def test_a_fiscal_year_without_its_cash_flow_statement(self):
        """Lennar after its fourth quarter: the P/E is on the new year, D&A is the year before's, and there is no free
        cash flow, no yield and no DCF until FMP has the statement."""
        c = copy.deepcopy(fake_fmp.SCENARIOS["QUAL"])
        c["inc"][-1]["depreciationAndAmortization"] = 0
        with patched("QUAL", inc=c["inc"], cf=c["cf"][:-1]):
            doc, report = run("QUAL")
        self.well_formed(doc, report)
        last, now, st = c["inc"][-1], doc["valuation"]["now"], doc["statements"]
        self.assertAlmostEqual(now["pe"], c["profile"]["marketCap"] / last["netIncome"])
        ebitda = last["operatingIncome"] + c["inc"][-2]["revenue"] * 0.04
        self.assertAlmostEqual(st["ebitda"][-1], ebitda)
        self.assertAlmostEqual(now["ev_ebitda"], doc["company"]["enterprise_value"] / ebitda)
        dq = doc["data_quality"]
        self.assertEqual((dq["cash_flow_awaited"], dq["borrowed_depreciation"]),
                         (FY_END, [{"period": FY, "from": FY_BEFORE}]))
        self.assertEqual([st[k][-1] for k in ("ocf", "fcf", "dividends")], [None] * 3)
        self.assertEqual([now[k] for k in ("p_fcf", "fcf_yield", "dividend_yield", "shareholder_yield")], [None] * 4)
        self.assertEqual((doc["models"]["dcf"]["status"], doc["models"]["reverse_dcf"]["status"]),
                         ("fcf_missing", "no_dcf"))
        self.assertIn(f"so {FY} has no free cash flow figures.", report)

    def test_a_quarter_without_depreciation(self):
        """NIKE gives none for some quarters: the twelve months take the last fiscal year's."""
        q = copy.deepcopy(fake_fmp.SCENARIOS["QTRS"]["quarters"])
        for name in ("income-statement", "cash-flow-statement"):
            q[name][1]["depreciationAndAmortization"] = 0
        with patched("QTRS", quarters=q):
            doc, report = run("QTRS")
        self.well_formed(doc, report)
        year = fake_fmp.SCENARIOS["QTRS"]["inc"][-1]
        self.assertEqual(doc["ttm"]["depreciation_amortization"], year["depreciationAndAmortization"])
        ebitda = sum(r["operatingIncome"] for r in q["income-statement"]) + year["depreciationAndAmortization"]
        self.assertAlmostEqual(doc["ttm"]["ebitda"] / ebitda, 1)
        self.assertEqual(doc["data_quality"]["borrowed_depreciation"], [{"period": "TTM", "from": FY}])
        self.assertIn(f"- FMP has no full D&A for TTM: EBITDA uses that of {FY}.", report)

    def test_borrowed_depreciation_is_one_year_old_at_most(self):
        def years(*das):
            return [dict(period({"operatingIncome": 10.0, "depreciationAndAmortization": v}), label=f"FY{2020 + i}")
                    for i, v in enumerate(das)]
        ys, ttm = years(5.0, 6.0, 7.0), years(None)[0]
        A.borrow_depreciation(ys, ttm)
        self.assertEqual((ttm["ebitda"], ttm["da_from"]), (17.0, "FY2022"))
        ys, ttm = years(5.0, 6.0, None), years(None)[0]
        A.borrow_depreciation(ys, ttm)
        self.assertEqual((ys[-1]["ebitda"], ys[-1]["da_from"], ttm["ebitda"], ttm["da_from"]),
                         (16.0, "FY2021", 16.0, "FY2021"))
        ys, ttm = years(5.0, None, None), years(None)[0]
        A.borrow_depreciation(ys, ttm)
        self.assertEqual((ys[-1]["ebitda"], ttm["ebitda"], "da_from" in ttm), (None, None, False))

    def test_which_statement_is_awaited(self):
        def rows(*ends):
            return [{"date": d} for d in ends]
        year = rows("2024-12-31", "2025-12-31"), rows("2024-12-31", "2025-12-31")
        self.assertIsNone(A.cash_flow_awaited(year, (rows("2026-09-30"), rows("2026-09-28"))))
        self.assertEqual(A.cash_flow_awaited(year, (rows("2026-06-30", "2026-09-30"), rows("2026-06-30"))),
                         "2026-09-30")
        self.assertEqual(A.cash_flow_awaited((year[0], year[1][:1]), ([], [])), "2025-12-31")
        self.assertIsNone(A.cash_flow_awaited((year[0], []), ([], [])))        # no cash flow statements at all

    def test_a_new_report_makes_cached_statements_old(self):
        self.assertTrue(C.period_missing([{"date": "2026-06-30"}, {"date": "2026-03-31"}], "quarter", "2026-10-29"))
        self.assertFalse(C.period_missing([{"date": "2026-09-30"}], "quarter", "2026-10-29"))
        self.assertFalse(C.period_missing([{"date": "2026-09-30"}], "quarter", "2027-01-03"))    # 95 days
        self.assertTrue(C.period_missing([{"date": "2026-09-30"}], "quarter", "2027-01-04"))
        self.assertFalse(C.period_missing([{"date": "2025-12-31"}], "annual", "2026-10-29"))
        self.assertTrue(C.period_missing([{"date": "2025-12-31"}], "annual", "2027-01-28"))
        for rows in (None, [], [{}], [{"date": None}], {"message": "x"}):
            self.assertFalse(C.period_missing(rows, "quarter", "2026-10-29"), rows)
        self.assertEqual(A.last_report([{"date": "2027-01-28", "epsActual": None}, {"date": "2026-10-29"},
                                        {"date": "2026-07-23"}], day("2026-12-21")), "2026-10-29")
        self.assertIsNone(A.last_report(None, day("2026-12-21")))

    def test_the_cache_asks_again_after_six_hours(self):
        asked = []

        class Client(C.FMPClient):
            def _fetch(self, endpoint, params):
                asked.append(params)
                return [{"date": "2026-09-30" if len(asked) > 1 else "2026-06-30"}]

        with tempfile.TemporaryDirectory() as tmp:
            client = Client(api_key="offline-test", cache_dir=tmp)

            def newest(age_hours, reported="2026-10-29"):
                """The newest quarter given and the requests made so far, with the cached answer `age_hours` old."""
                for f in Path(tmp).iterdir():
                    os.utime(f, (time.time() - age_hours * 3600,) * 2)
                rows = client.statements("income-statement", "X", "quarter", 8, reported=reported)
                return rows[-1]["date"], len(asked)
            self.assertEqual(newest(0), ("2026-06-30", 1))
            self.assertEqual(newest(5), ("2026-06-30", 1))                   # FMP had not added it: not every run
            self.assertEqual(newest(100, reported=None), ("2026-06-30", 1))  # no report known: good for seven days
            self.assertEqual(newest(7), ("2026-09-30", 2))
            self.assertEqual(newest(100), ("2026-09-30", 2))                 # it holds the quarter reported
            self.assertEqual(newest(24 * 8), ("2026-09-30", 3))


# ---------------------------------------------------------------------------- automatic peers
class PeerClient:
    """Answers stock-peers and company-screener with (ticker, name, market value) rows and keeps what was asked."""

    def __init__(self, peers, companies=()):
        self.asked, self.rows = [], {"stock-peers": peers, "company-screener": companies}

    def try_get(self, endpoint, **params):
        self.asked.append((endpoint, params))
        rows = self.rows[endpoint]
        return None if rows is None else [{"symbol": s, "companyName": n, "marketCap": m, "mktCap": m}
                                          for s, n, m in rows]


class AutomaticPeers(Checked):
    ALPHABET = {"companyName": "Alphabet Inc.", "industry": "Internet Content & Information", "marketCap": 3.5e12}
    LISTED = [("0700.HK", "Tencent", 5e11), ("035420.KS", "NAVER", 3e10), ("GOOGL", "Alphabet Inc.", 3.5e12),
              ("META", "Meta Platforms, Inc.", 1.6e12), ("GOOG", "Alphabet Inc.", 3.5e12),
              ("BRK.B", "Berkshire Hathaway Inc.", 1e12)]

    def test_us_listings_of_other_companies(self):
        client = PeerClient(self.LISTED, [("PINS", "Pinterest, Inc.", 2e10), ("GOOG", "Alphabet Inc.", 3.5e12),
                                          ("META", "Meta Platforms, Inc.", 1.6e12), ("AAA", "Triple", 1.05e13),
                                          ("SPOT", "Spotify", 1.2e11), ("CCC", "Third", 1.75e12), ("X", "None", None)])
        self.assertEqual(A.peer_symbols(client, "GOOG", None, 5, self.ALPHABET),
                         ["META", "BRK-B", "CCC", "AAA", "SPOT"])    # 0.5x and 3x the market value before 0.03x
        (_, params), (endpoint, asked) = client.asked
        self.assertEqual((params, endpoint), ({"symbol": "GOOG"}, "company-screener"))
        self.assertEqual([asked[k] for k in ("industry", "marketCapMoreThan", "marketCapLowerThan", "exchange")],
                         ["Internet Content & Information", 7e11, 1.75e13, "NASDAQ,NYSE,AMEX"])
        # enough without the industry: one request, FMP's order
        client = PeerClient(self.LISTED)
        self.assertEqual(A.peer_symbols(client, "GOOG", None, 2, self.ALPHABET), ["META", "BRK-B"])
        self.assertEqual(len(client.asked), 1)

    def test_what_is_not_there(self):
        client = PeerClient(None)
        self.assertEqual(A.peer_symbols(client, "GOOG", None, 5, self.ALPHABET), [])   # not in the plan
        self.assertEqual(len(client.asked), 1)
        client = PeerClient([], None)
        self.assertEqual(A.peer_symbols(client, "GOOG", None, 5, self.ALPHABET), [])
        client = PeerClient(self.LISTED[3:4], self.LISTED)
        self.assertEqual(A.peer_symbols(client, "GOOG", None, 5, {"companyName": "Alphabet Inc."}), ["META"])
        self.assertEqual(len(client.asked), 1)                                         # no industry to ask for

    def test_end_to_end(self):
        """QUAL: FMP lists a Korean, a Chinese and a second QUAL ticker among its peers. QTRS and NOPE (no data) are
        in its industry and 0.2 to 5 times as large; ADJE is a peer already."""
        doc, log = analysed("QUAL")
        self.assertEqual([p["symbol"] for p in doc["peers"]], ["ADJE", "EXCH", "UTIL", "QTRS", "NOPE"])
        self.assertEqual([p["status"] for p in doc["peers"]], ["ok"] * 4 + ["no_data"])
        self.assertEqual([e for e, _ in log if e in ("stock-peers", "company-screener")],
                         ["stock-peers", "company-screener"])


# ---------------------------------------------------------------------------- what the DCF starts from and deducts
class DcfInputs(Checked):
    def flow(self, treasury=0.04, capex_pct=0.10, **change):
        """Free cash flow of 20 on revenue of 200 after capex of 50, with stock compensation of 12, interest of 3 paid
        and 4 earned on 100 of cash and investments, and a tax rate of 20%."""
        y = {"fcf": 20.0, "revenue": 200.0, "capex_pct": 0.25, "sbc": 12.0, "interest_expense": 3.0,
             "interest_income": 4.0, "cash": 70.0, "long_term_investments": 30.0, "tax_rate": 0.2}
        return A.starting_cash_flow(dict(y, **change), treasury, capex_pct)

    def test_the_steps_to_the_starting_cash_flow(self):
        flow = self.flow()
        for step, want in (("reported", 20.0), ("capex", 30.0), ("sbc", -12.0), ("interest", -0.8)):
            self.assertAlmostEqual(flow[step], want, msg=step)
        self.assertAlmostEqual(self.flow(capex_pct=0.30)["capex"], -10.0)       # capex below its average (TSMC)
        self.assertEqual(self.flow(capex_pct=None)["capex"], 0.0)
        self.assertIsNone(self.flow(fcf=None))
        nothing = self.flow(sbc=None, interest_expense=None, interest_income=None, long_term_investments=None)
        self.assertEqual([str(nothing[k]) for k in ("sbc", "interest")], ["0.0", "0.0"])

    def test_interest_income_is_at_most_a_yield_on_the_cash(self):
        """Netflix's 2.8B termination fee and Alibaba's paper gains are in FMP's interest income: only the 10-year yield
        plus 1 point on the 100 of cash and investments counts."""
        for treasury, counted in ((0.04, 5.0), (None, 5.0), (0.09, 10.0)):      # 4% without Treasury data
            self.assertAlmostEqual(self.flow(treasury, interest_income=50.0)["interest"], (3 - counted) * 0.8)

    def test_operating_leases_from_the_companys_own_balance_sheet(self):
        def leases(*sheets, end="2026-09-30", fmp=98.45):
            rows = [{"date": day, "data": {f"operatinglease{k}": v for k, v in lines.items()}} for day, lines in sheets]
            return A.operating_leases({"date": end, "leases": fmp}, rows)
        microsoft = {"liabilitycurrent": 5.2, "liabilitynoncurrent": 22.3, "rightofuseasset": 26.0}
        self.assertAlmostEqual(leases(("2026-09-30", microsoft)), 27.5)         # the rest are finance leases
        self.assertEqual(leases(("2026-09-30", {"liability": 30.0, "liabilitynoncurrent": 22.3})), 30.0)
        self.assertEqual(leases(("2026-09-30", {"rightofuseasset": 86.0})), 86.0)           # Amazon
        self.assertEqual(leases(("2026-09-30", microsoft), fmp=20.0), 20.0)     # no more than FMP has in the debt
        # the newest sheet up to the period's end, in whatever order they come; none from more than 400 days before
        older = {"liability": 11.0}
        self.assertEqual(leases(("2026-03-31", older), ("2026-06-30", {"liability": 12.0})), 12.0)
        self.assertEqual(leases(("2026-12-31", microsoft), ("2026-10-03", older)), 11.0)
        self.assertEqual([leases((day, older)) for day in ("2025-08-26", "2025-08-25")], [11.0, 0.0])
        for none in (leases(), leases(("2026-09-30", {})), leases(("2026-09-30", microsoft), fmp=None)):
            self.assertEqual(none, 0.0)

    def test_a_company_at_a_peak_of_its_capex(self):
        """PEAK's capex went from 10% of revenue to 30%, so its free cash flow is negative; at the five years' average
        of 13.2% it is not. Of the 11B a year that FMP gives as interest income, 10B are a gain."""
        doc, report = run("PEAK")
        self.well_formed(doc, report)
        q = fake_fmp.SCENARIOS["PEAK"]["quarters"]
        revenue = sum(r["revenue"] for r in q["income-statement"][-4:])
        dcf, reverse = doc["models"]["dcf"], doc["models"]["reverse_dcf"]
        flow, i = dcf["cash_flow"], dcf["inputs"]
        reported = sum(r["freeCashFlow"] for r in q["cash-flow-statement"][-4:])
        self.assertLess(reported, 0)
        want = {"reported": reported, "capex": (0.30 - 0.132) * revenue, "sbc": -0.05 * revenue,
                "interest": (1.025e9 - 0.052 * 80e9) * 0.82}                    # 10-year yield 4.2% plus 1 point
        for step, value in want.items():
            self.assertAlmostEqual(flow[step] / value, 1, msg=step)
        self.assertAlmostEqual(i["fcf_start"], sum(flow[k] for k in want))
        self.assertEqual((i["fcf_start_basis"], round(flow["capex_pct"], 9), round(flow["capex_pct_average"], 9)),
                         ("usual_capex", 0.3, 0.132))
        # 7B of the 12B of leases are operating ones (the sheet of the fiscal year's end); 2% more shares when diluted
        self.assertEqual(dcf["bridge"], {"operating_leases": 7e9, "minority_interest": 1e9, "preferred_stock": 3e9,
                                         "long_term_investments": 20e9})
        self.assertEqual((i["net_debt"], i["shares"]), (40e9 - 60e9 - 7e9, 1.02e9))

        def value(growth):
            return A.dcf_value(i["fcf_start"], growth, i["terminal_growth"], i["discount_rate"]["value"],
                               i["net_debt"], 1e9 + 3e9, i["shares"])["per_share"]

        self.assertAlmostEqual(dcf["value_per_share"], value(i["growth_1_5"]))
        self.assertAlmostEqual(value(reverse["implied_growth_1_5"]), doc["price"]["value"], places=6)
        now = dcf["at_current_capex"]
        self.assertAlmostEqual(now["fcf_start"], i["fcf_start"] - flow["capex"])
        self.assertEqual((now["value_per_share"], now["implied_growth_1_5"]), (None, None))
        self.assertIn(f"(13.2% of revenue on average in FY{LAST - 4}-{FY}, 30.0% in the TTM) |", report)
        self.assertIn("| Net debt deducted | -27.00B (without 7.00B of operating leases: their rent is in the cash "
                      "flow) |", report)
        self.assertIn("At the capex of the TTM the starting cash flow is -11.71B: no DCF.", report)

    def test_the_other_starting_points(self):
        c = fake_fmp.SCENARIOS["PEAK"]
        doc, report = run("PEAK", "--fcf-base", "latest")
        self.well_formed(doc, report)
        dcf = doc["models"]["dcf"]
        self.assertEqual((dcf["status"], dcf["inputs"], dcf["at_current_capex"]), ("fcf_not_positive", None, None))
        self.assertEqual((dcf["cash_flow"]["capex"], dcf["cash_flow"]["capex_pct_average"]), (0.0, None))
        self.assertIn("The starting cash flow is not positive, so no DCF is computed.\n| Assumption | Value |", report)
        self.assertIn("| Starting cash flow | -11.71B |", report)

        doc, report = run("PEAK", "--fcf-base", "avg3")
        self.well_formed(doc, report)
        flow, inputs = doc["models"]["dcf"]["cash_flow"], doc["models"]["dcf"]["inputs"]
        self.assertAlmostEqual(flow["reported"], sum(f["freeCashFlow"] for f in c["cf"][-3:]) / 3)
        self.assertAlmostEqual(flow["sbc"], -sum(f["stockBasedCompensation"] for f in c["cf"][-3:]) / 3)
        self.assertEqual((flow["capex"], inputs["fcf_start_basis"]), (0.0, "average_3y"))
        self.assertIn("| Free cash flow, average of the last 3 fiscal years | ", report)
        with patched("PEAK", cf=[dict(f, stockBasedCompensation=20e9) for f in c["cf"]]):
            doc, below_zero = run("PEAK", "--fcf-base", "avg3")
        self.well_formed(doc, below_zero)
        self.assertEqual(doc["models"]["dcf"]["status"], "fcf_not_positive")
        self.assertIn("| Free cash flow, average of the last 3 fiscal years | ", below_zero)

        doc, _ = run("PEAK", "--no-ttm")          # the fiscal year, whose own balance sheet is among the five quarters'
        flow = doc["models"]["dcf"]["cash_flow"]
        self.assertAlmostEqual(flow["capex"], (0.20 - 0.132) * c["inc"][-1]["revenue"])
        self.assertEqual(doc["models"]["dcf"]["bridge"]["operating_leases"], 7e9)
        _, report = run("PEAK", "--years", "1")
        self.assertIn(f"(20.0% of revenue on average in {FY}, 30.0% in the TTM) |", report)

    def test_capex_that_keeps_its_share_changes_nothing(self):
        doc, report = run("QTRS")
        dcf, reverse = doc["models"]["dcf"], doc["models"]["reverse_dcf"]
        self.assertAlmostEqual(dcf["cash_flow"]["capex"] / dcf["inputs"]["fcf_start"], 0)
        self.assertAlmostEqual(dcf["at_current_capex"]["value_per_share"], dcf["value_per_share"])
        self.assertAlmostEqual(dcf["at_current_capex"]["implied_growth_1_5"], reverse["implied_growth_1_5"])
        self.assertRegex(report, r"\*\*Reverse DCF:\*\* today's price implies ~(\S+) cash flow growth per year .*; "
                                 r"~\1 at the capex of the TTM\.\n")

    def test_shares_on_another_basis_are_not_dilution(self):
        """Statements that count the ordinary shares, five to an ADR."""
        q = copy.deepcopy(fake_fmp.SCENARIOS["PEAK"]["quarters"])
        for r in q["income-statement"]:
            r["weightedAverageShsOutDil"] *= 5
        with patched("PEAK", quarters=q):
            doc, _ = run("PEAK")
        self.assertAlmostEqual(doc["models"]["dcf"]["inputs"]["shares"] / 1e9, 1)       # market cap / price


# ---------------------------------------------------------------------------- the standard models
class StandardModels(unittest.TestCase):
    def test_a_constant_growth_dcf_is_gordons_formula(self):
        """100 growing 2% a year for ever at 10%: 100 x 1.02 / 0.08 = 1,275."""
        v = A.dcf_value(100.0, 0.02, 0.02, 0.10, 0.0, 0.0, 1.0)
        self.assertAlmostEqual(v["per_share"], 1275.0)
        v = A.dcf_value(100.0, 0.02, 0.02, 0.10, 255.0, 20.0, 10.0)
        self.assertAlmostEqual(v["per_share"], (1275 - 255 - 20) / 10)
        self.assertAlmostEqual(v["tv_share"], (1.02 / 1.10) ** 10)         # what is left of it after ten years

    def test_ten_years_and_a_terminal_value(self):
        """12.5% for five years, then 10.5, 8.5, 6.5, 4.5 and 2.5%, at 9%: the ten cash flows are worth 1,117.49 and
        the terminal value 1,641.69; less net debt of 200 and minority interests of 50, over 20 shares."""
        fcf, pv = 100.0, 0.0
        for year, growth in enumerate([0.125] * 5 + [0.105, 0.085, 0.065, 0.045, 0.025], 1):
            fcf *= 1 + growth
            pv += fcf / 1.09 ** year
        self.assertAlmostEqual(pv, 1117.4876767)
        v = A.dcf_value(100.0, 0.125, 0.025, 0.09, 200.0, 50.0, 20.0)
        self.assertAlmostEqual(v["per_share"], 125.4586510957)
        self.assertAlmostEqual(v["tv_share"], 0.5949918081)
        for wrong in ({"fcf0": 0.0}, {"fcf0": None}, {"r": 0.025}, {"shares": 0}):
            args = {"fcf0": 100.0, "g1": 0.1, "gt": 0.025, "r": 0.09, "net_debt": 0, "minority": 0, "shares": 1.0}
            self.assertIsNone(A.dcf_value(**dict(args, **wrong)), wrong)

    def test_the_growth_a_price_implies(self):
        implied, why = A.reverse_dcf(100.0, 0.025, 0.09, 200.0, 50.0, 20.0, 125.4586510957)
        self.assertAlmostEqual(implied, 0.125)
        self.assertIsNone(why)
        self.assertTrue(A.reverse_dcf(100.0, 0.025, 0.09, 0.0, 0.0, 20.0, 0.01)[1].startswith("below -50%"))
        self.assertTrue(A.reverse_dcf(100.0, 0.025, 0.09, 0.0, 0.0, 20.0, 1e6)[1].startswith("above 100%"))

    def years(self, **last):
        """Three fiscal years; `last`: FMP fields of the last one to change."""
        inc = [{"revenue": 950.0, "grossProfit": 380.0, "netIncome": 70.0, "weightedAverageShsOutDil": 100.0},
               {"revenue": 1000.0, "grossProfit": 400.0, "netIncome": 80.0, "weightedAverageShsOutDil": 100.0},
               {"revenue": 1100.0, "grossProfit": 460.0, "netIncome": 110.0, "weightedAverageShsOutDil": 100.4}]
        bs = [{"totalAssets": 900.0, "longTermDebt": 300.0, "totalCurrentAssets": 380.0},
              {"totalAssets": 1000.0, "longTermDebt": 300.0, "totalCurrentAssets": 400.0},
              {"totalAssets": 1100.0, "longTermDebt": 275.0, "totalCurrentAssets": 450.0}]
        for b in bs:
            b["totalCurrentLiabilities"] = 250.0
        cf = [{"operatingCashFlow": 85.0}, {"operatingCashFlow": 90.0}, {"operatingCashFlow": 100.0}]
        for rows in (inc, bs, cf):
            rows[-1].update({k: v for k, v in last.items() if k in rows[-1]})
            for i, r in enumerate(rows):
                r.update(date=f"{2023 + i}-12-31", fiscalYear=str(2023 + i))
        return A.build_years(inc, bs, cf)

    def test_piotroski(self):
        """The return on assets is on the assets at the start of the year: 110 / 1,000 after 80 / 900. Sales fell from
        1,000 / 900 of them to 1,100 / 1,000, and the cash flow of 100 is below the net income: 7 of 9."""
        p = A.piotroski(self.years())
        self.assertEqual((p["year"], p["score"], p["out_of"]), ("FY2025", 7, 9))
        self.assertEqual([t["test"] for t in p["tests"] if not t["pass"]],
                         ["Cash flow > net income (accruals)", "Asset turnover improved"])
        cases = (({"netIncome": -1.0}, "ROA > 0", False),
                 ({"operatingCashFlow": -5.0}, "Operating cash flow > 0", False),
                 ({"netIncome": 88.0}, "ROA improved", False),              # 8.80% after 8.89%
                 ({"netIncome": 90.0}, "ROA improved", True),
                 ({"operatingCashFlow": 111.0}, "Cash flow > net income (accruals)", True),
                 ({"longTermDebt": 331.0}, "Long-term leverage fell", False),            # 30.1% after 30.0%
                 ({"totalCurrentAssets": 399.0}, "Current ratio improved", False),       # 1.596 after 1.6
                 ({"weightedAverageShsOutDil": 100.6}, "No net share dilution", False),  # 0.5% more is allowed
                 ({"grossProfit": 439.0}, "Gross margin improved", False),               # 39.9% after 40%
                 ({"revenue": 1112.0}, "Asset turnover improved", True),                 # 1.112 after 1.111
                 ({"operatingCashFlow": None}, "Operating cash flow > 0", None))
        for change, name, want in cases:
            p = A.piotroski(self.years(**change))
            self.assertIs(next(t["pass"] for t in p["tests"] if t["test"] == name), want, (change, name))
        self.assertEqual(p["out_of"], 7)                                    # two tests need the cash flow
        self.assertIsNone(A.piotroski(self.years()[:1]))

    def test_altman(self):
        """Working capital 20, retained earnings 50, operating income 15 and sales of 101 on assets of 200; liabilities
        of 120, equity of 80, market value 300. Z = 0.12 + 0.35 + 0.2475 + 1.5 + 0.505."""
        y = period({"revenue": 101.0, "operatingIncome": 15.0, "ebit": 45.0},
                   {"totalAssets": 200.0, "totalLiabilities": 120.0, "totalStockholdersEquity": 80.0,
                    "totalCurrentAssets": 60.0, "totalCurrentLiabilities": 40.0, "retainedEarnings": 50.0})
        y["label"] = "FY2025"
        for cap, z, zone in ((300.0, 2.7225, "grey"), (400.0, 3.2225, "safe"), (100.0, 1.7225, "distress")):
            a = A.altman(y, cap)
            self.assertAlmostEqual(a["z"], z)
            self.assertEqual(a["z_zone"], zone)
            self.assertAlmostEqual(a["z_double_prime"], 0.656 + 0.815 + 0.504 + 0.7)
            self.assertEqual(a["z2_zone"], "safe")

    def test_return_on_invested_capital(self):
        """Operating income of 100 less 20% tax, on debt 200 + equity 500 - cash 100."""
        y = period({"operatingIncome": 100.0, "incomeBeforeTax": 90.0, "incomeTaxExpense": 18.0, "netIncome": 72.0},
                   {"totalDebt": 200.0, "totalStockholdersEquity": 500.0, "cashAndShortTermInvestments": 100.0})
        self.assertAlmostEqual(y["roic"], 80 / 600)
        self.assertAlmostEqual(y["roe"], 72 / 500)

    def test_the_capm_rate(self):
        """The 10-year Treasury yield plus beta times the equity risk premium, to 0.1%, kept within 7 to 13%."""
        rates = {"date": "2026-12-21", "points": {"now": {"10Y": 0.042}}}
        for beta, raw, rate, clamped in ((1.1, 0.0926, 0.093, False), (None, 0.088, 0.088, False),
                                         (2.5, 0.157, 0.13, True), (0.3, 0.0558, 0.07, True)):
            c = M.capm_rate(rates, 0.046, beta)
            self.assertAlmostEqual(c["raw"], raw)
            self.assertEqual((c["rate"], c["clamped"]), (rate, clamped), beta)
        self.assertIsNone(M.capm_rate(None, 0.046, 1.1))
        self.assertIsNone(M.capm_rate(rates, None, 1.1))


if __name__ == "__main__":
    unittest.main()

"""
Offline tests of the corrections in method 2.1.0, each against figures worked out by hand from the inputs:

  - statements in another currency than the price (ADRs) are converted at FMP's exchange rate, the multiple history
    uses each day's rate, and without a rate nothing that mixes two currencies is computed;
  - companies that report every six months get a TTM of two half-years, and interim periods that do not add up to
    twelve months give no TTM;
  - payment networks and asset managers are fee-based, card lenders and managers that own an insurer are lenders;
  - a 0 FMP filled in does not hide the figure under another field name, and a 0 among non-zero years is missing;
  - a bank's revenue is net of interest expense, and the measures that mean little for a lender are listed;
  - industrial companies with a captive finance arm get no DCF, no EV multiple and no Altman Z.

    python -m unittest discover -s tests
"""
from __future__ import annotations

import contextlib
import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import analyze as A  # noqa: E402
import facts as F  # noqa: E402
import facts_report as R  # noqa: E402
import fake_fmp  # noqa: E402
from test_facts import judgements, validate  # noqa: E402
from test_facts_report import untranslated  # noqa: E402

RATE = fake_fmp.JPYUSD[0]   # USD per JPY today


def run(sym, *argv, **patches):
    """(fa-2.0 document, report) of one offline company; patches: module attributes of analyze to replace."""
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(A, "FMPClient", fake_fmp.FakeClient))
        if patches:
            stack.enter_context(mock.patch.multiple(A, **patches))
        return A.run(A.parse_args([sym, "--peers", "none", *argv]))


def close_on(sym, day):
    """The fake's close on or before `day`."""
    return [p for d, p in fake_fmp.SCENARIOS[sym]["prices"] if d <= day][-1]


def rate_on(day, history=fake_fmp.JPYUSD[1]):
    return [v for d, v in history if d <= day][-1]


class Checked(unittest.TestCase):
    def well_formed(self, doc, report):
        self.assertEqual(validate(doc), [])
        self.assertEqual(judgements(doc), [])
        self.assertEqual(untranslated(report, doc), [])   # the page has a Chinese text for every line


# ---------------------------------------------------------------------------- currencies
class ForeignCurrency(Checked):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.report = run("ADRX")
        cls.raw = fake_fmp.SCENARIOS["ADRX"]

    def test_every_amount_is_in_the_price_currency(self):
        d, inc = self.doc, self.raw["inc"]
        self.well_formed(d, self.report)
        self.assertEqual(d["data_quality"]["fx"], {"from": "JPY", "to": "USD", "rate": RATE,
                                                   "date": fake_fmp.TODAY.isoformat(), "history": True})
        self.assertIsNone(d["data_quality"]["currency_mismatch"])
        self.assertEqual(d["company"]["statement_currency"], "USD")
        self.assertEqual(set(d["statements"]["currency"]), {"USD"})
        for k, src in (("revenue", "revenue"), ("net_income", "netIncome"), ("eps_diluted", "epsDiluted")):
            for got, row in zip(d["statements"][k], inc):
                self.assertAlmostEqual(got / (row[src] * RATE), 1, places=12, msg=k)
        self.assertEqual(d["statements"]["shares_diluted"], [r["weightedAverageShsOutDil"] for r in inc])
        # growth is growth in yen: one rate for every year
        self.assertAlmostEqual(d["growth"]["cagr"]["revenue"], (inc[-1]["revenue"] / inc[0]["revenue"]) ** 0.25 - 1)

    def test_multiples_divide_dollars_by_dollars(self):
        d, last = self.doc, self.raw["inc"][-1]
        mcap = self.raw["profile"]["marketCap"]
        self.assertAlmostEqual(d["valuation"]["now"]["pe"], mcap / (last["netIncome"] * RATE))
        bs = self.raw["bs"][-1]
        ev = mcap + (bs["totalDebt"] - bs["cashAndShortTermInvestments"]) * RATE
        self.assertAlmostEqual(d["company"]["enterprise_value"] / ev, 1, places=12)
        self.assertAlmostEqual(d["valuation"]["now"]["ev_ebitda"], ev / (last["ebitda"] * RATE))

    def test_the_history_uses_each_days_rate(self):
        """P/E at a fiscal year end = that day's close / (that year's yen EPS x that day's rate)."""
        h = self.doc["valuation"]["history"]
        for day, pe, row in zip(h["date"], h["pe"], self.raw["inc"]):
            want = close_on("ADRX", day) / (row["epsDiluted"] * rate_on(day))
            self.assertAlmostEqual(pe / want, 1, places=9, msg=day)
        self.assertEqual(self.doc["valuation"]["forward_band"]["status"], "ok")

    def test_the_analysts_figures_are_converted_too(self):
        est = sorted(self.raw["est"], key=lambda e: e["date"])
        rows = self.doc["consensus"]["estimates"]
        for row, e in zip(rows, est):
            self.assertAlmostEqual(row["eps_avg"], e["epsAvg"] * RATE)
            self.assertAlmostEqual(row["revenue_avg"], e["revenueAvg"] * RATE)
            self.assertEqual(row["analysts"], e["numAnalystsEps"])
            self.assertAlmostEqual(row["pe_on_fy_eps"], self.raw["profile"]["price"] / (e["epsAvg"] * RATE))

    def test_the_dcf_is_per_share_in_dollars(self):
        dcf, inc, cf = self.doc["models"]["dcf"], self.raw["inc"][-1], self.raw["cf"][-1]
        start = cf["freeCashFlow"] - cf["stockBasedCompensation"] + inc["interestExpense"] * 0.82   # taxed at 18%
        self.assertAlmostEqual(dcf["inputs"]["fcf_start"] / (start * RATE), 1, places=12)
        i = dcf["inputs"]
        want = A.dcf_value(i["fcf_start"], i["growth_1_5"], i["terminal_growth"], i["discount_rate"]["value"],
                           i["net_debt"], 0.0, i["shares"])["per_share"]
        self.assertAlmostEqual(dcf["value_per_share"], want)
        self.assertEqual(i["shares"], self.raw["profile"]["marketCap"] / self.raw["profile"]["price"])

    def test_the_report_says_what_was_converted(self):
        self.assertIn(f"in USD, converted from JPY", self.report)
        self.assertIn(f"converted to USD at today's rate, {RATE:.6g} USD per JPY", self.report)
        self.assertIn("The multiple history uses each day's rate.", self.report)

    def test_a_pair_fmp_lists_the_other_way_round(self):
        inverse = {"USDJPY": (1 / RATE, [(d, 1 / v) for d, v in fake_fmp.JPYUSD[1]])}
        with mock.patch.dict(fake_fmp.FX, inverse, clear=True):
            doc, _ = run("ADRX")
        self.assertAlmostEqual(doc["data_quality"]["fx"]["rate"], RATE)
        self.assertAlmostEqual(doc["valuation"]["now"]["pe"], self.doc["valuation"]["now"]["pe"])
        for a, b in zip(doc["valuation"]["history"]["pe"], self.doc["valuation"]["history"]["pe"]):
            self.assertAlmostEqual(a, b)

    def test_without_daily_rates_the_history_uses_todays(self):
        with mock.patch.dict(fake_fmp.FX, {"JPYUSD": (RATE, [])}):
            doc, report = run("ADRX")
        self.assertFalse(doc["data_quality"]["fx"]["history"])
        self.assertIn("FMP had no daily rates: the multiple history uses today's rate too.", report)
        h = doc["valuation"]["history"]
        for day, pe, row in zip(h["date"], h["pe"], self.raw["inc"]):
            self.assertAlmostEqual(pe, close_on("ADRX", day) / (row["epsDiluted"] * RATE), places=9)
        self.assertAlmostEqual(doc["valuation"]["now"]["pe"], self.doc["valuation"]["now"]["pe"])

    def test_without_a_rate_nothing_mixes_two_currencies(self):
        with mock.patch.dict(fake_fmp.FX, clear=True):
            doc, report = run("ADRX")
        self.well_formed(doc, report)
        dq, v, m = doc["data_quality"], doc["valuation"], doc["models"]
        self.assertEqual((dq["fx"], dq["currency_mismatch"]), (None, {"statements": "JPY", "price": "USD"}))
        self.assertTrue(any(e.startswith("exchange rate JPY/USD") for e in dq["errors"]), dq["errors"])
        self.assertEqual(set(v["now"].values()), {None})
        self.assertEqual(doc["company"]["enterprise_value"], None)
        self.assertEqual((v["vs_own_history"]["status"], v["forward_band"]["status"], v["history"]["pe"]),
                         ("no_fx_rate", "no_fx_rate", []))
        self.assertEqual((v["forward"]["pe_fy1"], v["forward"]["pe_ntm"], v["forward"]["ev_ebitda_ntm"]),
                         (None, None, None))
        self.assertEqual({e["pe_on_fy_eps"] for e in doc["consensus"]["estimates"]}, {None})
        self.assertEqual((m["dcf"]["status"], m["reverse_dcf"]["status"]), ("no_fx_rate", "no_dcf"))
        self.assertIsNone(m["altman"]["z"])           # market cap over liabilities would mix the two
        self.assertIsNotNone(m["altman"]["z2"])       # balance-sheet ratios only
        self.assertEqual(doc["statements"]["currency"][-1], "JPY")
        self.assertIn("and FMP has no exchange rate: the multiples, yields, multiple history, DCF and Altman Z are "
                      "not computed; Altman Z'' does not use the price and is.", report)
        # the forward multiples' n/a and the peer table's own row say why, and mix nothing
        self.assertIn("n/a = the statements are in another currency than the price and FMP has no exchange rate, so "
                      "no multiple is computed.", report)
        self.assertNotIn("zero or negative (or missing)", report)
        self.assertIn("The statements are in another currency than the price and FMP has no exchange rate, so the "
                      "fiscal-year-end history is not comparable.", report)
        own = R.own_row(doc)
        self.assertEqual((own["pe"], own["ev_ebitda"], own["ps"], own["p_fcf"]), (None, None, None, None))
        self.assertEqual(own["market_cap"], doc["company"]["market_cap"])

    def test_which_currency_the_estimates_are_in(self):
        """Every year already reported decides (the median), and only a rate far from 1 can tell the two apart."""
        def year(d, rev, eps, **kw):
            return {"date": d, "revenue": rev, "eps": eps, **kw}
        yen = [year("2024-12-31", 1000.0, 10.0), year("2025-12-31", 1100.0, 11.0)]
        est = [{"date": "2024-12-31", "revenueAvg": 1010.0, "epsAvg": 10.2},
               {"date": "2025-12-31", "revenueAvg": 1150.0, "epsAvg": 11.5},   # 5% above: estimates moved on
               {"date": "2026-12-31", "revenueAvg": 1250.0, "epsAvg": 12.5}]
        in_usd = [dict(e, revenueAvg=e["revenueAvg"] * 0.0065, epsAvg=e["epsAvg"] * 0.0065) for e in est]

        def both(c):
            return {"amounts": c, "eps": c}
        self.assertEqual(A.estimates_in(est, yen, 0.0065), both("statements"))
        self.assertEqual(A.estimates_in(in_usd, yen, 0.0065), both("price"))
        self.assertEqual(A.estimates_in(est[2:], yen, 0.0065), both("statements"))   # no reported year to compare
        # Alibaba (CNY 0.14): revenue in yuan, EPS in dollars per ADR
        mixed = [dict(e, epsAvg=e["epsAvg"] * 0.14) for e in est]
        self.assertEqual(A.estimates_in(mixed, yen, 0.14), {"amounts": "statements", "eps": "price"})
        # with no EPS to compare, the EPS follows the revenue
        self.assertEqual(A.estimates_in([{k: v for k, v in e.items() if k != "epsAvg"} for e in in_usd], yen, 0.0065),
                         both("price"))
        # Unilever (EUR 1.089): estimates 4-8% above reported revenue are still euros
        self.assertEqual(A.estimates_in([dict(e, revenueAvg=e["revenueAvg"] * 1.08) for e in est], yen, 1.089),
                         both("statements"))
        # Royal Bank of Canada (CAD 0.70): analysts forecast net revenue, FMP's revenue is gross
        bank = [year("2025-10-31", 100.0, 14.09, revenue_net=55.0, revenue_form="gross")]
        self.assertEqual(A.estimates_in([{"date": "2025-10-31", "revenueAvg": 56.0, "epsAvg": 14.10}], bank, 0.701),
                         both("statements"))
        # Toyota (JPY): FMP's estimates are in yen; a dollar set would be at the rate
        self.assertEqual(A.estimates_in([{"date": "2025-10-31", "revenueAvg": 56.0 * 0.0065, "epsAvg": 14.1 * 0.0065}],
                                        bank, 0.0065), both("price"))

    def test_only_the_figures_in_the_statement_currency_are_converted(self):
        row = {"date": "2026-12-31", "revenueAvg": 100.0, "ebitdaLow": 50.0, "epsAvg": 2.0, "epsHigh": 3.0,
               "numAnalystsEps": 12, "numAnalystsRevenue": 10}
        self.assertEqual(A.convert_estimates([row], 0.5, ["amounts"])[0],
                         dict(row, revenueAvg=50.0, ebitdaLow=25.0))
        self.assertEqual(A.convert_estimates([row], 0.5)[0],
                         dict(row, revenueAvg=50.0, ebitdaLow=25.0, epsAvg=1.0, epsHigh=1.5))
        self.assertEqual(A.convert_estimates([row], 0.5, [])[0], row)

    def test_the_history_keeps_the_quoted_close(self):
        h = self.doc["valuation"]["history"]
        self.assertEqual(h["price"], [close_on("ADRX", d) for d in h["date"]])

    def test_a_peer_in_another_currency_is_converted(self):
        doc, _ = run("QUAL", "--peers", "ADRX")
        peer = doc["peers"][0]
        self.assertEqual((peer["symbol"], peer["status"]), ("ADRX", "ok"))
        self.assertAlmostEqual(peer["pe"], self.doc["valuation"]["now"]["pe"])
        self.assertAlmostEqual(peer["ev_ebitda"], self.doc["valuation"]["now"]["ev_ebitda"])
        with mock.patch.dict(fake_fmp.FX, clear=True):
            doc, _ = run("QUAL", "--peers", "ADRX")
        peer = doc["peers"][0]
        self.assertEqual((peer["pe"], peer["ev_ebitda"], peer["market_cap"]), (None, None, None))
        self.assertIsNotNone(peer["operating_margin"])   # a ratio of one currency


# ---------------------------------------------------------------------------- TTM
def interim(dates, revenue, net_income=None):
    """Interim income and cash-flow rows and a balance sheet at the last date."""
    inc = [{"date": d, "reportedCurrency": "USD", "revenue": r, "netIncome": (net_income or {}).get(d, r / 10),
            "weightedAverageShsOutDil": 100.0} for d, r in zip(dates, revenue)]
    cf = [{"date": d, "operatingCashFlow": r / 5, "capitalExpenditure": -r / 20} for d, r in zip(dates, revenue)]
    return inc, cf, [{"date": dates[-1], "totalAssets": 500.0, "totalLiabilities": 300.0}]


class TrailingTwelveMonths(Checked):
    def test_four_quarters(self):
        inc, cf, bs = interim(["2025-12-27", "2026-03-28", "2026-06-27", "2026-09-26"], [140.0, 110.0, 105.0, 115.0])
        t = A.build_ttm(inc, cf, bs)
        self.assertEqual((t["revenue"], t["ttm_basis"], t["date"]), (470.0, "quarters", "2026-09-26"))
        self.assertEqual(t["ocf"], 94.0)

    def test_two_half_years(self):
        """Rio Tinto: FMP lists H2 2024, H1 2025, H2 2025 and H1 2026 as quarters; the TTM is the last two."""
        inc, cf, bs = interim(["2024-12-31", "2025-06-30", "2025-12-31", "2026-06-30"], [26.86, 26.87, 30.65, 31.02])
        t = A.build_ttm(inc, cf, bs)
        self.assertEqual(t["ttm_basis"], "half_years")
        self.assertAlmostEqual(t["revenue"], 30.65 + 31.02)
        self.assertAlmostEqual(t["net_income"], 3.065 + 3.102)
        inc, cf, bs = interim(["2024-12-31", "2025-06-30", "2025-12-31", "2026-06-30"], [10.9, 9.42, 10.41, 9.18])
        self.assertAlmostEqual(A.build_ttm(inc, cf, bs)["revenue"], 10.41 + 9.18)   # Diageo: June fiscal year

    def test_periods_that_are_not_twelve_months_give_none(self):
        missing_q = ["2025-09-30", "2025-12-31", "2026-03-31", "2026-09-30"]   # no June quarter
        irregular = ["2025-06-30", "2025-12-31", "2026-03-31", "2026-06-30"]   # halves, then two quarters
        for dates in (missing_q, irregular, ["2026-06-30"], []):
            inc, cf, bs = interim(dates, [1.0] * len(dates)) if dates else ([], [], [])
            self.assertIsNone(A.build_ttm(inc, cf, bs), dates)
        inc, cf, bs = interim(["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"], [1.0] * 4)
        cf[1]["date"] = "2026-01-31"   # the cash flows of another period
        self.assertIsNone(A.build_ttm(inc, cf, bs))

    def test_a_quarter_dated_a_few_days_apart_in_the_two_statements(self):
        """Ares: FMP dates Q1 2026 March 27 in the income statement and March 31 in the cash-flow statement."""
        inc, cf, bs = interim(["2025-06-30", "2025-09-30", "2025-12-31", "2026-03-27"], [1.0, 2.0, 3.0, 4.0])
        cf[-1]["date"] = "2026-03-31"
        self.assertEqual(A.build_ttm(inc, cf, bs)["ocf"], 2.0)

    def test_sixteen_week_quarters(self):
        """Kroger: 16-week Q1, 12-week Q2-Q4 (gaps 84, 112, 84); Costco: 16-week Q4."""
        for dates in (["2025-11-08", "2026-01-31", "2026-05-23", "2026-08-15"],
                      ["2025-08-31", "2025-11-23", "2026-02-15", "2026-05-10"]):
            inc, cf, bs = interim(dates, [10.0, 11.0, 12.0, 13.0])
            t = A.build_ttm(inc, cf, bs)
            self.assertEqual((t["ttm_basis"], t["revenue"]), ("quarters", 46.0), dates)
        inc, cf, bs = interim(["2025-06-30", "2025-10-31", "2026-02-28", "2026-06-30"], [1.0] * 4)   # 4-month gaps
        self.assertIsNone(A.build_ttm(inc, cf, bs))

    def test_a_half_year_reporter_end_to_end(self):
        doc, report = run("HALF")
        self.well_formed(doc, report)
        halves = fake_fmp.SCENARIOS["HALF"]["quarters"]["income-statement"][-2:]
        self.assertEqual((doc["periods"]["ttm_basis"], doc["periods"]["valuation_basis"]), ("half_years", "TTM"))
        self.assertAlmostEqual(doc["ttm"]["revenue"], sum(h["revenue"] for h in halves))
        mcap = fake_fmp.SCENARIOS["HALF"]["profile"]["marketCap"]
        self.assertAlmostEqual(doc["valuation"]["now"]["pe"], mcap / sum(h["netIncome"] for h in halves))
        self.assertIn(" (two half-years). Valuation uses TTM figures.", report)
        self.assertEqual(run("QTRS")[0]["periods"]["ttm_basis"], "quarters")
        self.assertIsNone(run("QUAL")[0]["periods"]["ttm_basis"])


# ---------------------------------------------------------------------------- company kind
def last_year(revenue=100.0, interest_income=0.0, liabilities=60.0, assets=100.0, receivables=5.0):
    return {"revenue": revenue, "interest_income": interest_income, "total_liabilities": liabilities,
            "total_assets": assets, "net_receivables": receivables}


class CompanyKind(unittest.TestCase):
    def kind(self, industry, sector="Financial Services", **last):
        return A.company_kind({"sector": sector, "industry": industry}, last_year(**last))

    def test_payment_networks_and_asset_managers_earn_fees(self):
        credit, am = "Financial - Credit Services", "Asset Management"
        # FMP's figures (latest fiscal year): interest income / revenue, total liabilities / total assets
        cases = {"V": (credit, 0.00, 0.62, "fee_financial"), "MA": (credit, 0.00, 0.86, "fee_financial"),
                 "PYPL": (credit, 0.02, 0.75, "fee_financial"), "GPN": (credit, 0.02, 0.55, "fee_financial"),
                 "AXP": (credit, 0.32, 0.89, "financial"), "COF": (credit, 0.85, 0.83, "financial"),
                 "SYF": (credit, 1.18, 0.86, "financial"), "BLK": (am, 0.03, 0.64, "fee_financial"),
                 "BX": (am, 0.03, 0.54, "fee_financial"), "TROW": (am, 0.07, 0.16, "fee_financial"),
                 "KKR": (am, 0.17, 0.80, "financial"), "APO": (am, 0.00, 0.91, "financial"),
                 "AMP": (am, 0.19, 0.97, "financial")}
        for sym, (industry, ii, tl, want) in cases.items():
            self.assertEqual(self.kind(industry, interest_income=100 * ii, liabilities=100 * tl), want, sym)
        self.assertEqual(self.kind(credit, revenue=None), "financial")   # no revenue: treated as a lender
        # FMP leaves interestIncome at 0 for lenders that book finance charges as revenue: the receivables tell
        self.assertEqual(self.kind(credit, receivables=85.0), "financial")      # Enova
        self.assertEqual(self.kind(credit, receivables=None), "financial")      # nothing to go by
        self.assertEqual(self.kind(am, receivables=4.0), "fee_financial")       # Franklin Resources

    def test_the_other_kinds_are_unchanged(self):
        self.assertEqual(self.kind("Banks - Diversified", interest_income=65.0), "financial")
        self.assertEqual(self.kind("Insurance - Property & Casualty"), "financial")
        self.assertEqual(self.kind("Financial - Data & Stock Exchanges", liabilities=147.0), "fee_financial")
        self.assertEqual(self.kind("Insurance - Brokers"), "fee_financial")
        self.assertEqual(self.kind("REIT - Mortgage", sector="Real Estate"), "financial")
        self.assertEqual(self.kind("REIT - Industrial", sector="Real Estate"), "reit")
        self.assertEqual(self.kind("Regulated Electric", sector="Utilities"), "utility")
        self.assertEqual(self.kind("Software - Application", sector="Technology"), "general")
        self.assertEqual(self.kind("Information Technology Services", sector="Technology"), "general")   # FI, FIS


# ---------------------------------------------------------------------------- zeros FMP filled in
def annual(years, retained=None, dividends=None):
    """Minimal annual rows (oldest first): balance sheets with retainedEarnings[i], cash flows with dividends[i]."""
    inc, bs, cf = [], [], []
    for i, fy in enumerate(years):
        d = f"{fy}-12-31"
        inc.append({"date": d, "fiscalYear": str(fy), "reportedCurrency": "USD", "revenue": 100.0 + i,
                    "netIncome": 10.0, "ebit": 15.0, "weightedAverageShsOutDil": 10.0, "epsDiluted": 1.0})
        bs.append({"date": d, "fiscalYear": str(fy), "totalAssets": 200.0, "totalLiabilities": 120.0,
                   "totalStockholdersEquity": 80.0, "totalCurrentAssets": 60.0, "totalCurrentLiabilities": 40.0,
                   "retainedEarnings": (retained or [50.0] * len(years))[i]})
        cf.append({"date": d, "fiscalYear": str(fy), "operatingCashFlow": 12.0,
                   **((dividends or [{}] * len(years))[i])})
    return inc, bs, cf


class FilledInZeros(Checked):
    def test_a_zero_does_not_hide_another_fields_figure(self):
        self.assertEqual(A.num({"a": 0, "b": -5}, "a", "b"), -5.0)
        self.assertEqual(A.num({"a": 0, "b": None}, "a", "b"), 0.0)
        self.assertEqual(A.num({"a": None}, "a"), None)
        self.assertEqual(A.num({"a": True, "b": 0.0, "c": 3}, "a", "b", "c"), 3.0)
        # Realty Income FY2021-24: commonDividendsPaid 0, the dividends in netDividendsPaid
        years = A.build_years(*annual([2023, 2024], dividends=[
            {"commonDividendsPaid": 0, "netDividendsPaid": -2111793000.0},
            {"commonDividendsPaid": 0, "netDividendsPaid": -2699482000.0}]))
        self.assertEqual([y["dividends"] for y in years], [2111793000.0, 2699482000.0])
        # Boeing: no common dividend; netDividendsPaid is its preferred dividends
        years = A.build_years(*annual([2025], dividends=[
            {"commonDividendsPaid": 0, "netDividendsPaid": -87e6, "preferredDividendsPaid": -87e6}]))
        self.assertEqual(years[0]["dividends"], 0.0)
        years = A.build_years(*annual([2025], dividends=[{"commonDividendsPaid": -5e6, "netDividendsPaid": -9e6}]))
        self.assertEqual(years[0]["dividends"], 5e6)

    def test_a_zero_among_years_that_are_not_zero_is_missing(self):
        """Deere FY2026: retainedEarnings 0 after 56.4B and 59.7B; Altman Z then has no input rather than a wrong
        one."""
        years = A.build_years(*annual([2024, 2025, 2026], retained=[56.4e9, 59.7e9, 0.0]))
        self.assertEqual([y["retained_earnings"] for y in years], [56.4e9, 59.7e9, None])
        self.assertEqual(years[-1]["suspect_zeros"], ["retained_earnings"])
        self.assertIsNone(A.altman(years[-1], 1e9))
        self.assertIsNotNone(A.altman(years[-2], 1e9))
        years = A.build_years(*annual([2024, 2025], retained=[0.0, 0.0]))   # 0 in every year: kept
        self.assertEqual([y["retained_earnings"] for y in years], [0.0, 0.0])
        self.assertEqual([y["suspect_zeros"] for y in years], [[], []])

    def test_the_document_lists_them(self):
        bs = copy.deepcopy(fake_fmp.SCENARIOS["QUAL"]["bs"])
        bs[-1]["retainedEarnings"] = 0
        with mock.patch.dict(fake_fmp.SCENARIOS["QUAL"], bs=bs):
            doc, report = run("QUAL")
        self.well_formed(doc, report)
        last = f"FY{fake_fmp.LAST_FY}"
        self.assertEqual(doc["data_quality"]["suspect_zeros"], [{"period": last, "field": "retained_earnings"}])
        self.assertEqual(doc["models"]["altman"]["status"], "unavailable")
        self.assertIn(f"- FMP gives 0 for retained_earnings ({last}) while other periods are not 0: treated as "
                      f"missing.", report)


# ---------------------------------------------------------------------------- banks
class Lenders(Checked):
    def test_net_revenue_of_one_period(self):
        self.assertEqual(A.lender_revenue(100.0, 65.0, 30.0), (70.0, "gross"))   # JPM-like: gross in FMP
        self.assertEqual(A.lender_revenue(100.0, 118.0, 30.0), (100.0, "net"))   # SYF-like: already net in FMP
        self.assertEqual(A.lender_revenue(100.0, 3.0, 1.0), (100.0, None))       # a little interest income
        self.assertEqual(A.lender_revenue(100.0, None, 30.0), (100.0, None))     # insurers: none
        self.assertEqual(A.lender_revenue(100.0, 65.0, 0.0), (100.0, None))      # nothing to net

    def test_every_period_ends_up_net(self):
        def year(rev, ii, ie):
            y = {"revenue": rev, "interest_income": ii, "interest_expense": ie, "net_income": 10.0}
            y["revenue_net"], y["revenue_form"] = A.lender_revenue(rev, ii, ie)
            for k in ("gross_profit", "operating_income", "ebitda", "ebit", "fcf", "rnd", "equity", "total_assets",
                      "tax", "pretax_income", "debt", "cash", "current_assets", "current_liabilities", "inventory",
                      "ocf", "sbc", "capex", "eps", "shares"):
                y.setdefault(k, None)
            return y
        years = [year(100.0, 65.0, 30.0), year(110.0, 70.0, 30.0), year(120.0, 80.0, 40.0)]
        ttm, changed = A.to_net_revenue(years, year(130.0, 85.0, 45.0))
        self.assertTrue(changed)
        self.assertEqual([y["revenue"] for y in years], [70.0, 80.0, 80.0])
        self.assertEqual(ttm["revenue"], 85.0)
        self.assertAlmostEqual(years[-1]["revenue_yoy"], 0.0)
        # a year below its interest income (Ally FY2025, Synchrony, Bread: net already, or gross with negative other
        # revenue) and a year with little interest income: FMP's revenue stays in every year
        for other in (year(90.0, 95.0, 30.0), year(100.0, 5.0, 3.0)):
            mixed = [year(100.0, 65.0, 30.0), other]
            self.assertEqual(A.to_net_revenue(mixed, None), (None, False))
            self.assertEqual([y["revenue"] for y in mixed], [100.0, other["revenue"]])
        ttm, changed = A.to_net_revenue([year(100.0, 65.0, 30.0)], year(100.0, 5.0, 3.0))
        self.assertEqual((ttm, changed), (None, True))   # a TTM on another basis is dropped

    def test_a_ttm_nets_quarter_by_quarter(self):
        """Goldman Sachs: FMP's Q1 2026 revenue is already net (below its interest income), the others gross."""
        inc, cf, bs = interim(["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"], [30.12, 17.23, 38.43, 37.70])
        for r, ii, ie in zip(inc, (20.38, 20.64, 22.05, 22.79), (16.67, 17.08, 18.09, 19.02)):
            r.update(interestIncome=ii, interestExpense=ie)
        t = A.build_ttm(inc, cf, bs)
        self.assertEqual(t["revenue_form"], "gross")
        self.assertAlmostEqual(t["revenue_net"], (30.12 - 16.67) + 17.23 + (38.43 - 18.09) + (37.70 - 19.02))
        # Capital One: FMP leaves one quarter's interest income at 0; it is netted like the others
        inc[1].update(revenue=33.0, interestIncome=0)
        t = A.build_ttm(inc, cf, bs)
        self.assertAlmostEqual(t["revenue_net"], (30.12 - 16.67) + (33.0 - 17.08) + (38.43 - 18.09) + (37.70 - 19.02))

    def test_a_bank_end_to_end(self):
        doc, report = run("LEND")
        self.well_formed(doc, report)
        c, inc = doc["company"], fake_fmp.SCENARIOS["LEND"]["inc"]
        self.assertEqual((c["kind"], c["revenue_basis"]), ("financial", "net_of_interest_expense"))
        for got, row in zip(doc["statements"]["revenue"], inc):
            self.assertAlmostEqual(got, row["revenue"] - row["interestExpense"])
        mcap = fake_fmp.SCENARIOS["LEND"]["profile"]["marketCap"]
        self.assertAlmostEqual(doc["valuation"]["now"]["ps"], mcap / (inc[-1]["revenue"] - inc[-1]["interestExpense"]))
        for m in ("current_ratio", "interest_coverage", "net_debt", "enterprise_value", "roic", "piotroski", "dcf"):
            self.assertIn(m, c["not_meaningful"])
        self.assertIn("Revenue is net of interest expense", report)
        bank, _ = run("BANK")   # FMP gives no interest income for it: revenue as reported
        self.assertEqual(bank["company"]["revenue_basis"], "reported")

    def test_a_bank_peer_on_the_same_basis(self):
        doc, _ = run("QUAL", "--peers", "LEND")
        inc = fake_fmp.SCENARIOS["LEND"]["inc"][-1]
        self.assertAlmostEqual(doc["peers"][0]["ps"], fake_fmp.SCENARIOS["LEND"]["profile"]["marketCap"]
                               / (inc["revenue"] - inc["interestExpense"]))


# ---------------------------------------------------------------------------- captive finance
class Insurers(Checked):
    def test_an_insurer_keeps_its_leverage_and_interest_cover(self):
        """A lender's interest expense is a cost of sales; an insurer's is on its own notes."""
        insurer = copy.deepcopy(fake_fmp.SCENARIOS["BANK"])
        insurer["profile"]["industry"] = "Insurance - Property & Casualty"
        with mock.patch.dict(fake_fmp.SCENARIOS, {"BANK": insurer}):
            doc, report = run("BANK")
        self.well_formed(doc, report)
        nm = doc["company"]["not_meaningful"]
        self.assertEqual(doc["company"]["kind"], "financial")
        self.assertFalse({"interest_coverage", "debt_to_equity"} & set(nm), nm)
        self.assertTrue({"net_debt", "enterprise_value", "dcf", "altman"} <= set(nm), nm)
        lender, _ = run("BANK")
        self.assertTrue({"interest_coverage", "debt_to_equity"} <= set(lender["company"]["not_meaningful"]))


class CaptiveFinance(Checked):
    def test_the_listed_companies(self):
        self.assertTrue({"F", "GM", "TM", "HMC", "DE", "CAT", "CNH", "PCAR", "HOG"} <= A.CAPTIVE_FINANCE)

    def test_no_dcf_ev_multiple_or_altman(self):
        doc, report = run("QUAL", CAPTIVE_FINANCE=frozenset({"QUAL"}))
        self.well_formed(doc, report)
        c, v, m = doc["company"], doc["valuation"], doc["models"]
        self.assertEqual((c["kind"], c["captive_finance"]), ("general", True))
        self.assertEqual(c["not_meaningful"], F.CAPTIVE_NOT_MEANINGFUL)
        self.assertEqual((m["dcf"]["status"], m["reverse_dcf"]["status"], m["altman"]["status"]),
                         ("skipped_captive_finance", "no_dcf", "not_meaningful"))
        self.assertEqual((v["forward_band"]["ev_ebitda"]["status"], v["forward"]["ev_ebitda_ntm"]),
                         ("not_applicable", None))
        self.assertEqual(v["forward_band"]["pe"]["status"], "ok")   # the P/E is the company's
        self.assertIn("**Captive finance arm:**", report)
        # the report gives the arm as the reason, and shows no EV/EBITDA it did not compute
        self.assertNotIn("| EV/EBITDA | next-12-month EBITDA", report)
        self.assertIn("No forward EV/EBITDA distribution: EV multiples are not meaningful for a company with a "
                      "captive finance arm (the arm's borrowing is in the enterprise value).", report)
        self.assertIn("(Altman Z is not meaningful for a company with a captive finance arm", report)
        self.assertNotIn("no net debt or share count", report)
        self.assertNotIn("built for industrial companies", report)
        plain, _ = run("QUAL")
        self.assertEqual((plain["company"]["captive_finance"], plain["models"]["dcf"]["status"]), (False, "ok"))


if __name__ == "__main__":
    unittest.main()

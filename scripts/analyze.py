#!/usr/bin/env python3
"""
Fundamental analysis of one stock from FMP financial statements: the facts and the standard models.

All arithmetic happens here so the model only has to interpret the numbers. Ratios are computed from the raw
income / balance-sheet / cash-flow statements, so the analysis works on FMP plans that only include annual
fundamentals. The result is one document, fa-2.0 (facts.py, contracts/fa-2.0.schema.json): statements and ratios,
the last quarters and ten years (history.py), revenue by business and by region (segments.py), links to the SEC
filings (filings.py), multiples against their own history and the industry, the analysts' consensus and the standard
models (Piotroski, Altman, DCF, reverse DCF). It holds no score, flag, price level or price target: decisions are
left to the user or the decision engine.

Usage:
  python analyze.py AAPL
  python analyze.py AAPL --peers MSFT,GOOGL,AMZN --json aapl.json
  python analyze.py AAPL --discount 0.10 --growth 0.06 --fcf-base avg3
  python analyze.py AAPL --macro

Options:
  --years N          fiscal years of history to request (default 5; Starter plan = 5)
  --peers LIST       comma-separated peer tickers, or "none" (default: FMP stock-peers, topped up from the industry)
  --max-peers N      max auto peers (default 5)
  --discount R       DCF discount rate (default: CAPM = 10Y Treasury + beta x US equity risk
                     premium, kept within 7-13%; 0.09 if rates data is unavailable)
  --terminal G       DCF terminal growth (default 0.025)
  --growth G         DCF growth for years 1-5 (default: historical revenue CAGR, clamped 0-15%)
  --fcf-base MODE    the DCF's starting cash flow: usual = the latest period's with capex at its average share of
                     revenue (default), latest = the same with that period's own capex, avg3 = the average of the
                     last 3 fiscal years
  --no-ttm           skip trailing-twelve-month data and the last quarters (saves 3 API calls)
  --macro            add the rates & macro backdrop (Treasury curve, Fed funds, CPI, jobs, key releases,
                     and the stock's returns against its industry, sector and the S&P 500)
  --no-market        skip Treasury / industry / sector data (fixed 9% discount, no industry and sector P/E;
                     cannot be combined with --macro)
  --json PATH        also write the fa-2.0 document to a file
  --facts PATH       the same (kept for tools that pass it)
  --refresh          ignore the local cache

Kept for one version: --contract PATH writes the fa-2.0 document as well (the fa-1.1 contract was removed in
v2.0); --iv and --no-insider are accepted and ignored. Each prints a note to stderr.

stdout is the markdown report alone (facts_report.py); notes go to stderr. Exit codes: 0 ok; 1 FMP error, a
ticker that cannot be analysed, a --peers entry that is not a US ticker (a peer with no data only gets a "no data"
row) or an output file that could not be written; 2 API-key problem or a usage error (an unknown option or value,
--macro with --no-market). `python facts.py saved.json [-o out.json]` converts a full result saved by `--json` of
v1.x.
Requests run in parallel (FMP_MAX_WORKERS, default 6; set 1 to fetch one at a time).
"""
from __future__ import annotations

import argparse
import bisect
import datetime as dt
import json
import math
import os
import re
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fmp_client import FMPClient, FMPError, InvalidKey, RestrictedEndpoint, iso_day as _iso  # noqa: E402
import facts as F  # noqa: E402
import filings as L  # noqa: E402
import history as H  # noqa: E402
import macro as M  # noqa: E402
import facts_report as R  # noqa: E402
import segments as S  # noqa: E402
from symbols import normalize_symbol  # noqa: E402

FINANCIAL_SECTORS = {"financial services", "financials", "financial"}
REVENUE_BASIS_GAP = 0.05  # analysts' revenue for the last reported year this far off the reported figure: another basis
EPS_BASIS_GAP = 0.10      # the last reported year's announced EPS at most this far off the analysts': their basis
EBITDA_BASIS_GAP = 0.25   # analysts' EBITDA for that year further off than this: another measure, no EV history
USUAL_TAX_RATES = (0.0, 0.5)  # a tax rate outside these is a one-time tax item: STANDARD_TAX_RATE instead
STANDARD_TAX_RATE = 0.21
# Fee-based financial industries (exchanges, data providers, insurance brokers) run on cash flow like other
# companies, so they get the general analysis rather than the bank / insurer one.
FEE_FINANCIAL_INDUSTRIES = ("data & stock exchanges", "financial data", "stock exchanges", "insurance brokers",
                            "insurance - brokers")
# Industries that hold both fee businesses and lenders: payment networks and processors (Visa, Mastercard, PayPal)
# and asset managers (BlackRock, Blackstone) beside card lenders (American Express, Capital One) and managers that
# own an insurer (Apollo, KKR). The balance sheet tells them apart (see company_kind).
MIXED_FINANCIAL_INDUSTRIES = ("credit services", "asset management")
FEE_MAX_INTEREST_INCOME = 0.15  # interest income / revenue at most this ...
FEE_MAX_LIABILITIES = 0.90      # ... and total liabilities / total assets under this: a fee business, not a lender
LENDER_MIN_INTEREST_INCOME = 0.15  # interest income / revenue at least this: lending is a business of the company
LENDER_MIN_RECEIVABLES = 0.5  # receivables / total assets at least this: a lender whose interest income FMP leaves at 0
RECORD_YEARS = 11  # fiscal years asked for at least, for the long record: ten years of change
INTERIMS = 12      # interim statements asked for: the 8 periods shown and those a year before the first four
FILINGS_DAYS = 400  # days of SEC filings asked for: they hold the last annual report
# Industrial companies with a captive finance arm (vehicle and equipment loans and leases). The arm's borrowing is
# in the consolidated debt, so net debt, the EV multiples, the DCF and Altman Z mix a lender into an industrial
# company. FMP's fields cannot tell these companies apart, so they are listed by ticker.
CAPTIVE_FINANCE = frozenset({"F", "GM", "TM", "HMC", "DE", "CAT", "CNH", "PCAR", "HOG"})
# Media companies: FMP's D&A also holds the amortization of films, series and programmes, which is their running
# cost (98% of Netflix's D&A). split_content takes it out for these industries when D&A is a sizeable share of revenue.
MEDIA_INDUSTRIES = ("entertainment", "broadcasting")
CONTENT_MIN_DA = 0.05    # D&A / revenue from which a media company's own cash flow statement is looked at
CONTENT_TOLERANCE = 0.2  # its D&A and content amortization must add up to FMP's D&A within this
CONTENT_LINES = ("content", "program", "film", "broadcastrights", "licensedcopyright")
# The DCF. Interest income counts as interest up to this much above the 10-year Treasury yield on the cash and long-term
# investments: FMP also puts paper gains, one-time fees and other finance income there (Alibaba, Netflix, Novo Nordisk).
INTEREST_INCOME_SPREAD = 0.01
USUAL_TREASURY_YIELD = 0.04  # stands in for the 10-year yield without Treasury data
LEASE_SHEET_DAYS = 400  # a company's own balance sheet at most this old tells its operating leases
MAX_DILUTION = 1.5  # diluted shares above this many times today's count are on another basis (an ADR ratio, a split)
# Line items a company never reports as exactly 0 when it reports them in other years: FMP fills a field it could
# not read with 0, so such a 0 is treated as missing (data_quality.suspect_zeros lists them).
SUSPECT_ZERO_FIELDS = ("revenue", "net_income", "eps", "shares", "ocf", "total_assets", "total_liabilities", "equity",
                       "current_assets", "current_liabilities", "retained_earnings")


# ============================================================ numeric helpers
def num(d, *keys):
    """The first non-zero number among `keys`; 0 only when every one of them that is a number is 0. FMP fills a
    field it does not have with 0, so a 0 under one name must not hide the figure under another (Realty Income's
    dividends are 0 in commonDividendsPaid and in full in netDividendsPaid)."""
    if not d:
        return None
    zero = None
    for k in keys:
        v = d.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            continue
        if v:
            return float(v)
        zero = 0.0
    return zero


def div(a, b):
    if a is None or b is None or b == 0:
        return None
    return a / b


def pos_div(a, b):
    """a / b only when b > 0 (multiples on negative denominators are meaningless)."""
    if a is None or b is None or b <= 0:
        return None
    return a / b


def yoy(cur, prev):
    if cur is None or prev is None or prev <= 0:
        return None
    return cur / prev - 1


def cagr(first, last, years):
    if first is None or last is None or years <= 0 or first <= 0 or last <= 0:
        return None
    return (last / first) ** (1.0 / years) - 1


def mean(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def absval(v):
    return abs(v) if v is not None else None


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


# ============================================================ statement parsing
def year_key(row):
    return str(row.get("fiscalYear") or row.get("calendarYear") or str(row.get("date", ""))[:4])


def lender_revenue(rev, ii, ie):
    """(revenue net of interest expense, how FMP gives the revenue) for a lender. "gross": the revenue includes a
    sizeable interest income (FMP gives a bank's revenue as interest income plus other revenue) and there is interest
    expense to net; "net": the revenue is already below the interest income (FMP gave it net), so it stays; None:
    not a lender's revenue (no or little interest income), so it stays."""
    if not rev or not ii or ii <= 0:
        return rev, None
    if rev < ii:
        return rev, "net"
    if ii >= LENDER_MIN_INTEREST_INCOME * rev and ie and ie > 0 and rev > ie:
        return rev - ie, "gross"
    return rev, None


def common_dividends(cf):
    """Dividends paid to common shareholders. FMP fills commonDividendsPaid with 0 for some companies that pay
    (Realty Income FY2021-24, where netDividendsPaid holds them); netDividendsPaid also counts preferred dividends,
    so those are taken out (Boeing and Markel pay preferred dividends only)."""
    common = num(cf, "commonDividendsPaid")
    if common:
        return common
    total = num(cf, "netDividendsPaid", "dividendsPaid")
    if total is None:
        return common
    return total - (num(cf, "preferredDividendsPaid") or 0.0)


def depreciation(inc, cf):
    """D&A of one period: the income statement's, or the cash flow statement's where that one is 0 or missing (FMP
    leaves one of the two at 0 for some periods, mostly the newest quarter); None when neither has it."""
    for row in (inc, cf):
        v = num(row, "depreciationAndAmortization")
        if v and v > 0:
            return v
    return None


def extract(inc, bs, cf):
    """Pull the raw line items we need, tolerating FMP field-name variants."""
    rev = num(inc, "revenue")
    gp = num(inc, "grossProfit")
    if gp is None and rev is not None and num(inc, "costOfRevenue") is not None:
        gp = rev - num(inc, "costOfRevenue")
    # EBIT is operating income and EBITDA adds D&A to it. FMP's own two fields start from pre-tax profit, so they
    # also count investment gains, interest income and one-time payments (financial_earnings keeps them for lenders).
    op, da = num(inc, "operatingIncome"), depreciation(inc, cf)
    ebit_fmp, ebitda_fmp = num(inc, "ebit"), num(inc, "ebitda")

    cash = num(bs, "cashAndShortTermInvestments")
    if cash is None and bs:
        parts = [num(bs, "cashAndCashEquivalents"), num(bs, "shortTermInvestments")]
        cash = sum(p for p in parts if p is not None) if any(p is not None for p in parts) else None
    debt = num(bs, "totalDebt")
    if debt is None and bs:
        parts = [num(bs, "shortTermDebt"), num(bs, "longTermDebt")]
        debt = sum(p for p in parts if p is not None) if any(p is not None for p in parts) else None

    ocf = num(cf, "operatingCashFlow", "netCashProvidedByOperatingActivities")
    capex = absval(num(cf, "capitalExpenditure", "investmentsInPropertyPlantAndEquipment"))
    fcf = num(cf, "freeCashFlow")
    if fcf is None and ocf is not None and capex is not None:
        fcf = ocf - capex

    rev_net, rev_form = lender_revenue(rev, num(inc, "interestIncome"), num(inc, "interestExpense"))
    return {
        "revenue": rev,
        "revenue_net": rev_net,
        "revenue_form": rev_form,
        "gross_profit": gp,
        "operating_income": op,
        "da": da,
        "content_amortization": num(inc, "contentAmortization"),   # set by split_content
        "ebitda": ebitda_fmp if op is None else None if da is None else op + da,
        "ebit": ebit_fmp if op is None else op,
        "ebitda_fmp": ebitda_fmp,
        "ebit_fmp": ebit_fmp,
        "net_income": num(inc, "netIncome", "bottomLineNetIncome"),
        "discontinued": num(inc, "netIncomeFromDiscontinuedOperations"),
        "eps": num(inc, "epsDiluted", "epsdiluted", "eps"),
        "shares": num(inc, "weightedAverageShsOutDil", "weightedAverageShsOut"),
        "interest_expense": num(inc, "interestExpense"),
        "interest_income": num(inc, "interestIncome"),
        "pretax_income": num(inc, "incomeBeforeTax"),
        "tax": num(inc, "incomeTaxExpense"),
        "rnd": num(inc, "researchAndDevelopmentExpenses"),
        "cash": cash,
        "current_assets": num(bs, "totalCurrentAssets"),
        "current_liabilities": num(bs, "totalCurrentLiabilities"),
        "inventory": num(bs, "inventory"),
        "net_receivables": num(bs, "netReceivables"),
        "total_assets": num(bs, "totalAssets"),
        "total_liabilities": num(bs, "totalLiabilities"),
        "equity": num(bs, "totalStockholdersEquity", "totalEquity"),
        "debt": debt,
        "long_term_debt": num(bs, "longTermDebt"),
        "leases": num(bs, "capitalLeaseObligations"),   # finance and operating leases, part of the debt
        "long_term_investments": num(bs, "longTermInvestments"),
        "retained_earnings": num(bs, "retainedEarnings"),
        "minority_interest": num(bs, "minorityInterest") or 0.0,
        "preferred_stock": num(bs, "preferredStock") or 0.0,
        "goodwill_intangibles": num(bs, "goodwillAndIntangibleAssets"),
        "ocf": ocf,
        "capex": capex,
        "fcf": fcf,
        "sbc": num(cf, "stockBasedCompensation"),
        "buybacks": absval(num(cf, "commonStockRepurchased")),
        "dividends": absval(common_dividends(cf)),
        "stock_issued": absval(num(cf, "commonStockIssued", "commonStockIssuance")),
    }


def derive(y, p):
    """Ratios for one period; p is the prior fiscal year (or None)."""
    rev, ni = y["revenue"], y["net_income"]
    y["gross_margin"] = div(y["gross_profit"], rev)
    y["operating_margin"] = div(y["operating_income"], rev)
    y["net_margin"] = div(ni, rev)
    y["ebitda_margin"] = div(y["ebitda"], rev)
    y["fcf_margin"] = div(y["fcf"], rev)
    y["rnd_pct"] = div(y["rnd"], rev)

    eq_avg = mean([y["equity"], p["equity"] if p else None])
    y["negative_equity"] = y["equity"] is not None and y["equity"] <= 0
    y["roe"] = pos_div(ni, eq_avg) if not y["negative_equity"] else None
    y["roa"] = pos_div(ni, mean([y["total_assets"], p["total_assets"] if p else None]))

    op, pretax = y["operating_income"], y["pretax_income"]
    rate = y["effective_tax_rate"] = pos_div(y["tax"], pretax)
    usual = rate is not None and USUAL_TAX_RATES[0] <= rate <= USUAL_TAX_RATES[1]
    y["tax_rate"] = rate if usual else STANDARD_TAX_RATE
    # what lies between operating income and pre-tax profit apart from interest expense: gains and losses on
    # investments, interest income, one-time payments. operating_earnings is what the shareholders earned without it:
    # after interest, tax and the minority interests' part (the profit after tax that is not in net income)
    interest = 0.0 if y.get("interest_in_operating") else max(y["interest_expense"] or 0.0, 0.0)
    y["non_operating_income"] = pretax + interest - op if None not in (pretax, op) else None
    y["non_operating_share"] = pos_div(y["non_operating_income"], pretax)
    minorities = pretax - y["tax"] + (y.get("discontinued") or 0.0) - ni if None not in (pretax, y["tax"], ni) else 0.0
    y["operating_earnings"] = (op - interest) * (1 - y["tax_rate"]) - minorities if op is not None else None
    nopat = y["operating_income"] * (1 - y["tax_rate"]) if y["operating_income"] is not None else None
    ic = None
    if None not in (y["debt"], y["equity"], y["cash"]):
        ic = y["debt"] + y["equity"] - y["cash"]
    y["invested_capital"] = ic
    y["roic"] = pos_div(nopat, mean([ic, p.get("invested_capital") if p else None]))

    y["current_ratio"] = div(y["current_assets"], y["current_liabilities"])
    if y["current_assets"] is not None:
        y["quick_ratio"] = div(y["current_assets"] - (y["inventory"] or 0), y["current_liabilities"])
    else:
        y["quick_ratio"] = None
    y["debt_to_equity"] = pos_div(y["debt"], y["equity"])
    y["net_debt"] = (y["debt"] - y["cash"]) if None not in (y["debt"], y["cash"]) else None
    y["net_debt_to_ebitda"] = pos_div(y["net_debt"], y["ebitda"])
    y["interest_coverage"] = pos_div(y["ebit"], y["interest_expense"])
    y["fcf_conversion"] = pos_div(y["fcf"], ni)
    y["sbc_pct"] = div(y["sbc"], rev)
    y["capex_pct"] = div(y["capex"], rev)

    for k, src in (("revenue_yoy", "revenue"), ("eps_yoy", "eps"), ("shares_yoy", "shares")):
        y[k] = yoy(y[src], p[src]) if p else None
    return y


def clear_suspect_zeros(periods, reference):
    """Set to None each SUSPECT_ZERO_FIELDS value that is exactly 0 while the same line item is not 0 in a period of
    `reference`, and list the fields in the period's "suspect_zeros"."""
    for y in periods:
        y["suspect_zeros"] = [k for k in SUSPECT_ZERO_FIELDS
                              if y.get(k) == 0 and any(r.get(k) for r in reference)]
        for k in y["suspect_zeros"]:
            y[k] = None


def derive_all(years, ttm=None):
    """(Re)compute every period's ratios, after its line items changed (conversion, net revenue)."""
    for i, y in enumerate(years):
        derive(y, years[i - 1] if i else None)
    if ttm:
        derive(ttm, None)


def build_years(inc_rows, bs_rows, cf_rows):
    bs_by_date = {r.get("date"): r for r in bs_rows}
    bs_by_fy = {year_key(r): r for r in bs_rows}
    cf_by_date = {r.get("date"): r for r in cf_rows}
    cf_by_fy = {year_key(r): r for r in cf_rows}
    years = []
    for inc in inc_rows:
        d, fy = inc.get("date"), year_key(inc)
        bs = bs_by_date.get(d) or bs_by_fy.get(fy) or {}
        cf = cf_by_date.get(d) or cf_by_fy.get(fy) or {}
        y = extract(inc, bs, cf)
        y["date"], y["fy"], y["label"] = str(d)[:10], fy, f"FY{fy}"
        y["currency"] = inc.get("reportedCurrency")
        years.append(y)
    clear_suspect_zeros(years, years)
    derive_all(years)
    return years


def is_media(profile):
    return any(w in (profile.get("industry") or "").lower() for w in MEDIA_INDUSTRIES)


def may_hold_content(profile, inc_rows):
    """A media company whose D&A is large enough for content amortization to be in it."""
    return is_media(profile) and any((div(num(r, "depreciationAndAmortization"), num(r, "revenue")) or 0)
                                     > CONTENT_MIN_DA for r in inc_rows)


def _da_lines(row):
    """(the company's own D&A line, its content amortization or None) in one as-reported cash flow statement, whose
    `data` has the XBRL tags in lower case."""
    own = content = None
    for k, v in ((row or {}).get("data") or {}).items():
        if "amorti" not in k or "discontinued" in k or not isinstance(v, (int, float)) or isinstance(v, bool):
            continue
        if k.startswith("depreciation"):
            own = float(v) if own is None else own
        elif any(w in k for w in CONTENT_LINES):
            content = (content or 0.0) + v
    return own, content


def _fmp_da(row, cf_rows):
    """FMP's D&A of one period, the larger of its two statements' figures (one of them may leave the content out)."""
    return max(num(r, "depreciationAndAmortization") or 0.0 for r in (row, _same_period(row, cf_rows) or {}))


def content_share(inc_rows, cf_rows, reported):
    """How much of FMP's D&A is the company's own D&A line, in the latest period whose own cash flow statement shows
    that FMP added the content amortization to it (the two lines add up to FMP's figure); None when no period does."""
    share = None
    for r in inc_rows:
        own, content = _da_lines(_same_period(r, reported))
        total = _fmp_da(r, cf_rows)
        if own and own > 0 and content and content > 0 and total > 1.2 * own \
                and abs(own + content - total) <= CONTENT_TOLERANCE * total:
            share = own / total
    return share


def split_content(inc_rows, cf_rows, reported, share):
    """The income statement rows with only the company's own D&A line as D&A, and the content amortization FMP had
    added to it apart (contentAmortization). A period whose own statement lacks the line keeps `share` of FMP's."""
    out = []
    for r in inc_rows:
        own, total = _da_lines(_same_period(r, reported))[0], _fmp_da(r, cf_rows)
        da = own if own and 0 < own <= 1.05 * total else total * share
        out.append(dict(r, depreciationAndAmortization=da, contentAmortization=max(total - da, 0.0)))
    return out


def interim_span(rows):
    """How many of the latest interim rows make twelve months, and what they are: (4, "quarters") when the last
    four are quarters (12 to 17 weeks apart, the last three adding up to about nine months: retailers such as Kroger
    and Costco have one 16-week quarter), (2, "half_years") when the last ones are six months apart (companies that
    report every six months; FMP lists their half-years as quarters), else (None, None): a missing period or an
    irregular one, which a sum would turn into more or less than twelve months. The first row's own length is not
    known from four end dates."""
    try:
        ends = [dt.date.fromisoformat(str(r.get("date"))[:10]) for r in rows]
    except ValueError:
        return None, None
    gaps = [(b - a).days for a, b in zip(ends, ends[1:])]
    if len(gaps) >= 3 and all(77 <= g <= 120 for g in gaps[-3:]) and 250 <= sum(gaps[-3:]) <= 295:
        return 4, "quarters"
    if len(gaps) >= 2 and all(170 <= g <= 195 for g in gaps[-2:]):
        return 2, "half_years"
    return None, None


def _same_period(row, rows, days=10):
    """The row of `rows` that ends nearest `row`'s end date, within `days` (FMP sometimes dates one quarter a few days
    apart in two statements); None when there is none."""
    end = _iso(row.get("date"))
    near = [(abs((_iso(r.get("date")) - end).days), i) for i, r in enumerate(rows) if end and _iso(r.get("date"))]
    near = [x for x in near if x[0] <= days]
    return rows[min(near)[1]] if near else None


def interim_net_revenue(rows):
    """lender_revenue for each interim income statement. FMP gives some quarters gross and others already net, and
    leaves the interest income of some at 0: those are taken as gross like the others when there is interest expense to
    net."""
    forms = [lender_revenue(num(r, "revenue"), num(r, "interestIncome"), num(r, "interestExpense")) for r in rows]
    if any(f == "gross" for _, f in forms):
        forms = [(v, f) if f or num(r, "interestIncome") or not v or not (num(r, "interestExpense") or 0) > 0
                 or v <= num(r, "interestExpense") else (v - num(r, "interestExpense"), "gross")
                 for (v, f), r in zip(forms, rows)]
    return forms


def interim_periods(qi, qc):
    """(the interim periods FMP has in a row up to its newest one, oldest first, "quarters" or "half_years"), each
    read like a fiscal year without its balance sheet; ([], None) when the newest ones are irregular (interim_span).
    They go back to a missing or irregular period, or one in another currency."""
    basis = interim_span(qi)[1]
    if not basis:
        return [], None
    shortest, longest = (77, 120) if basis == "quarters" else (170, 195)
    rows = qi[-1:]
    for r in reversed(qi[:-1]):
        gap = (_iso(rows[0]["date"]) - _iso(r["date"])).days
        if not shortest <= gap <= longest or r.get("reportedCurrency") != rows[0].get("reportedCurrency"):
            break
        rows.insert(0, r)
    out = []
    for r, (net, form) in zip(rows, interim_net_revenue(rows)):
        q = extract(r, {}, _same_period(r, qc) or {})
        name = str(r.get("period") or "")
        if basis == "half_years":  # FMP lists them as the second and fourth quarter
            name = {"Q2": "H1", "Q4": "H2"}.get(name, name)
        q.update(revenue_net=net, revenue_form=form, currency=r.get("reportedCurrency"), date=str(r["date"])[:10],
                 label=f"{name} FY{year_key(r)}".strip())
        out.append(q)
    clear_suspect_zeros(out, out)
    for q in out:  # FMP's 0 for what it could not read
        q["operating_income"] = q["operating_income"] or None
        q["fcf"] = None if q["ocf"] is None else q["fcf"] or None
        derive(q, None)
    return out, basis


def build_ttm(qi, qc, qb, years=()):
    """TTM figures from the latest interim income and cash-flow statements that add up to twelve months (four
    quarters or two half-years, see interim_span) and the balance sheet at their end; None when no such twelve months
    end after the last of `years`, the fiscal years. FMP can add a new quarter's cash flow statement days after its
    income statement: until then these are the twelve months to the quarter before."""
    for end in range(len(qi), 0, -1):
        if years and str(qi[end - 1].get("date"))[:10] <= years[-1]["date"]:
            break
        ttm = _twelve_months(qi[:end], qc, qb, years)
        if ttm:
            return ttm
    return None


def _twelve_months(qi, qc, qb, years):
    """build_ttm's figures for the twelve months to the last of `qi`, or None. `years` also serve the check of zeros
    FMP filled in."""
    n, basis = interim_span(qi)
    if not n or not qb:
        return None
    qi = qi[-n:]
    qc = [_same_period(r, qc) for r in qi]
    if None in qc:  # the cash-flow statements must cover the same periods
        return None
    end = str(qi[-1].get("date"))[:10]
    bs = _same_period(qi[-1], qb) or ([r for r in qb if str(r.get("date"))[:10] <= end] or qb)[-1]

    def summed(rows):
        out = {}
        for r in rows:
            for k, v in r.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out[k] = out.get(k, 0.0) + v
        return out

    inc_sum = summed(qi)
    inc_sum["weightedAverageShsOutDil"] = num(qi[-1], "weightedAverageShsOutDil", "weightedAverageShsOut")
    inc_sum.pop("weightedAverageShsOut", None)
    das = [depreciation(i, c) for i, c in zip(qi, qc)]  # quarter by quarter: one statement's may be 0
    inc_sum["depreciationAndAmortization"] = None if None in das else sum(das)
    t = extract(inc_sum, bs, dict(summed(qc), depreciationAndAmortization=None))
    forms = interim_net_revenue(qi)
    if t["revenue"] and all(f for _, f in forms) and any(f == "gross" for _, f in forms):
        t["revenue_net"], t["revenue_form"] = sum(v for v, _ in forms), "gross"
    elif t["revenue_form"] == "gross":
        t["revenue_net"], t["revenue_form"] = t["revenue"], None
    t["date"] = str(qi[-1].get("date", ""))[:10]
    t["fy"], t["label"], t["currency"] = "TTM", "TTM", qi[-1].get("reportedCurrency")
    t["ttm_basis"] = basis
    clear_suspect_zeros([t], list(years))
    return derive(t, None)


def borrow_depreciation(years, ttm):
    """The D&A of the fiscal year before for the last fiscal year or the TTM ("da_from" names it) when FMP has none
    for it: a cash flow statement that is not there yet, or a quarter without D&A in either statement (some foreign
    companies give it once a year). D&A moves little from one year to the next; without it there is no EBITDA."""
    for y, earlier in ((years[-1], years[-2:-1]), (ttm, years[-2:])):
        given = next((x for x in reversed(earlier) if x["da"] is not None and "da_from" not in x), None)
        if y and given and y["da"] is None and y["operating_income"] is not None:
            y["da"], y["da_from"] = given["da"], given["label"]
            y["ebitda"] = y["operating_income"] + y["da"]
    derive_all(years, ttm)


def cash_flow_awaited(*statements):
    """The end date of the newest period FMP has an income statement for but no cash flow statement yet, or None.
    statements: (income statements, cash flow statements) of the fiscal years and of the quarters, oldest first."""
    return max((str(inc[-1].get("date"))[:10] for inc, cf in statements
                if inc and cf and not _same_period(inc[-1], cf)), default=None)


# ============================================================ company kind, revenue basis and currency
def company_kind(profile, last):
    """The company kind, which decides the standard measures that apply (facts.NOT_MEANINGFUL lists the ones that
    do not). `last`: the latest fiscal year, for the industries that hold both fee businesses and lenders."""
    sector = (profile.get("sector") or "").strip().lower()
    industry = (profile.get("industry") or "").lower()
    if any(w in industry for w in FEE_FINANCIAL_INDUSTRIES):
        return "fee_financial"  # Altman Z and the current ratio mean little (clearing margin, client money)
    if any(w in industry for w in MIXED_FINANCIAL_INDUSTRIES):
        rev, ta, tl = last.get("revenue"), last.get("total_assets"), last.get("total_liabilities")
        if not (rev and rev > 0 and ta and ta > 0 and tl is not None):
            return "financial"
        ii, rec = last.get("interest_income"), last.get("net_receivables")
        if ii and ii > 0:
            lends = ii / rev > FEE_MAX_INTEREST_INCOME
        else:  # FMP leaves interestIncome at 0 for lenders that book finance charges as revenue (Enova, OppFi):
            lends = rec is None or rec / ta >= LENDER_MIN_RECEIVABLES  # their loans show in the receivables
        return "financial" if lends or tl / ta >= FEE_MAX_LIABILITIES else "fee_financial"
    if (sector in FINANCIAL_SECTORS or any(w in industry for w in ("bank", "insurance", "capital markets"))
            or ("reit" in industry and "mortgage" in industry)):  # mortgage REITs lend: treated like banks
        return "financial"  # gross margin, EV multiples, FCF, DCF and Altman Z mean little
    if "reit" in industry:  # developers and real-estate services are analysed like other companies
        return "reit"  # net income understates cash earnings (depreciation)
    if sector == "utilities" and "independent power" not in industry:
        return "utility"  # capex above operating cash flow, funded with debt and new shares, is normal
    return "general"


def financial_earnings(years, ttm):
    """Financial companies: FMP's operating income is after interest expense, their cost of sales, so EBIT and EBITDA
    stay FMP's own figures and no interest is taken off again for the P/E on operating profit."""
    for y in years + ([ttm] if ttm else []):
        y["interest_in_operating"] = True
        y["ebit"], y["ebitda"] = y["ebit_fmp"], y["ebitda_fmp"]
    derive_all(years, ttm)


def net_revenue_only(periods, forms):
    """to_net_revenue for periods outside the main tables (a lender's earlier fiscal years, its quarters): one whose
    revenue is not in one of `forms` (lender_revenue) cannot be given on the main tables' basis, so it has none."""
    for y in periods:
        y["revenue_reported"] = y["revenue"]
        y["revenue"] = y["revenue_net"] if y.get("revenue_form") in forms else None
    derive_all(periods)


def to_net_revenue(years, ttm):
    """Financial companies: revenue net of interest expense, roughly as banks and brokers report it and analysts
    forecast it (FMP's gross revenue roughly doubles a bank's revenue and moves with interest rates). Only when every
    fiscal year's revenue is FMP's gross figure (lender_revenue): a year below its interest income may be net already
    or gross with negative other revenue (card lenders' retailer payments, mortgage REITs), so such a company keeps
    FMP's revenue in every year. The TTM is netted quarter by quarter (build_ttm); a TTM that cannot be is dropped.
    Returns (ttm, True when the revenue was changed)."""
    forms = [y.get("revenue_form") for y in years if y.get("revenue")]
    if not forms or any(f != "gross" for f in forms):
        return ttm, False
    if ttm and ttm.get("revenue") and not ttm.get("revenue_form"):
        ttm = None
    for y in years + ([ttm] if ttm else []):
        if y.get("revenue") and y.get("revenue_net") is not None:
            y["revenue_reported"], y["revenue"] = y["revenue"], y["revenue_net"]
    derive_all(years, ttm)
    return ttm, True


MONEY_FIELDS = ("revenue", "revenue_net", "revenue_reported", "gross_profit", "operating_income", "da",
                "content_amortization", "ebitda", "ebit", "ebitda_fmp", "ebit_fmp", "net_income", "discontinued", "eps",
                "interest_expense", "interest_income", "pretax_income", "tax", "rnd", "cash", "current_assets",
                "current_liabilities", "inventory", "net_receivables", "total_assets", "total_liabilities", "equity",
                "debt", "long_term_debt", "leases", "operating_leases", "long_term_investments", "retained_earnings",
                "minority_interest", "preferred_stock", "goodwill_intangibles", "ocf", "capex", "fcf", "sbc",
                "buybacks", "dividends", "stock_issued")


def convert_periods(periods, frm, rate, to):
    """Money of the periods reported in `frm` restated in `to` at one rate (today's, so growth stays growth in the
    reporting currency). Ratios are recomputed by the caller."""
    for y in periods:
        if y and y.get("currency") == frm:
            for k in MONEY_FIELDS:
                if y.get(k) is not None:
                    y[k] *= rate
            y["currency"] = to


def _fx_pairs(frm, to):
    return ((f"{frm}{to}", False), (f"{to}{frm}", True))  # FMP lists some pairs only one way round


def fx_quote(client, frm, to):
    """(rate, date): one unit of `frm` in `to` from FMP's forex quote, or the inverse pair's; (None, None) when FMP
    has neither (the failure goes to the data notes)."""
    errors = []
    for pair, inverse in _fx_pairs(frm, to):
        try:
            q = client.get("quote", symbol=pair)
        except InvalidKey:
            raise
        except FMPError as e:
            errors.append(str(e))
            continue
        q = q[0] if isinstance(q, list) and q else q
        rate = num(q, "price") if isinstance(q, dict) else None
        if rate and rate > 0:
            ts = num(q, "timestamp")
            day = us_eastern(ts / 1000 if ts > 1e12 else ts).date().isoformat() if ts and ts > 0 else None
            return (1 / rate if inverse else rate), day
    client.add_error(f"exchange rate {frm}/{to}: " + ("; ".join(errors) or "no quote"))
    return None, None


def fx_history(client, frm, to, start, end):
    """Daily rates [(date, rate)] of one unit of `frm` in `to`, from the pair or its inverse; [] when FMP has
    neither."""
    for pair, inverse in _fx_pairs(frm, to):
        try:
            rows = client.prices(pair, start, end)
        except InvalidKey:
            raise
        except FMPError:
            continue
        rows = [(d, 1 / v if inverse else v) for d, v in rows if v and v > 0]
        if rows:
            return rows
    return []


def fx_adjusted(series, rates, rate_now):
    """Closes restated for figures converted at today's rate: each close times today's rate over that day's rate,
    so close / converted figure is the multiple of the day in one currency. Days before the first rate are left
    out."""
    days = [d for d, _ in rates]
    out = []
    for d, px in series:
        i = bisect.bisect_right(days, d) - 1
        if i >= 0 and px:
            out.append((d, px * rate_now / rates[i][1]))
    return out


def estimates_in(est, years, rate):
    """The currency of FMP's analyst estimates for a company that reports in another currency than its price, for
    the amounts (revenue, EBITDA, net income...) and the EPS apart: {"amounts": c, "eps": c}, c "statements" (most
    companies: TSM, NVO, UL, the Canadian banks...) or "price" (Alibaba's EPS, in dollars per ADR beside revenue in
    yuan). The estimates for the fiscal years already reported are set beside the reported revenue (a lender's net
    revenue, which is what analysts forecast) and EPS; "price" only when their median ratio is nearer the exchange
    rate than 1, and only for a rate far enough from 1 (below 2/3 or above 1.5) for the ratio to tell the two apart.
    A group with no year to compare follows the other one."""
    logs = {"amounts": [], "eps": []}
    if not 2 / 3 <= rate <= 1.5:
        for y in years:
            end = _iso(y.get("date"))
            rev = y["revenue_net"] if y.get("revenue_form") == "gross" else y.get("revenue")
            for e in est or []:
                d = _iso(e.get("date")) if isinstance(e, dict) else None
                if not end or not d or abs((d - end).days) > 20:
                    continue
                for group, got, rep in (("amounts", num(e, "revenueAvg", "estimatedRevenueAvg"), rev),
                                        ("eps", num(e, "epsAvg", "estimatedEpsAvg"), y.get("eps"))):
                    if got and rep and got > 0 and rep > 0:
                        logs[group].append(math.log(got / rep))

    def currency(ls):
        m = statistics.median(ls)
        return "price" if abs(m - math.log(rate)) < abs(m) else "statements"
    out = {g: currency(ls) if ls else None for g, ls in logs.items()}
    return {g: c or out["eps" if g == "amounts" else "amounts"] or "statements" for g, c in out.items()}


def convert_estimates(est, rate, groups=("amounts", "eps")):
    """FMP's analyst-estimate rows with the money figures of `groups` (estimates_in's: the EPS, and every other
    figure but the analyst counts) times `rate`."""
    def converts(k, v):
        if not isinstance(v, (int, float)) or isinstance(v, bool) or k.lower().startswith(("numanalyst",
                                                                                           "numberanalyst")):
            return False
        return ("eps" if "eps" in k.lower() else "amounts") in groups
    return [{k: v * rate if converts(k, v) else v for k, v in e.items()} if isinstance(e, dict) else e for e in est]


# ============================================================ prices & valuation
def price_at(series, date):
    """Last close on or before `date` from a sorted [(date, price)] list."""
    if not series:
        return None
    idx = bisect.bisect_right([d for d, _ in series], date) - 1
    return series[idx][1] if idx >= 0 else None


def multiples(price, mcap, y):
    ev = None
    if None not in (mcap, y["debt"], y["cash"]):
        ev = mcap + y["debt"] - y["cash"] + (y["minority_interest"] or 0)
    paid = [y["dividends"], y["buybacks"], y["stock_issued"]]  # all missing: there is no cash flow statement
    dividends, buybacks, issued = paid if paid == [None] * 3 else [v or 0.0 for v in paid]
    return {
        "price": price,
        "market_cap": mcap,
        "enterprise_value": ev,
        "pe": pos_div(mcap, y["net_income"]),
        "pe_operating": pos_div(mcap, y.get("operating_earnings")),
        "ps": pos_div(mcap, y["revenue"]),
        "pb": pos_div(mcap, y["equity"]),
        "ev_ebitda": pos_div(ev, y["ebitda"]),
        "ev_sales": pos_div(ev, y["revenue"]),
        "p_fcf": pos_div(mcap, y["fcf"]),
        "earnings_yield": div(y["net_income"], mcap),
        "fcf_yield": div(y["fcf"], mcap),
        "dividend_yield": div(dividends, mcap),
        "shareholder_yield": None if dividends is None else div(dividends + buybacks - issued, mcap),
    }


def valuation_history(years, series):
    hist = []
    for y in years:
        p = price_at(series, y["date"])
        if p is None or not y["shares"]:
            continue
        m = multiples(p, p * y["shares"], y)
        m["label"], m["date"] = y["label"], y["date"]
        hist.append(m)
    return hist


def compare_to_history(current, hist, keys=("pe", "pe_operating", "ev_ebitda", "ps", "p_fcf", "pb")):
    out = {}
    for k in keys:
        vals = [h[k] for h in hist if h.get(k) is not None and h[k] > 0]
        cur = current.get(k)
        if not vals:
            out[k] = {"current": cur, "median": None, "min": None, "max": None,
                      "vs_median": None, "n": 0}
            continue
        med = statistics.median(vals)
        out[k] = {
            "current": cur, "median": med, "min": min(vals), "max": max(vals), "n": len(vals),
            "vs_median": (cur / med - 1) if cur is not None else None,
        }
    return out


# ============================================================ quality scores
def piotroski(years):
    if len(years) < 2:
        return None
    c, p = years[-1], years[-2]
    pp = years[-3] if len(years) >= 3 else None
    ta_begin_c = p["total_assets"] or c["total_assets"]
    ta_begin_p = (pp["total_assets"] if pp else None) or p["total_assets"]
    roa_c, roa_p = div(c["net_income"], ta_begin_c), div(p["net_income"], ta_begin_p)
    lev_c, lev_p = div(c["long_term_debt"], c["total_assets"]), div(p["long_term_debt"], p["total_assets"])
    at_c, at_p = div(c["revenue"], ta_begin_c), div(p["revenue"], ta_begin_p)

    def test(name, a, b, op):
        if a is None or b is None:
            return {"test": name, "pass": None}
        return {"test": name, "pass": bool(op(a, b))}

    tests = [
        test("ROA > 0", roa_c, 0, lambda a, b: a > b),
        test("Operating cash flow > 0", c["ocf"], 0, lambda a, b: a > b),
        test("ROA improved", roa_c, roa_p, lambda a, b: a > b),
        test("Cash flow > net income (accruals)", c["ocf"], c["net_income"], lambda a, b: a > b),
        test("Long-term leverage fell", lev_c, lev_p, lambda a, b: a < b or (a == 0 and b == 0)),
        test("Current ratio improved", c["current_ratio"], p["current_ratio"], lambda a, b: a > b),
        test("No net share dilution", c["shares"], p["shares"], lambda a, b: a <= b * 1.005),
        test("Gross margin improved", c["gross_margin"], p["gross_margin"], lambda a, b: a > b),
        test("Asset turnover improved", at_c, at_p, lambda a, b: a > b),
    ]
    scored = [t for t in tests if t["pass"] is not None]
    return {"year": c["label"], "score": sum(1 for t in scored if t["pass"]),
            "out_of": len(scored), "tests": tests}


def altman(y, mcap):
    ta, tl = y["total_assets"], y["total_liabilities"]
    if not ta or not tl or None in (y["current_assets"], y["current_liabilities"],
                                    y["retained_earnings"], y["ebit"], y["revenue"]):
        return None
    x1 = (y["current_assets"] - y["current_liabilities"]) / ta
    x2 = y["retained_earnings"] / ta
    x3 = y["ebit"] / ta
    x5 = y["revenue"] / ta
    out = {"year": y["label"]}
    if mcap:
        z = 1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * (mcap / tl) + 1.0 * x5
        out["z"] = z
        out["z_zone"] = "safe" if z > 2.99 else ("grey" if z >= 1.81 else "distress")
    if y["equity"] is not None:
        z2 = 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * (y["equity"] / tl)
        out["z_double_prime"] = z2
        out["z2_zone"] = "safe" if z2 > 2.6 else ("grey" if z2 >= 1.1 else "distress")
    return out


# ============================================================ DCF
def dcf_value(fcf0, g1, gt, r, net_debt, minority, shares):
    """Years 1-5 grow at g1, years 6-10 fade linearly to gt, then Gordon growth."""
    if r <= gt or fcf0 is None or fcf0 <= 0 or not shares:
        return None
    pv, f = 0.0, fcf0
    for t in range(1, 11):
        g = g1 if t <= 5 else g1 + (gt - g1) * (t - 5) / 5
        f *= 1 + g
        pv += f / (1 + r) ** t
    pv_tv = f * (1 + gt) / (r - gt) / (1 + r) ** 10
    equity = pv + pv_tv - (net_debt or 0) - (minority or 0)
    return {"per_share": equity / shares, "tv_share": pv_tv / (pv + pv_tv)}


def reverse_dcf(fcf0, gt, r, net_debt, minority, shares, price):
    def f(g):
        v = dcf_value(fcf0, g, gt, r, net_debt, minority, shares)
        return None if v is None else v["per_share"] - price
    lo, hi = -0.5, 1.0
    flo, fhi = f(lo), f(hi)
    if flo is None or fhi is None:
        return None, "not computable"
    if flo > 0:
        return None, "below -50%/yr (price is below even a shrinking-FCF value)"
    if fhi < 0:
        return None, "above 100%/yr"
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2, None


def operating_leases(y, reported):
    """The operating leases in FMP's debt at the end of period `y`: their rent is already out of the free cash flow, so
    the DCF leaves them out of net debt. FMP gives them in one figure with the finance leases (Microsoft: 98.5B, of
    which 27.5B are operating leases); `reported`, the company's own balance sheets with the XBRL tags in lower case,
    tells them apart. The newest one up to y's end counts (FMP can date the two a few days apart: Fubo, Costco), as a
    filing can come in days after FMP's statement and foreign companies file one a year. Where it gives no liability
    (Amazon) the right-of-use asset stands in. IFRS knows no operating leases for a tenant."""
    end = _iso(y["date"])
    sheets = [r for r in reported or [] if end and _iso(r.get("date"))
              and -10 <= (end - _iso(r["date"])).days <= LEASE_SHEET_DAYS]
    if not y["leases"] or not sheets:
        return 0.0
    data = max(sheets, key=lambda r: str(r["date"])).get("data")
    current, long_term, total, asset = (num(data, f"operatinglease{k}") or 0.0 for k in
                                        ("liabilitycurrent", "liabilitynoncurrent", "liability", "rightofuseasset"))
    return clamp(max(current + long_term, total) or asset, 0.0, y["leases"])


def starting_cash_flow(y, treasury_10y, capex_pct=None):
    """What one period gives the DCF to start from, as steps that add up to it; None without a free cash flow.
    capex: the period's capex at `capex_pct` of revenue instead (its average over the years the growth rate is taken
    from, so that a peak in capex does not last for ever). sbc: stock-based compensation, a cost free cash flow leaves
    out. interest: what was paid less what was earned, after tax. Free cash flow is after it and net debt, which stands
    for it, comes off the value, so it would count twice."""
    if y["fcf"] is None:
        return None
    limit = ((treasury_10y if treasury_10y is not None else USUAL_TREASURY_YIELD) + INTEREST_INCOME_SPREAD) \
        * ((y["cash"] or 0.0) + (y["long_term_investments"] or 0.0))
    paid, earned = max(y["interest_expense"] or 0.0, 0.0), clamp(y["interest_income"] or 0.0, 0.0, max(limit, 0.0))
    return {"reported": y["fcf"],
            "capex": (y["capex_pct"] - capex_pct) * y["revenue"] if None not in (y["capex_pct"], capex_pct) else 0.0,
            "sbc": 0.0 - (y["sbc"] or 0.0),
            "interest": (paid - earned) * (1 - y["tax_rate"])}


def run_dcf(years, basis, cur, args, rev_cagr, sector_kind, r, r_source, treasury_10y=None, captive=False, fx_ok=True):
    """The DCF, or {"skipped": why not}. It starts from starting_cash_flow of the valuation period: with capex at its
    average share of revenue over the fiscal years shown (--fcf-base usual; at_current_capex then has the value with the
    period's own capex beside it), as it was (latest), or as the average of the last three fiscal years (avg3). From the
    discounted cash flows come off the debt without the operating leases, less cash, the minority interests and the
    preferred stock, over the larger of today's share count and the latest diluted one."""
    if sector_kind == "financial":
        return {"skipped": "Financial-sector company: FCF-based DCF is not meaningful (use P/B, ROE, P/E)."}
    if captive:
        return {"skipped": "Industrial company with a captive finance arm: its loan book's debt and cash flows sit "
                           "in the consolidated figures, so an FCF-based DCF is not meaningful."}
    if not fx_ok:
        return {"skipped": "Statements and price are in different currencies and FMP has no exchange rate, so no "
                           "DCF is computed."}
    average = mean([y["capex_pct"] for y in years]) if args.fcf_base == "usual" else None
    flows = [starting_cash_flow(y, treasury_10y, average) for y in (years[-3:] if args.fcf_base == "avg3" else [basis])]
    flows = [f for f in flows if f]
    if not flows:
        return {"skipped": "Starting FCF is not available; DCF not applicable."}
    flow = {k: mean([f[k] for f in flows]) for k in flows[0]}
    fcf0 = sum(flow.values())
    price, mcap = cur["price"], cur["market_cap"]
    shares = div(mcap, price) or basis["shares"]
    if shares and 1 < (basis["shares"] or 0) / shares <= MAX_DILUTION:
        shares = basis["shares"]
    if args.growth is not None:
        g1, g_src = args.growth, "user input"
    elif rev_cagr is not None:
        g1, g_src = clamp(rev_cagr, 0.0, 0.15), "historical revenue CAGR, clamped to 0-15%"
    else:
        g1, g_src = 0.05, "default (no usable revenue history)"
    gt = args.terminal
    leases, preferred, mi = basis["operating_leases"], basis["preferred_stock"], basis["minority_interest"]
    nd = basis["net_debt"] - leases if basis["net_debt"] is not None else None

    def value(start, g=g1, rate=r):
        return (dcf_value(start, g, gt, rate, nd, mi + preferred, shares) or {}).get("per_share")

    def implied_growth(start):
        return reverse_dcf(start, gt, r, nd, mi + preferred, shares, price)
    out = {"fcf_start_basis": {"usual": "usual_capex", "latest": "valuation_basis", "avg3": "average_3y"}[args.fcf_base],
           "cash_flow": dict(flow, capex_pct=None, capex_pct_average=None), "at_current_capex": None}
    if average is not None:
        now = fcf0 - flow["capex"]
        out["cash_flow"].update(capex_pct=basis["capex_pct"], capex_pct_average=average)
        out["at_current_capex"] = {"fcf_start": now, "value_per_share": value(now),
                                   "implied_growth_1_5": implied_growth(now)[0]}
    if fcf0 <= 0:
        return dict(out, skipped="Starting FCF is not positive; DCF not applicable.")
    base = dcf_value(fcf0, g1, gt, r, nd, mi + preferred, shares)
    if base is None:
        return {"skipped": "DCF inputs invalid (discount rate must exceed terminal growth)."}
    rs = [round(r + d, 4) for d in (-0.02, -0.01, 0, 0.01, 0.02) if r + d > gt + 0.005]
    gs = [g1 + d for d in (-0.04, -0.02, 0, 0.02, 0.04)]  # unrounded, so the centre cell equals the base case
    grid = [[value(fcf0, g, rr) for g in gs] for rr in rs]
    inner = [v for i, row in enumerate(grid) for j, v in enumerate(row)
             if v is not None and abs(rs[i] - r) <= 0.0101 and abs(gs[j] - g1) <= 0.0201]
    implied, implied_note = implied_growth(fcf0)
    out.update({
        "fcf_start": fcf0, "growth_1_5": g1, "growth_source": g_src, "terminal_growth": gt, "discount_rate": r,
        "discount_source": r_source,
        "net_debt": nd, "shares": shares,
        "bridge": {"operating_leases": leases, "minority_interest": mi, "preferred_stock": preferred,
                   "long_term_investments": basis["long_term_investments"]},
        "value_per_share": base["per_share"], "terminal_value_share": base["tv_share"],
        "range_low": min(inner) if inner else None, "range_high": max(inner) if inner else None,
        "grid_rates": rs, "grid_growths": gs, "grid": grid,
        "implied_growth": implied, "implied_growth_note": implied_note,
    })
    return out


# ============================================================ peers & analysts
def peer_symbols(client, sym, override, max_peers, profile=None):
    """The peer tickers: `override` (--peers), or FMP's stock-peers in its order, without the companies listed only
    abroad (no data on this plan) and the company's own other share classes. When fewer than max_peers are left, the
    companies of the same industry nearest in market value make up the number (one more call)."""
    if override:
        if override.strip().lower() == "none":
            return []
        try:
            peers = [normalize_symbol(s) for s in override.split(",") if s.strip()]
        except ValueError as e:
            raise SystemExit(f"--peers: {e}") from None
        return [s for s in dict.fromkeys(peers) if s != sym]
    if max_peers <= 0:
        return []
    data = client.try_get("stock-peers", symbol=sym)
    if data is None:  # not in the plan, or failed: the data notes say so
        return []
    rows = []
    for r in data if isinstance(data, list) else [data]:
        if not isinstance(r, dict):
            continue
        if "peersList" in r:
            rows.extend({"symbol": s} for s in r.get("peersList") or [])
        elif r.get("symbol"):
            rows.append(r)
    profile = profile or {}
    own, out = profile.get("companyName"), []

    def add(row):
        try:
            s = normalize_symbol(row.get("symbol"))
        except ValueError:  # a foreign listing
            return
        if s != sym and s not in out and not (own and row.get("companyName") == own):
            out.append(s)
    for r in rows:
        add(r)
    if len(out) < max_peers:
        for r in industry_companies(client, profile):
            add(r)
    return out[:max_peers]


def industry_companies(client, profile):
    """US-listed companies of the profile's industry worth 0.2 to 5 times as much, the nearest in market value first
    (FMP's company-screener); [] when it has none."""
    industry, mcap = profile.get("industry"), num(profile, "marketCap", "mktCap")
    if not industry or not mcap or mcap <= 0:
        return []
    rows = client.try_get("company-screener", industry=industry, marketCapMoreThan=int(mcap / 5),
                          marketCapLowerThan=int(mcap * 5), exchange="NASDAQ,NYSE,AMEX", isEtf="false",
                          isFund="false", isActivelyTrading="true", limit=100)
    rows = [r for r in rows if isinstance(r, dict) and (num(r, "marketCap") or 0) > 0] if isinstance(rows, list) else []
    return sorted(rows, key=lambda r: abs(math.log(num(r, "marketCap") / mcap)))


def lfy_snapshot(profile, years):
    y = years[-1]
    price, mcap = num(profile, "price"), num(profile, "marketCap", "mktCap")
    m = multiples(price, mcap, y)
    return {
        "symbol": profile.get("symbol"), "name": profile.get("companyName"), "fy": y["label"],
        "market_cap": mcap, "pe": m["pe"], "ev_ebitda": m["ev_ebitda"], "ps": m["ps"],
        "p_fcf": m["p_fcf"], "revenue_yoy": y["revenue_yoy"], "gross_margin": y["gross_margin"],
        "operating_margin": y["operating_margin"], "roe": y["roe"], "roic": y["roic"],
        "net_debt_to_ebitda": y["net_debt_to_ebitda"],
    }


def peer_requests(client, s):
    """The five calls behind one peer row, as (function, args, kwargs) so they can run in parallel."""
    st = client.statements
    return [(client.try_get, ("profile",), {"symbol": s}),
            (st, ("income-statement", s, "annual", 2), {"optional": True}),
            (st, ("balance-sheet-statement", s, "annual", 1), {"optional": True}),
            (st, ("cash-flow-statement", s, "annual", 1), {"optional": True}),
            (fetch_quote, (client, s), {})]


def peer_snapshot(s, prof, inc, bs, cf, quote=None, fx=None, reported=None):
    """One peer's row. fx(frm, to) -> rate or None: a peer reporting in another currency than its price is converted
    at today's rate (no multiples without one). reported(symbol) -> its as-reported cash flow statements, asked for
    only for a media company (split_content). A financial peer's revenue is net of interest expense and its EBITDA
    FMP's, as the company's own (to_net_revenue, financial_earnings)."""
    prof = prof[0] if isinstance(prof, list) and prof else (prof if isinstance(prof, dict) else None)
    if not prof or not inc:
        return {"symbol": s, "error": "no data (plan restriction or unknown ticker)"}
    if reported and may_hold_content(prof, inc):
        own = reported(s) or []
        share = content_share(inc, cf, own)
        inc = split_content(inc, cf, own, share) if share else inc
    prof, years = quote_price(prof, quote), build_years(inc, bs, cf)
    stmt, px = years[-1].get("currency"), prof.get("currency")
    if stmt and px and stmt != px:
        rate = fx(stmt, px) if fx else None
        if not rate:
            prof = {**prof, "marketCap": None}  # no multiples that would mix two currencies
        else:
            convert_periods(years, stmt, rate, px)
            derive_all(years)
    if company_kind(prof, years[-1]) == "financial":
        financial_earnings(years, None)
        to_net_revenue(years, None)
    return lfy_snapshot(prof, years)


def fetch_estimates(client, sym):
    est = client.try_get("analyst-estimates", symbol=sym, period="annual", page=0, limit=10)
    if est is None:  # some plans cap `limit`; retry with the smaller page size
        est = client.try_get("analyst-estimates", symbol=sym, period="annual", page=0, limit=5)
        if est is not None:
            client.unrestrict("analyst-estimates")
    return est


def last_report(earnings, today):
    """The day of the company's latest earnings report up to today (YYYY-MM-DD), from FMP's earnings calendar, or
    None."""
    days = [str(r.get("date"))[:10] for r in earnings or [] if isinstance(r, dict) and _iso(r.get("date"))]
    return max((d for d in days if d <= today.isoformat()), default=None)


def analyst_view(est, last_fy, price, today):
    """est: analyst-estimates rows (or None).

    Keeps every fiscal year after the last reported one, up to two years after the one in progress:
    normally the current fiscal year and the two after it, plus a year that has ended but is not reported yet."""
    out = {}
    if isinstance(est, list):
        rows_by_date = sorted((e for e in est if isinstance(e, dict) and re.match(r"\d{4}-\d{2}-\d{2}", str(e.get("date")))),
                              key=lambda e: str(e["date"]))

        def near_fy_end(e):
            try:
                return abs((dt.date.fromisoformat(str(e["date"])[:10]) - dt.date.fromisoformat(last_fy["date"])).days) <= 15
            except ValueError:
                return False
        future, ahead = [], 0
        for e in rows_by_date:
            d = str(e["date"])[:10]
            if d <= last_fy["date"] or near_fy_end(e):  # FMP may date the reported year a few days off
                continue
            future.append(e)
            ahead += d > today
            if ahead >= 3:
                break
        same = [e for e in rows_by_date if near_fy_end(e)]
        # Banks, exchanges and some others report gross revenue while analysts forecast net revenue: growth
        # from the reported figure would then show a fall that is only the change of basis. When the analysts'
        # figure for the last reported year is more than 5% off the reported one, growth starts from theirs.
        prev_rev = last_fy["revenue"]
        est_rev = num(same[-1], "revenueAvg", "estimatedRevenueAvg") if same else None
        if est_rev and est_rev > 0 and prev_rev and prev_rev > 0 and abs(est_rev / prev_rev - 1) > REVENUE_BASIS_GAP:
            out["revenue_basis"] = {"fy": last_fy["label"], "estimate": est_rev, "reported": prev_rev,
                                    "gap": est_rev / prev_rev - 1}
            prev_rev = est_rev
        rows = []
        for e in future:
            eps, rev = num(e, "epsAvg", "estimatedEpsAvg"), num(e, "revenueAvg", "estimatedRevenueAvg")
            d = str(e["date"])[:10]
            rows.append({
                "fy": d[:4], "date": d, "ended": d <= today, "eps_avg": eps,
                "eps_low": num(e, "epsLow", "estimatedEpsLow"), "eps_high": num(e, "epsHigh", "estimatedEpsHigh"),
                "revenue_avg": rev, "revenue_growth": yoy(rev, prev_rev),
                "ebitda_avg": num(e, "ebitdaAvg", "estimatedEbitdaAvg"),
                "analysts": num(e, "numAnalystsEps", "numberAnalystsEstimatedEps"),
                "forward_pe": pos_div(price, eps),
            })
            prev_rev = rev
        out["estimates"] = rows
        # FMP's row for the last reported year vs the reported diluted EPS: a large gap suggests the
        # estimates are on an adjusted (non-GAAP) basis, which the P/E history does not share.
        est_eps = num(same[-1], "epsAvg", "estimatedEpsAvg") if same else None
        out["last_fy_eps"] = est_eps
        if est_eps and est_eps > 0 and last_fy.get("eps") and last_fy["eps"] > 0:
            out["eps_basis"] = {"fy": last_fy["label"], "estimate": est_eps, "reported": last_fy["eps"],
                                "gap": est_eps / last_fy["eps"] - 1}
        est_ebitda = num(same[-1], "ebitdaAvg", "estimatedEbitdaAvg") if same else None
        if est_ebitda and est_ebitda > 0 and last_fy.get("ebitda") and last_fy["ebitda"] > 0:
            out["ebitda_basis"] = {"fy": last_fy["label"], "estimate": est_ebitda, "reported": last_fy["ebitda"],
                                   "gap": est_ebitda / last_fy["ebitda"] - 1}
    return out


# ============================================================ forward multiples
def _ntm(fys):
    """fys: [(fiscal_year_end_iso, value)]. Returns day_iso -> next-twelve-month value: the fiscal year in
    progress and the one after it, weighted by the time left in the year in progress (the convention behind
    published forward P/E charts). None when either year is missing or not positive: a blend across a loss
    year gives meaningless multiples."""
    fys = sorted(fys)
    keys = [d for d, _ in fys]
    ends = [dt.date.fromisoformat(d) for d in keys]

    def at(day):
        i = bisect.bisect_left(keys, day)  # first fiscal year ending on or after this day
        if i + 1 >= len(fys) or not 330 <= (ends[i + 1] - ends[i]).days <= 400:  # missing year
            return None
        left = (ends[i] - dt.date.fromisoformat(day)).days
        if left > 400:
            return None
        a, b = fys[i][1], fys[i + 1][1]
        if a <= 0 or b <= 0:
            return None
        w = min(left / 365.25, 1.0)
        return w * a + (1 - w) * b
    return at


def announced_eps(announced, prev_end, end):
    """The EPS of the fiscal year from `prev_end` to `end` as the company announced it, on the basis analysts
    forecast: its four quarters (or two half-years) added up; None when they are not all there. announced: [(date of
    the report, EPS)], oldest first. A year's last quarter is reported within about 90 days and the next year's first
    quarter 99 days or more after the year end, so the reports in between belong to the year."""
    lo, hi = (d + dt.timedelta(days=95) for d in (prev_end, end))
    rows = [(d, v) for d, v in announced if lo < d <= hi]
    gaps = [(b - a).days for (a, _), (b, _) in zip(rows, rows[1:])]
    if (len(rows) == 4 and all(55 <= g <= 135 for g in gaps)) or (len(rows) == 2 and 140 <= gaps[0] <= 225):
        return sum(v for _, v in rows)
    return None


def eps_history(earnings, years, estimate, start, same_currency=True):
    """The EPS behind the forward P/E history for the fiscal years already reported (those ending on or after
    `start`): {"basis", "reason", "eps": [(fiscal year end, label, EPS)]}. Analysts forecast adjusted EPS for most
    companies, so basis "analysts" takes the adjusted quarterly EPS the company announced (`earnings`: FMP's earnings
    calendar), when each year's quarters are there and the last year's sum is within EPS_BASIS_GAP of `estimate`, the
    analysts' figure for it. Otherwise basis "reported", the diluted EPS of the income statement, with the reason."""
    need = [i for i, y in enumerate(years) if y["date"] >= start]
    out = {"basis": "reported", "reason": None, "eps": [(y["date"], y["label"], y["eps"]) for y in years
                                                       if y["date"] >= start]}
    if not need:
        return out
    if not same_currency:  # the calendar's EPS is in the price currency, translated at the rates of the time
        return dict(out, reason="other_currency")
    announced = sorted((_iso(r.get("date")), num(r, "epsActual")) for r in earnings or []
                       if isinstance(r, dict) and _iso(r.get("date")) and num(r, "epsActual") is not None)
    if not announced:
        return dict(out, reason="no_announcements")
    eps = []
    for i in need:
        end = _iso(years[i]["date"])
        prev = _iso(years[i - 1]["date"]) if i else end - dt.timedelta(days=365)
        eps.append((years[i]["date"], years[i]["label"], announced_eps(announced, prev, end)))
    if any(v is None for _, _, v in eps):
        return dict(out, reason="quarters_missing")
    if not estimate or estimate <= 0:
        return dict(out, reason="no_estimate")
    if abs(eps[-1][2] / estimate - 1) > EPS_BASIS_GAP:
        return dict(out, reason="off_estimate")
    return {"basis": "analysts", "reason": None, "eps": eps}


def _band(vals, window, now=None):
    q = statistics.quantiles(vals, n=20, method="inclusive")  # 5% steps
    return {"p10": q[1], "p25": q[4], "median": q[9], "p75": q[14], "p90": q[17], "n": len(vals),
            "from": window[0][0], "to": window[-1][0], "now": now,
            "now_pct": sum(v <= now for v in vals) / len(vals) if now else None}


def history_problem(years, window, start, cur_shares):
    """Why the multiple history can't be trusted, as (code, text), or (None, None)."""
    # Prices are split-adjusted; statement figures may not be (or may be per ordinary share of an ADR). An
    # unadjusted split shows as a jump between two fiscal years, an ADR ratio as a gap between the latest year and
    # today. Steady issuance or buybacks (a REIT growing by share sales, an acquisition paid in shares) change
    # the count gradually, and each year's multiple uses its own count, so they do not break the history.
    sh = [y["shares"] for y in years if y.get("shares") and y["date"] >= start]
    steps = list(zip(sh, sh[1:])) + ([(sh[-1], cur_shares)] if sh and cur_shares else [])
    if any(not 0.55 <= a / b <= 1.8 for a, b in steps):
        return "share_basis", ("The share counts in the statements do not match today's share basis (for example a "
                               "stock split the statements do not reflect, an ADR ratio or several share classes), so "
                               "the multiple history is not comparable and no forward multiple range is shown.")
    if any(not 0.5 <= b / a <= 2.0 for (_, a), (_, b) in zip(window, window[1:])):
        return "price_jump", ("The price history has a one-day fall of more than 50% or rise of more than 100% "
                              "(possibly a stock split the prices do not reflect), so no forward multiple range is "
                              "shown.")
    return None, None


def multiple_bands(years, window, eps_at, ebitda_at, now_pe, now_ev_ebitda):
    """Daily forward P/E and forward EV/EBITDA over the window, on next-twelve-month EPS and EBITDA. Actual
    figures are used once a year is reported (so history reflects what the company went on to deliver; the EPS on the
    analysts' basis where eps_history has it), the analysts' average otherwise. EV uses the share count and net debt
    of the latest reported fiscal year. Non-positive denominators are left out."""
    reported = [y for y in years if y.get("shares") and y.get("net_debt") is not None]
    rep_ends = [y["date"] for y in reported]
    pe, ev = [], []
    for d, px in window:
        eps = eps_at(d)
        if eps and eps > 0:
            pe.append(px / eps)
        ebitda, j = ebitda_at(d), bisect.bisect_right(rep_ends, d) - 1
        if ebitda and ebitda > 0 and j >= 0:
            y = reported[j]
            ev.append((px * y["shares"] + y["net_debt"] + (y["minority_interest"] or 0)) / ebitda)
    # under ~6 months of usable trading days the percentiles mean little
    return (_band(pe, window, now_pe) if len(pe) >= 120 else None,
            _band(ev, window, now_ev_ebitda) if len(ev) >= 120 else None)


def _blend(w, a, b):
    return None if a is None or b is None else w * a + (1 - w) * b


def forward_bands(years, basis, series, analyst, price, today, cur_shares=None, sector_kind="general",
                  lookback_years=3, ev_meaningful=True, fx_ok=True, earnings=None, same_currency=True):
    """The distributions of the daily forward P/E and forward EV/EBITDA over the last `lookback_years` (statistics
    only, never turned into prices), with today's value on them, and the checks of the multiple histories.

    forward is today's point: next-twelve-month EPS and EBITDA, the fiscal year in progress and the one after it
    weighted by the time left in the one in progress (None without estimates for both). band_problem says why
    the forward history can't be trusted (no bands then), trailing_problem the same for every fiscal year's
    history behind history_compare. ev_meaningful=False (a captive finance arm): no EV band. fx_ok=False (statements
    and price in two currencies with no exchange rate): no bands, and both problems are "no_fx_rate". earnings and
    same_currency: for eps_history, the EPS of the reported years. ev_problem "other_basis": the analysts' EBITDA for
    the last reported year is more than EBITDA_BASIS_GAP off the company's, so today's multiple, on theirs, has no
    place in a history on the company's: no EV band."""
    estimates = analyst.get("estimates") or []
    cur, nxt = ([e for e in estimates if not e["ended"]] + [None, None])[:2]
    out = {"lookback_years": lookback_years, "pe_band": None, "ev_band": None, "band_problem": None,
           "trailing_problem": None, "ev_problem": None, "eps_history": None, "forward": None}
    nd, mi = basis.get("net_debt"), basis.get("minority_interest") or 0.0
    ev_ok = sector_kind != "financial" and ev_meaningful and nd is not None and bool(cur_shares)
    today_iso = today.isoformat()
    # both checked with or without estimates
    start = (today - dt.timedelta(days=round(365.25 * lookback_years))).isoformat()
    window = [(d, px) for d, px in series if d >= start and px]
    out["band_problem"] = history_problem(years, window, start, cur_shares)[0]
    first = min((y["date"] for y in years), default=start)
    out["trailing_problem"] = history_problem(years, [(d, px) for d, px in series if d >= first and px], first,
                                              cur_shares)[0]
    if not fx_ok:
        out["band_problem"] = out["trailing_problem"] = "no_fx_rate"
    if not (cur and nxt):
        return out
    hist = out["eps_history"] = eps_history(earnings, years, analyst.get("last_fy_eps"), start, same_currency)
    if ev_ok and abs((analyst.get("ebitda_basis") or {}).get("gap") or 0) > EBITDA_BASIS_GAP:
        ev_ok, out["ev_problem"] = False, "other_basis"

    def ntm(reported, est_key):
        return _ntm([(d, v) for d, v in reported if v is not None] +
                    [(e["date"], e[est_key]) for e in estimates if e.get(est_key) is not None])
    eps_at = ntm([(d, v) for d, _, v in hist["eps"]], "eps_avg")
    ebitda_at = ntm([(y["date"], y["ebitda"]) for y in years], "ebitda_avg")
    w = min(max((dt.date.fromisoformat(cur["date"]) - today).days, 0) / 365.25, 1.0)
    now = {"at": "now", "fy": None, "date": today_iso, "uses": [cur["fy"], nxt["fy"]], "weight": w,
           "eps": eps_at(today_iso), "eps_low": _blend(w, cur["eps_low"], nxt["eps_low"]),
           "eps_high": _blend(w, cur["eps_high"], nxt["eps_high"]), "ebitda": ebitda_at(today_iso)}
    out["forward"] = now
    if not out["band_problem"]:
        now_pe = pos_div(price, now["eps"])
        now_ev = pos_div(price * cur_shares + nd + mi, now["ebitda"]) if ev_ok else None
        pe, ev = multiple_bands(years, window, eps_at, ebitda_at, now_pe, now_ev)
        out["pe_band"] = pe
        out["ev_band"] = ev if ev_ok and now["ebitda"] and now["ebitda"] > 0 else None
    return out


# ============================================================ main
def fetch_prices(client, sym, start, end):
    try:
        return client.prices(sym, start, end)
    except FMPError as e:
        client.add_error(f"price history: {e}")
        return []


def fetch_candles(client, sym, start, end):
    """Daily open/high/low/close bars for the local page's candlestick chart, and why they are missing (or None).
    Only the page asks for them (run_page), so a failure is not added to the report's data notes."""
    try:
        bars = client.ohlc(sym, start, end)
    except InvalidKey:
        raise
    except FMPError as e:
        return [], str(e)
    return bars, None if bars else "historical-price-eod/full returned no rows"


def fetch_quote(client, sym):
    """The latest quote (price, day change, market cap, day range, timestamp), or None when the plan or data
    source has none; the profile's price, cached for a day, is then used."""
    q = client.try_get("quote", symbol=sym)
    if isinstance(q, list):
        q = q[0] if q else None
    return q if isinstance(q, dict) and (num(q, "price") or 0) > 0 else None


def us_eastern(ts):
    """A Unix timestamp as naive New York time. US daylight saving rules are computed here because
    Python on Windows has no time zone database unless the tzdata package is installed."""
    utc = dt.datetime.fromtimestamp(ts, dt.timezone.utc).replace(tzinfo=None)
    mar1, nov1 = dt.datetime(utc.year, 3, 1), dt.datetime(utc.year, 11, 1)
    start = mar1 + dt.timedelta(days=(6 - mar1.weekday()) % 7 + 7, hours=7)  # 2nd Sunday of March, 2:00 EST
    end = nov1 + dt.timedelta(days=(6 - nov1.weekday()) % 7, hours=6)       # 1st Sunday of November, 2:00 EDT
    return utc - dt.timedelta(hours=4 if start <= utc < end else 5)


def quote_price(profile, quote):
    """The profile with the quote's price, day change and market cap (the profile itself is cached for a day).
    Used for the company and for each peer, so the peer table compares prices taken at the same time."""
    if not quote:
        return profile
    px, old = num(quote, "price"), num(profile, "price")
    mcap = num(quote, "marketCap")
    if mcap is None and old and num(profile, "marketCap", "mktCap"):
        mcap = num(profile, "marketCap", "mktCap") * px / old
    profile = {**profile, "price": px}
    for k in ("changePercentage", "change"):
        if num(quote, k) is not None:
            profile[k] = num(quote, k)
    if mcap:
        profile["marketCap"] = mcap
    return profile


def apply_quote(profile, quote, series, candles=()):
    """Use the latest quote for the price, day change and market cap, and for the latest day of the price
    history (and of the page's daily bars), so each run shows the current price while the profile and the price
    history come from the cache. Returns (profile, series, candles, quote time in New York as
    'YYYY-MM-DD HH:MM'); the time is "" when the quote has no timestamp, and None when the quote was not used
    because it is older than the price history. Only the closes decide whether the quote is used, so the page's
    daily bars never change the document; bars newer than the quote are left as they are."""
    candles = list(candles or ())
    ts = num(quote, "timestamp")
    when = us_eastern(ts / 1000 if ts > 1e12 else ts) if ts and ts > 0 else None
    day = when.date().isoformat() if when else None
    if day and series and series[-1][0] > day:
        return profile, series, candles, None  # the quote is older than the price history: keep the profile's price
    profile = quote_price(profile, quote)
    px = profile["price"]
    if not when:
        return profile, series, candles, ""
    # A close for the quote's day exists once that session has opened (not on weekends or before 9:30).
    opened = when.weekday() < 5 and when.time() >= dt.time(9, 30)
    if series and (series[-1][0] == day or (series[-1][0] < day and opened)):
        series = [p for p in series if p[0] != day] + [(day, px)]
    if candles and px and (candles[-1][0] == day or (candles[-1][0] < day and opened)):
        qo, qh, ql = (v if v and v > 0 else None for v in (num(quote, "open"), num(quote, "dayHigh"), num(quote, "dayLow")))
        qv = num(quote, "volume")
        if candles[-1][0] == day:
            _, o, h, lo, _, v = candles[-1]
            candles[-1] = (day, o, max(h, qh or px, px), min(lo, ql or px, px), px, max(v or 0, qv or 0) or None)
        else:
            o = qo or px
            candles.append((day, o, max(qh or px, px, o), min(ql or px, px, o), px, qv or None))
    return profile, series, candles, when.strftime("%Y-%m-%d %H:%M")


def max_workers():
    try:
        return max(1, int(os.environ.get("FMP_MAX_WORKERS") or 6))
    except ValueError:
        return 6


def analyze(args, page=False):
    """One company's analysis: the internal result that facts.build() turns into the fa-2.0 document and run()
    reports on. It is never written to disk (only fa-2.0 is). With page=True (run_page, for ui/server.py) it also
    fetches the last year's daily bars and adds what the page's price chart shows under "page"; facts.build()
    never reads it."""
    try:
        sym = normalize_symbol(args.symbol)  # BRK.B -> BRK-B; refuses foreign listings before any API call
    except ValueError as e:
        raise SystemExit(f"Cannot analyse {args.symbol!r}: {e}") from None
    client = FMPClient(refresh=args.refresh)
    try:
        profile = client.profile(sym)
    except RestrictedEndpoint:
        raise SystemExit(f"Your FMP plan does not cover {sym} (Starter covers US listings only). "
                         f"Try the US ticker/ADR or another data source.")
    if not profile:
        raise SystemExit(f"No profile found for {sym}. Check the ticker.")

    # Everything below only depends on the ticker, so it is fetched in parallel. The client's
    # rate limiter is shared across threads, so FMP_MAX_PER_MIN still holds.
    today = dt.date.today()
    pool = ThreadPoolExecutor(max_workers=max_workers())
    futures = []

    def submit(fn, *a, **kw):
        f = pool.submit(fn, *a, **kw)
        futures.append(f)
        return f

    try:
        # first in the queue: the statements wait for it, since cached ones are asked for again after a new report
        f_earn = submit(client.try_get, "earnings", symbol=sym, limit=40)

        def st(kind, period, limit, **kw):
            return client.statements(kind, sym, period, limit, reported=last_report(f_earn.result(), today), **kw)
        # the main tables show the last `shown` fiscal years; the ones before them are for the long record alone
        shown = max(args.years, 1)
        asked = max(shown, RECORD_YEARS)
        f_inc = submit(st, "income-statement", "annual", asked)
        f_bs = submit(st, "balance-sheet-statement", "annual", asked, optional=True)
        f_cf = submit(st, "cash-flow-statement", "annual", asked, optional=True)
        # the TTM needs eight balance sheets at most: it goes back a quarter while a cash flow statement is missing
        f_q = None if args.no_ttm else (
            submit(st, "income-statement", "quarter", INTERIMS, optional=True),
            submit(st, "cash-flow-statement", "quarter", INTERIMS, optional=True),
            submit(st, "balance-sheet-statement", "quarter", 8, optional=True))
        f_seg = [submit(st, f"revenue-{by}-segmentation", "annual", 5, optional=True)
                 for by in ("product", "geographic")]
        # the last five quarters' ends: the fiscal year's end is among them
        f_own_bs = submit(client.try_get, "balance-sheet-statement-as-reported", symbol=sym, period="quarter", limit=5)
        f_sec = submit(client.try_get, "sec-filings-search/symbol", symbol=sym, page=0, limit=500,
                       **{"from": (today - dt.timedelta(days=FILINGS_DAYS)).isoformat(), "to": today.isoformat()})
        f_est = submit(fetch_estimates, client, sym)
        f_quote = submit(fetch_quote, client, sym)
        year_ago = (today - dt.timedelta(days=366)).isoformat()
        f_bars = submit(fetch_candles, client, sym, year_ago, today.isoformat()) if page else None
        f_peer_syms = submit(peer_symbols, client, sym, args.peers, args.max_peers, profile)
        market_reqs = {}
        if not args.no_market:
            # the Treasury curve 3M / 1Y ago and the returns are only shown in the --macro section
            market_reqs.update(M.rates_requests(client, today, history=args.macro))
            market_reqs.update(M.sector_requests(client, profile, today, returns=args.macro))
            if args.macro:
                market_reqs.update(M.macro_requests(client, today))
        f_market = {k: submit(fn, *a, **kw) for k, (fn, a, kw) in market_reqs.items()}

        inc_all = f_inc.result()
        if not inc_all:
            raise SystemExit(f"No income statements returned for {sym}.")
        inc = inc_all[-shown:]
        # price history starts just before the oldest fiscal year, so it waits for the income statements
        start = (dt.date.fromisoformat(str(inc[0].get("date"))[:10]) - dt.timedelta(days=10)).isoformat()
        f_px = submit(fetch_prices, client, sym, start, today.isoformat())
        # statements in another currency than the price (ADRs): today's rate and the daily rates since then
        stmt_ccy, px_ccy = inc[-1].get("reportedCurrency"), profile.get("currency")
        f_fx = (submit(fx_quote, client, stmt_ccy, px_ccy),
                submit(fx_history, client, stmt_ccy, px_ccy, start, today.isoformat())) \
            if stmt_ccy and px_ccy and stmt_ccy != px_ccy else None

        def own_statements(s, period="annual", limit=2):
            return client.try_get("cash-flow-statement-as-reported", symbol=s, period=period, limit=limit)
        f_own = [submit(own_statements, sym, period, n) for period, n in
                 (("annual", shown), ("quarter", 8))[:1 if args.no_ttm else 2]] \
            if may_hold_content(profile, inc) else []
        f_peers = [(s, [submit(fn, *a, **kw) for fn, a, kw in peer_requests(client, s)])
                   for s in f_peer_syms.result()]

        bs_all, cf_all = f_bs.result(), f_cf.result()
        bs, cf = bs_all[-shown:], cf_all[-shown:]
        qi, qc, qb = [f.result() for f in f_q] if f_q else ([], [], [])
        older, (quarters, interim_basis) = build_years(inc_all[:-shown], bs_all, cf_all), interim_periods(qi, qc)
        if f_own:  # a media company: its content amortization apart from D&A, in the years and in the quarters
            own, own_q = ([f.result() or [] for f in f_own] + [[]])[:2]
            share = content_share(inc, cf, own) or content_share(qi[-8:], qc, own_q)
            if share:
                inc, qi = split_content(inc, cf, own, share), split_content(qi, qc, own_q, share)
        years = build_years(inc, bs, cf)
        ttm = build_ttm(qi, qc, qb, years)
        latest = ttm or years[-1]   # its leases before a conversion: the two statements are in one currency
        latest["operating_leases"] = operating_leases(latest, f_own_bs.result())
        if not is_media(profile):
            borrow_depreciation(years, ttm)
        awaited = cash_flow_awaited((inc, cf), (qi, qc))
        earnings, series = f_earn.result(), f_px.result()
        est, quote = f_est.result(), f_quote.result()
        (fx_rate, fx_day), fx_hist = (f_fx[0].result(), f_fx[1].result()) if f_fx else ((None, None), [])
        candles, candles_note = f_bars.result() if f_bars else ([], None)
        peer_rates = {}

        def peer_fx(frm, to):
            if (frm, to) not in peer_rates:
                peer_rates[frm, to] = fx_quote(client, frm, to)[0]
            return peer_rates[frm, to]
        peers = [peer_snapshot(s, *(f.result() for f in fs), fx=peer_fx, reported=own_statements)
                 for s, fs in f_peers]
        market_res = {k: f.result() for k, f in f_market.items()}
    except BaseException:
        for f in futures:
            f.cancel()
        raise
    finally:
        pool.shutdown(wait=True)

    price_time = None
    if quote:
        profile, series, candles, price_time = apply_quote(profile, quote, series, candles)

    # Statements in another currency than the price: every amount is restated in the price currency at today's
    # rate (growth stays growth in the reporting currency), the analysts' figures too, and the closes behind the
    # multiple history are restated so that each day's multiple uses that day's rate. Without a rate nothing that
    # mixes the two currencies is computed.
    fx, fx_ok, series_val = None, True, series
    if f_fx:
        fx = {"from": stmt_ccy, "to": px_ccy, "rate": fx_rate, "date": fx_day, "history": bool(fx_hist)}
        if fx_rate:
            if isinstance(est, list):
                basis = estimates_in(est, years, fx_rate)
                est = convert_estimates(est, fx_rate, [g for g, c in basis.items() if c == "statements"])
            convert_periods(older + years + quarters + [ttm], stmt_ccy, fx_rate, px_ccy)
            derive_all(years, ttm)
            series_val = fx_adjusted(series, fx_hist, fx_rate) if fx_hist else series
        else:
            fx_ok = False

    sector_kind = company_kind(profile, years[-1])
    insurer = sector_kind == "financial" and "insurance" in (profile.get("industry") or "").lower()
    revenue_net = False
    if sector_kind == "financial":
        financial_earnings(years, ttm)
        ttm, revenue_net = to_net_revenue(years, ttm)
        for periods, forms in ((older, ("gross",)), (quarters, ("gross", "net"))):
            financial_earnings(periods, None)
            if revenue_net:
                net_revenue_only(periods, forms)
    captive = sym in CAPTIVE_FINANCE
    basis = ttm or years[-1]

    price, mcap = num(profile, "price"), num(profile, "marketCap", "mktCap")
    current = multiples(price, mcap, basis)
    if not fx_ok:  # the multiples and yields would divide dollars by another currency
        current = {k: (v if k in ("price", "market_cap") else None) for k, v in current.items()}

    hist = valuation_history(years, series_val) if fx_ok else []
    if series_val is not series:  # the multiples use the restated closes; the price column keeps the quoted close
        for h in hist:
            h["price"] = price_at(series, h["date"])
    hist_cmp = compare_to_history(current, hist)

    market, capm = None, None
    if not args.no_market:
        rates = M.treasury_view(M.treasury_rows(market_res), today)
        erp = M.us_erp(market_res.get("erp"))
        capm = M.capm_rate(rates, erp, num(profile, "beta"))
        market = {"rates": rates, "erp": erp, "capm": capm,
                  "sector": M.sector_context(market_res, profile, current["pe"], series, today=today)}
        if args.macro:
            now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            market["macro"] = {
                "rates": rates, "erp": erp,
                "indicators": M.indicators_view(market_res),
                "calendar": M.calendar_view(M.calendar_rows(market_res, client), now),
            }
    if args.discount is not None:
        rate, rate_src = args.discount, "user input"
    elif capm:
        rate, rate_src = capm["rate"], M.capm_note(capm)
    else:
        rate = M.FALLBACK_DISCOUNT
        rate_src = "fixed default; --no-market" if args.no_market else "fixed default; Treasury/risk-premium data unavailable"

    n = len(years) - 1
    cg = {k: cagr(years[0][k], years[-1][k], n) for k in
          ("revenue", "gross_profit", "operating_income", "net_income", "eps", "fcf", "shares")}

    # the record around the main tables (history.py), and revenue by business and by region (segments.py)
    recent = H.quarters(quarters, interim_basis, older + years, earnings) if interim_basis else \
        {"status": "skipped" if args.no_ttm else "irregular" if qi else "unavailable", "rows": []}
    announced = [r for r in earnings or [] if isinstance(r, dict) and num(r, "epsActual", "revenueActual") is not None]
    segments = S.splits(*(f.result() for f in f_seg),
                        [r for r in inc_all if r.get("reportedCurrency") == inc_all[-1].get("reportedCurrency")],
                        fx_rate if fx and fx_rate else 1.0, lender=sector_kind == "financial" and not insurer)

    analyst = analyst_view(est, years[-1], price if fx_ok else None, today.isoformat())
    # the date the price belongs to when there is no quote time: the last close of the past year
    year = [d for d, px in series if d >= (today - dt.timedelta(days=365)).isoformat() and px]
    result = {
        "symbol": sym, "as_of": today.isoformat(), "price_time": price_time,
        "last_close": year[-1] if len(year) >= 2 else None, "profile": profile,
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "method_version": F.METHOD_VERSION,
        "sector_kind": sector_kind, "captive_finance": captive,
        "insurer": insurer,
        "revenue_basis": "net_of_interest_expense" if revenue_net else "reported", "fx": fx,
        "cash_flow_awaited": awaited,
        "suspect_zeros": [{"period": y["label"], "field": k} for y in years + ([ttm] if ttm else [])
                          for k in y.get("suspect_zeros") or []],
        "years": years, "ttm": ttm, "basis": basis, "current": current, "cagr": cg,
        "quarters": recent, "next_report": H.next_report(earnings, today, recent["rows"]),
        "long_history": H.long_history(years, older), "segments": segments,
        "filings": L.filing_links(f_sec.result(), last_report(announced, today), profile.get("cik")),
        "valuation_history": hist, "history_compare": hist_cmp,
        "piotroski": piotroski(years), "altman": altman(years[-1], mcap if fx_ok else None),
        "dcf": run_dcf(years, basis, current, args, cg["revenue"], sector_kind, rate, rate_src,
                       treasury_10y=(capm or {}).get("rf"), captive=captive, fx_ok=fx_ok),
        "analyst": analyst,
        "forward_bands": forward_bands(years, basis, series_val, analyst, price, today, div(mcap, price),
                                       sector_kind=sector_kind, ev_meaningful=not captive, fx_ok=fx_ok,
                                       earnings=earnings, same_currency=not f_fx),
        "peers": peers, "market": market,
        "meta": {"network_calls": client.stats["network_calls"], "cache_hits": client.stats["cache_hits"],
                 "restricted": sorted(client.restricted), "errors": sorted(client.errors),
                 "connection": client.describe()},
    }
    if page:  # the local page's price chart: never part of fa-2.0
        result["page"] = {"prices": [list(p) for p in series if p[0] >= year_ago],
                          "candles": [list(b) for b in candles], "candles_note": candles_note,
                          "change_pct": num(profile, "changePercentage")}
    return result


def run(args):
    """One analysis as (fa-2.0 document, markdown report). main() calls it, and ui/server.py calls run_page(), so
    the command line and the page always agree."""
    return _run(args, page=False)[:2]


def run_page(args):
    """run() for ui/server.py: the same document and report, and what the page's price chart shows, which is
    never part of fa-2.0: {"prices": the last year's daily closes, "candles": its daily bars [date, open, high,
    low, close, volume] (one more API call), "candles_note": why there are none, "change_pct": the day's change
    in percent}."""
    return _run(args, page=True)


def _run(args, page):
    r = analyze(args, page=page)
    chart = r.pop("page", None)
    doc = F.build(json.loads(json.dumps(r, default=str)))  # built from its JSON form, like a result saved by v1.x
    mk = r["market"] or {}
    macro_md = None
    if mk.get("macro"):  # --macro: the dashboard, then the stock's returns against its industry, sector and SPY
        macro_md = M.render_macro(mk["macro"]) + "\n\n" + M.render_returns(mk["sector"], r["symbol"])
    calls = (r["meta"]["network_calls"], r["meta"]["cache_hits"])
    return doc, R.render(doc, macro_md=macro_md, calls=calls), chart


# accepted for one version, with a note on stderr
DEPRECATED_NOTES = (
    ("contract", "--contract is deprecated: fa-1.1 was removed in v2.0; it now writes fa-2.0, like --json"),
    ("iv", "--iv is ignored: v2.0 has no volatility range"),
    ("no_insider", "--no-insider is ignored: v2.0 fetches no insider trades"),
)


def parse_args(argv):
    ap = argparse.ArgumentParser(description="FMP fundamental analysis: the facts of one stock (fa-2.0)")
    ap.add_argument("symbol")
    ap.add_argument("--years", type=int, default=5)
    ap.add_argument("--peers", default=None)
    ap.add_argument("--max-peers", type=int, default=5)
    ap.add_argument("--discount", type=float, default=None)
    ap.add_argument("--terminal", type=float, default=0.025)
    ap.add_argument("--growth", type=float, default=None)
    ap.add_argument("--fcf-base", choices=("usual", "latest", "avg3"), default="usual")
    ap.add_argument("--no-ttm", action="store_true")
    ap.add_argument("--macro", action="store_true")
    ap.add_argument("--no-market", action="store_true")
    ap.add_argument("--json", default=None)
    ap.add_argument("--facts", default=None)
    ap.add_argument("--contract", default=None)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--iv", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--no-insider", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.macro and a.no_market:
        ap.error("--macro needs the market data that --no-market skips; use one or the other")
    return a


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    for key, note in DEPRECATED_NOTES:
        if getattr(args, key):
            print(f"({note})", file=sys.stderr)
    try:
        doc, report = run(args)
    except InvalidKey as e:
        print(f"API key problem: {e}", file=sys.stderr)
        return 2
    except FMPError as e:
        print(f"FMP error: {e}", file=sys.stderr)
        return 1
    print(report)
    text, failed = F.dumps(doc), False
    for path in (args.json, args.facts, args.contract):  # one document, under each name a caller gives
        if not path:
            continue
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as e:  # say so, and still write the other files
            print(f"Cannot write {path}: {e}", file=sys.stderr)
            failed = True
            continue
        print(f"({F.FACTS} written to {path})", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

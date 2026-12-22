"""
Offline stand-in for the FMP API, for tests and for trying the UI without a key.

FakeClient is an FMPClient whose HTTP layer answers from synthetic data built here, so analyze() runs
end to end (statements, estimates, prices, Treasury yields, industry P/E) with no network. Endpoints a
scenario does not provide answer as "not in your plan", like a restricted FMP plan.

Scenarios:
  QUAL  a growing, profitable, net-cash company whose forward P/E sits near the bottom of its range
  TRAP  a shrinking, indebted company burning cash, on a low multiple
  BANK  a regional bank (financial-sector rules)
  EXCH  an exchange / data company: in the financial sector, but analysed like other companies
  UTIL  a regulated utility: capex above operating cash flow (negative FCF), high leverage
  QTRS  a growing company with quarterly statements, so the valuation uses trailing-twelve-month figures
  ADJE  a software company whose analysts forecast adjusted EPS and EBITDA, well above the reported figures
  REIT  an industrial REIT: high payout, leverage and share issuance, EBITDA-based interest cover
  ADRX  an ADR whose statements and analyst estimates are in JPY while the price is in USD (FMP forex has JPYUSD)
  HALF  a company that reports every six months: FMP lists its half-years as quarters
  LEND  a bank whose FMP revenue is gross (interest income plus other revenue), with interest expense to net
  MDIA  a streaming company: FMP's D&A holds the amortization of its programmes, a one-time gain in the last fiscal
        year, analysts' EBITDA before the programmes' amortization
  LAGS  a company with quarterly statements whose newest quarter has no cash flow statement yet
  SEGS  a company with eleven fiscal years, twelve quarters, what analysts expected of each report, revenue by business
        and by region, and SEC filings
  PEAK  a company whose capex has jumped to 30% of revenue, with operating and finance leases, preferred stock, long-term
        investments, a one-time gain in its interest income and more diluted shares than today's market value counts

Every company has an earnings calendar (the EPS it announced each quarter); QUAL also has FMP's list of peers and
the companies of its industry.
"""
from __future__ import annotations

import datetime as dt
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from fmp_client import FMPClient, RestrictedEndpoint  # noqa: E402

TODAY = dt.date.today()
LAST_FY = TODAY.year - 1  # fiscal years end on Dec 31; the year in progress is TODAY.year


def _days(start, end):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += dt.timedelta(days=1)


def _company(sym, revenue, gm, om, shares, cash, debt, sbc_pct, fcf_ratio, interest, eps_growth_est,
             rev_growth_est, multiple_now, multiple_mid, sector, industry, beta=1.1, equity_ratio=0.45, asset_turn=1.6,
             quarters=None, adjusted=None, capex_pct=0.05, payout=0.01):
    """Five fiscal years of statements and the matching market data. revenue / gm / om / shares / cash /
    debt / fcf_ratio are per-year lists, oldest first. quarters: quarter-on-quarter growth of four quarterly
    statements after the last fiscal year (trailing-twelve-month figures). adjusted: (EPS, EBITDA) multipliers
    when analysts forecast on an adjusted basis; they then also publish a row for the last reported year."""
    inc, bs, cf = [], [], []
    for i, fy in enumerate(range(LAST_FY - 4, LAST_FY + 1)):
        date = f"{fy}-12-31"
        rev = revenue[i]
        op = rev * om[i]
        pretax = op - interest[i]
        tax = max(pretax, 0) * 0.18
        ni = pretax - tax
        assets = rev * asset_turn
        equity = assets * equity_ratio
        inc.append({"date": date, "fiscalYear": str(fy), "reportedCurrency": "USD", "revenue": rev,
                    "grossProfit": rev * gm[i], "operatingIncome": op, "ebitda": op + rev * 0.04, "ebit": op,
                    "depreciationAndAmortization": rev * 0.04, "netIncome": ni, "epsDiluted": ni / shares[i],
                    "weightedAverageShsOutDil": shares[i], "interestExpense": interest[i],
                    "incomeBeforeTax": pretax, "incomeTaxExpense": tax, "researchAndDevelopmentExpenses": rev * 0.1})
        bs.append({"date": date, "fiscalYear": str(fy), "cashAndShortTermInvestments": cash[i], "totalDebt": debt[i],
                   "longTermDebt": debt[i] * 0.9, "totalCurrentAssets": rev * 0.6, "totalCurrentLiabilities": rev * 0.35,
                   "inventory": rev * 0.05, "totalAssets": assets, "totalLiabilities": assets - equity,
                   "totalStockholdersEquity": equity, "retainedEarnings": equity * 0.7, "minorityInterest": 0,
                   "goodwillAndIntangibleAssets": rev * 0.1})
        ocf = ni * fcf_ratio[i] + rev * capex_pct
        cf.append({"date": date, "fiscalYear": str(fy), "operatingCashFlow": ocf, "capitalExpenditure": -rev * capex_pct,
                   "freeCashFlow": ocf - rev * capex_pct, "stockBasedCompensation": rev * sbc_pct,
                   "commonStockRepurchased": -rev * 0.03, "commonDividendsPaid": -rev * payout,
                   "depreciationAndAmortization": rev * 0.04})
    eps = [r["epsDiluted"] for r in inc]
    eps_x, ebitda_x = adjusted or (1.0, 1.0)
    est, e, rv = [], eps[-1] * eps_x, revenue[-1]
    for k, fy in enumerate(range(LAST_FY + 1, LAST_FY + 4)):
        e *= 1 + eps_growth_est[k]
        rv *= 1 + rev_growth_est[k]
        est.append({"symbol": sym, "date": f"{fy}-12-31", "epsAvg": e, "epsLow": e * 0.9, "epsHigh": e * 1.1,
                    "revenueAvg": rv, "ebitdaAvg": rv * (om[-1] + 0.04) * ebitda_x, "numAnalystsEps": 20 - 4 * k})

    # Daily closes: forward P/E x next-twelve-month EPS, the multiple swinging around multiple_mid over the
    # last three years and ending at multiple_now.
    fy_eps = [(dt.date(LAST_FY - 4 + i, 12, 31), v) for i, v in enumerate(eps)] + \
             [(dt.date(LAST_FY + 1 + k, 12, 31), x["epsAvg"]) for k, x in enumerate(est)]

    def ntm(d):
        for (d0, a), (_, b) in zip(fy_eps, fy_eps[1:]):
            if d <= d0:
                w = min((d0 - d).days / 365.25, 1.0)
                return w * a + (1 - w) * b
        return fy_eps[-1][1]
    rnd = random.Random(sym)
    start, prices = dt.date(LAST_FY - 4, 12, 20), []
    days = list(_days(start, TODAY))
    for j, d in enumerate(days):
        left = (len(days) - 1 - j) / 252  # years before today
        m = multiple_mid + (multiple_mid * 0.22) * math.sin(left * 2 * math.pi / 1.4 + 1.3)
        m += (multiple_now - m) * math.exp(-left * 6)  # glide to today's multiple
        m *= 1 + rnd.gauss(0, 0.01)
        prices.append((d.isoformat(), round(max(ntm(d), 0.05) * m, 2)))
    price = prices[-1][1]
    if adjusted:  # FMP also lists the analysts' figures for the last reported year, on their (adjusted) basis
        est.append({"symbol": sym, "date": f"{LAST_FY}-12-31", "epsAvg": eps[-1] * eps_x, "epsLow": eps[-1] * eps_x * 0.98,
                    "epsHigh": eps[-1] * eps_x * 1.02, "revenueAvg": revenue[-1],
                    "ebitdaAvg": inc[-1]["ebitda"] * ebitda_x, "numAnalystsEps": 24})
    q = _quarters(inc[-1], bs[-1], cf[-1], quarters) if quarters else None
    profile = {"symbol": sym, "companyName": f"{sym} Test Corp", "price": price, "marketCap": price * shares[-1],
               "beta": beta, "sector": sector, "industry": industry, "exchange": "NASDAQ",
               "exchangeShortName": "NASDAQ", "currency": "USD", "country": "US", "fullTimeEmployees": "1000",
               "description": f"Synthetic company used by the offline tests ({sym}).", "changePercentage": 0.5}
    return {"profile": profile, "inc": inc, "bs": bs, "cf": cf, "est": est, "prices": prices, "quarters": q,
            "announced_x": eps_x,
            "target": {"targetConsensus": price * 1.2, "targetMedian": price * 1.18, "targetHigh": price * 1.5,
                       "targetLow": price * 0.9}}


def _quarters(inc, bs, cf, growth):
    """Four quarterly income and cash-flow statements after the last fiscal year (each a quarter of that year's
    figures, growing `growth` a quarter) and the latest quarterly balance sheet. The last quarter ends on the
    latest quarter end before today, and at least three months after the fiscal year end."""
    ends, d = [], max(TODAY, dt.date(LAST_FY + 1, 3, 31))
    while len(ends) < 4:
        month = (d.month - 1) // 3 * 3 + 3
        end = dt.date(d.year, month, 31 if month in (3, 12) else 30)
        if end > d:
            end = dt.date(d.year - (month == 3), 12 if month == 3 else month - 3, 31 if month in (3, 6) else 30)
        ends.append(end)
        d = end - dt.timedelta(days=1)
    ends.reverse()
    flows_inc = ("revenue", "grossProfit", "operatingIncome", "ebitda", "ebit", "depreciationAndAmortization",
                 "netIncome", "epsDiluted", "interestExpense", "incomeBeforeTax", "incomeTaxExpense",
                 "researchAndDevelopmentExpenses")
    flows_cf = ("operatingCashFlow", "capitalExpenditure", "freeCashFlow", "stockBasedCompensation",
                "commonStockRepurchased", "commonDividendsPaid", "depreciationAndAmortization")
    qi, qc = [], []
    for k, end in enumerate(ends, 1):
        f = (1 + growth) ** k / 4
        meta = {"date": end.isoformat(), "fiscalYear": str(end.year), "period": f"Q{(end.month - 1) // 3 + 1}"}
        qi.append({**meta, "reportedCurrency": inc["reportedCurrency"],
                   "weightedAverageShsOutDil": inc["weightedAverageShsOutDil"], **{k2: inc[k2] * f for k2 in flows_inc}})
        qc.append({**meta, **{k2: cf[k2] * f for k2 in flows_cf}})
    grow = (1 + growth) ** 4
    qb = [{"date": ends[-1].isoformat(), "fiscalYear": str(ends[-1].year), "period": qi[-1]["period"],
           **{k2: (v * grow if isinstance(v, (int, float)) and k2 != "minorityInterest" else v)
              for k2, v in bs.items() if k2 not in ("date", "fiscalYear")}}]
    return {"income-statement": qi, "cash-flow-statement": qc, "balance-sheet-statement": qb}


def _scenarios():
    g = [1.0, 1.12, 1.25, 1.40, 1.57]
    qual = _company("QUAL", revenue=[100e9 * x for x in g], gm=[0.60, 0.61, 0.60, 0.61, 0.61],
                    om=[0.30, 0.31, 0.32, 0.33, 0.33], shares=[1.00e9, 0.99e9, 0.98e9, 0.97e9, 0.96e9],
                    cash=[40e9] * 5, debt=[20e9] * 5, sbc_pct=0.025, fcf_ratio=[1.1] * 5, interest=[0.8e9] * 5,
                    eps_growth_est=[0.12, 0.12, 0.11], rev_growth_est=[0.11, 0.10, 0.10],
                    multiple_now=19.0, multiple_mid=26.0, sector="Technology", industry="Software - Application")
    s = [1.0, 0.97, 0.93, 0.88, 0.84]
    trap = _company("TRAP", revenue=[20e9 * x for x in s], gm=[0.30, 0.28, 0.27, 0.25, 0.24],
                    om=[0.08, 0.07, 0.05, 0.035, 0.03], shares=[0.50e9, 0.52e9, 0.54e9, 0.57e9, 0.60e9],
                    cash=[1e9] * 5, debt=[9e9, 9.5e9, 10e9, 10.5e9, 11e9], sbc_pct=0.01,
                    fcf_ratio=[0.9, 0.6, 0.3, -2.5, -3.0], interest=[0.45e9, 0.5e9, 0.55e9, 0.6e9, 0.62e9],
                    eps_growth_est=[0.02, 0.03, 0.03], rev_growth_est=[-0.03, -0.01, 0.0],
                    multiple_now=7.0, multiple_mid=10.0, sector="Consumer Cyclical", industry="Department Stores",
                    equity_ratio=0.2)
    b = [1.0, 1.05, 1.10, 1.16, 1.21]
    bank = _company("BANK", revenue=[10e9 * x for x in b], gm=[1.0] * 5, om=[0.32] * 5,
                    shares=[0.30e9] * 5, cash=[30e9] * 5, debt=[40e9] * 5, sbc_pct=0.01, fcf_ratio=[1.0] * 5,
                    interest=[0.0] * 5, eps_growth_est=[0.05, 0.06, 0.06], rev_growth_est=[0.04, 0.04, 0.04],
                    multiple_now=11.0, multiple_mid=12.0, sector="Financial Services", industry="Banks - Regional",
                    equity_ratio=0.10, asset_turn=15.0)
    exch = _company("EXCH", revenue=[5e9 * x for x in g], gm=[0.80] * 5, om=[0.50] * 5, shares=[0.10e9] * 5,
                    cash=[1e9] * 5, debt=[4e9] * 5, sbc_pct=0.02, fcf_ratio=[1.1] * 5, interest=[0.15e9] * 5,
                    eps_growth_est=[0.10, 0.10, 0.10], rev_growth_est=[0.10, 0.09, 0.09],
                    multiple_now=28.0, multiple_mid=30.0, sector="Financial Services",
                    industry="Financial - Data & Stock Exchanges")
    u = [1.0, 1.04, 1.08, 1.12, 1.17]
    util = _company("UTIL", revenue=[30e9 * x for x in u], gm=[0.45] * 5, om=[0.25] * 5, shares=[0.75e9 + 0.01e9 * i for i in range(5)],
                    cash=[1e9] * 5, debt=[44e9, 46e9, 48e9, 50e9, 52e9], sbc_pct=0.003, fcf_ratio=[-0.2] * 5,
                    interest=[2.2e9, 2.3e9, 2.4e9, 2.5e9, 2.6e9], eps_growth_est=[0.06, 0.06, 0.06],
                    rev_growth_est=[0.04, 0.04, 0.04], multiple_now=16.0, multiple_mid=18.0, sector="Utilities",
                    industry="Regulated Electric", beta=0.5, equity_ratio=0.28, asset_turn=4.5)
    qtrs = _company("QTRS", revenue=[50e9 * x for x in (1.0, 1.15, 1.32, 1.50, 1.72)],
                    gm=[0.55, 0.56, 0.56, 0.57, 0.58], om=[0.22, 0.24, 0.25, 0.26, 0.27],
                    shares=[2.0e9, 2.0e9, 1.99e9, 1.98e9, 1.97e9], cash=[15e9, 18e9, 21e9, 24e9, 27e9], debt=[10e9] * 5,
                    sbc_pct=0.03, fcf_ratio=[1.05] * 5, interest=[0.4e9] * 5, eps_growth_est=[0.16, 0.14, 0.12],
                    rev_growth_est=[0.14, 0.12, 0.11], multiple_now=24.0, multiple_mid=27.0, sector="Technology",
                    industry="Software - Infrastructure", quarters=0.035)
    adje = _company("ADJE", revenue=[8e9 * x for x in (1.0, 1.2, 1.42, 1.66, 1.92)],
                    gm=[0.74, 0.75, 0.76, 0.76, 0.77], om=[0.06, 0.08, 0.10, 0.12, 0.14],
                    shares=[0.40e9, 0.41e9, 0.42e9, 0.43e9, 0.44e9], cash=[6e9] * 5, debt=[3e9] * 5, sbc_pct=0.16,
                    fcf_ratio=[2.5, 2.3, 2.1, 1.9, 1.8], interest=[0.1e9] * 5, eps_growth_est=[0.20, 0.18, 0.16],
                    rev_growth_est=[0.17, 0.15, 0.14], multiple_now=38.0, multiple_mid=45.0, sector="Technology",
                    industry="Software - Application", adjusted=(1.6, 1.25))
    reit = _company("REIT", revenue=[4e9 * x for x in (1.0, 1.06, 1.12, 1.19, 1.26)], gm=[0.72] * 5,
                    om=[0.38, 0.38, 0.39, 0.39, 0.40], shares=[0.80e9, 0.84e9, 0.88e9, 0.92e9, 0.96e9],
                    cash=[0.3e9] * 5, debt=[14e9, 15e9, 16e9, 17e9, 18e9], sbc_pct=0.004, fcf_ratio=[1.9] * 5,
                    interest=[0.50e9, 0.53e9, 0.56e9, 0.60e9, 0.64e9], eps_growth_est=[0.04, 0.05, 0.05],
                    rev_growth_est=[0.06, 0.06, 0.05], multiple_now=34.0, multiple_mid=38.0, sector="Real Estate",
                    industry="REIT - Industrial", beta=0.9, equity_ratio=0.50, asset_turn=10.0, capex_pct=0.30,
                    payout=0.55)
    return {"QUAL": qual, "TRAP": trap, "BANK": bank, "EXCH": exch, "UTIL": util,
            "QTRS": qtrs, "ADJE": adje, "REIT": reit}


def _in_currency(c, rate, currency):
    """The scenario with its statements and analyst estimates in `currency` (each USD amount / rate); the price stays
    in USD. Share counts and analyst counts are not money."""
    keep = {"date", "fiscalYear", "reportedCurrency", "period", "weightedAverageShsOutDil", "symbol", "numAnalystsEps"}

    def conv(rows):
        return [{k: (v / rate if k not in keep and isinstance(v, (int, float)) else v) for k, v in r.items()}
                for r in rows]
    c = dict(c, inc=conv(c["inc"]), bs=conv(c["bs"]), cf=conv(c["cf"]), est=conv(c["est"]))
    for r in c["inc"]:
        r["reportedCurrency"] = currency
    return c


def _interim(inc, bs, cf, ends):
    """Interim statements ending in `ends` [(year, month)], oldest first and evenly spaced: quarters, or half-years
    (which FMP lists as quarters Q2 / Q4). Each holds an equal part of its fiscal year's flows (the year after the
    last one: that one's flows x 1.1) and the balance sheet of the year (the year after: the last year's)."""
    by_fy = {int(r["fiscalYear"]): rows for rows in zip(inc, bs, cf) for r in rows[:1]}
    per_year = 12 // ((ends[1][0] - ends[0][0]) * 12 + ends[1][1] - ends[0][1])
    out = {"income-statement": [], "balance-sheet-statement": [], "cash-flow-statement": []}
    for fy, month in ends:
        r, b, f = by_fy.get(fy, by_fy[LAST_FY])
        x = (1.1 if fy > LAST_FY else 1.0) / per_year
        meta = {"date": dt.date(fy, month, 30 if month in (6, 9) else 31).isoformat(), "fiscalYear": str(fy),
                "period": f"Q{month // 3}"}
        out["income-statement"].append({**meta, "reportedCurrency": r["reportedCurrency"],
                                        "weightedAverageShsOutDil": r["weightedAverageShsOutDil"],
                                        **{k: v * x for k, v in r.items()
                                           if isinstance(v, float) and k != "weightedAverageShsOutDil"}})
        out["balance-sheet-statement"].append({**b, **meta})
        out["cash-flow-statement"].append({**meta, **{k: v * x for k, v in f.items() if isinstance(v, float)}})
    return out


def _quarter_ends(year, month, n=8):
    """The last `n` calendar quarter ends up to the one in `month` of `year`, as [(year, month)], oldest first."""
    last = year * 4 + month // 3 - 1
    return [(q // 4, q % 4 * 3 + 3) for q in range(last - n + 1, last + 1)]


def _media(c, own, content, gain):
    """The company with a D&A line of its own (`own` x revenue) and the amortization of its programmes (`content` x
    revenue), which FMP adds up to one D&A figure, and a one-time `gain` in the last fiscal year. Its own cash flow
    statements keep the two lines apart."""
    c = dict(c, inc=[dict(r) for r in c["inc"]], cf=[dict(f) for f in c["cf"]])
    for r, f in zip(c["inc"], c["cf"]):
        more = gain if r is c["inc"][-1] else 0.0
        rate = r["incomeTaxExpense"] / r["incomeBeforeTax"]
        pretax = r["incomeBeforeTax"] + more
        r.update(incomeBeforeTax=pretax, incomeTaxExpense=pretax * rate, netIncome=pretax * (1 - rate),
                 epsDiluted=pretax * (1 - rate) / r["weightedAverageShsOutDil"])
        r["depreciationAndAmortization"] = f["depreciationAndAmortization"] = r["revenue"] * (own + content)
        r["ebit"] = pretax + r["interestExpense"]     # as FMP computes the two: from pre-tax income
        r["ebitda"] = r["ebit"] + r["depreciationAndAmortization"]
    c["quarters"] = _interim(c["inc"], c["bs"], c["cf"], _quarter_ends(LAST_FY + 1, 3))

    def as_reported(rows):
        return [{"symbol": c["profile"]["symbol"], "fiscalYear": r["fiscalYear"], "period": r.get("period", "FY"),
                 "reportedCurrency": "USD", "date": r["date"],
                 "data": {"netincomeloss": r["netIncome"], "depreciationdepletionandamortization": r["revenue"] * own,
                          "costofservicesamortizationofstreamingcontentassets": r["revenue"] * content}} for r in rows]
    c["as_reported"] = {"annual": as_reported(c["inc"]), "quarter": as_reported(c["quarters"]["income-statement"])}
    return c


def _lagging(c):
    """The company with eight quarters up to June 30 after the last fiscal year. FMP has no cash flow statement for
    the newest one yet, and left the D&A of the one before at 0 in its income statement."""
    q = _interim(c["inc"], c["bs"], c["cf"], _quarter_ends(LAST_FY + 1, 6))
    q["cash-flow-statement"].pop()
    q["income-statement"][-1]["depreciationAndAmortization"] = 0
    q["income-statement"][-2]["depreciationAndAmortization"] = 0
    q["balance-sheet-statement"][-1]["totalDebt"] *= 2     # the TTM must not take this one's
    return dict(c, quarters=q)


def _peak(c):
    """The company with capex of 10, 10, 12, 14 and 20% of revenue in its fiscal years and 30% in its last four quarters
    (up to March 31 after the last fiscal year), interest income of 2% of revenue with a gain of 10B in the newest
    quarter, and leases that only its own balance sheets split. Those stop at the last fiscal year: the newest filing is
    not in yet."""
    c = dict(c, inc=[dict(r) for r in c["inc"]], bs=[dict(r) for r in c["bs"]], cf=[dict(r) for r in c["cf"]])

    def spend(income, flow, share):
        flow["capitalExpenditure"] = -income["revenue"] * share
        flow["freeCashFlow"] = flow["operatingCashFlow"] + flow["capitalExpenditure"]
    for r, b, f, share in zip(c["inc"], c["bs"], c["cf"], (0.10, 0.10, 0.12, 0.14, 0.20)):
        r.update(interestIncome=r["revenue"] * 0.02, weightedAverageShsOutDil=r["weightedAverageShsOutDil"] * 1.02)
        b.update(capitalLeaseObligations=12e9, preferredStock=3e9, minorityInterest=1e9, longTermInvestments=20e9)
        spend(r, f, share)
    c["quarters"] = q = _interim(c["inc"], c["bs"], c["cf"], _quarter_ends(LAST_FY + 1, 3))
    for r, f in list(zip(q["income-statement"], q["cash-flow-statement"]))[-4:]:
        spend(r, f, 0.30)
    q["income-statement"][-1]["interestIncome"] += 10e9
    c["own_sheets"] = [{"symbol": c["profile"]["symbol"], "fiscalYear": b["fiscalYear"], "period": b["period"],
                        "reportedCurrency": None, "date": b["date"],
                        "data": {"operatingleaseliabilitycurrent": 1.5e9, "operatingleaseliabilitynoncurrent": 5.5e9,
                                 "operatingleaserightofuseasset": 6.8e9}} for b in q["balance-sheet-statement"][:-1]]
    return c


# SEGS's revenue by business and by region in its last fiscal year, as shares of it, with the names as FMP gives them.
# "Non-US" repeats the other regions. The year before, a tenth of the revenue was in Devices instead of Cloud.
BUSINESSES = {"Cloud Services": 0.50, "Devices [Member]": 0.30, "Advertising And Other": 0.20}
REGIONS = {"UNITED STATES": 0.55, "Non-US": 0.45, "Europe": 0.25, "Asia Pacific": 0.20}


def _record(c):
    """The company with the six fiscal years before its five (each a tenth smaller than the one after it), twelve
    quarters up to March 31 after the last fiscal year, a report a month after each of them that was 4% above the
    analysts' EPS and 1% above their revenue (Q4: 5% and 2% below), revenue by business and by region, and the SEC
    filings of each report."""
    sym, c = c["profile"]["symbol"], dict(c)
    for key in ("inc", "bs", "cf"):
        first = c[key][0]
        c[key] = [{**{k: v * 1.1 ** -back if isinstance(v, float) and k != "weightedAverageShsOutDil" else v
                      for k, v in first.items()},
                   "fiscalYear": str(LAST_FY - 4 - back), "date": f"{LAST_FY - 4 - back}-12-31"}
                  for back in range(6, 0, -1)] + c[key]
    c["quarters"] = _interim(c["inc"], c["bs"], c["cf"], _quarter_ends(LAST_FY + 1, 3, 12))

    calendar, filings, edgar = [], [], "https://www.sec.gov/Archives/edgar/data/99"
    for r in c["quarters"]["income-statement"]:
        end = dt.date.fromisoformat(r["date"])
        day = end + dt.timedelta(days=30)
        eps_x, revenue_x = (0.95, 0.98) if r["period"] == "Q4" else (1.04, 1.01)
        calendar.append({"symbol": sym, "date": day.isoformat(), "epsActual": r["epsDiluted"],
                         "epsEstimated": r["epsDiluted"] / eps_x, "revenueActual": r["revenue"],
                         "revenueEstimated": r["revenue"] / revenue_x, "lastUpdated": TODAY.isoformat()})
        form = "10-K" if r["period"] == "Q4" else "10-Q"
        for later, kind, name in ((0, "8-K", "segs-ex991.htm"), (0, "4", "form4.xml"), (1, form, f"segs-{end}.htm")):
            folder = f"{edgar}/{end:%Y%m%d}{later}{kind.replace('-', '')}"
            filings.append({"symbol": sym, "cik": "0000000099", "formType": kind, "link": f"{folder}-index.htm",
                            "filingDate": f"{day + dt.timedelta(days=later)} 00:00:00",
                            "finalLink": f"{folder}/{name}"})
    ahead = max(TODAY + dt.timedelta(days=40), end + dt.timedelta(days=100))    # too late to be a listed quarter's
    calendar.append({"symbol": sym, "date": ahead.isoformat(), "epsActual": None,
                     "epsEstimated": 1.23, "revenueActual": None, "revenueEstimated": 12.3e9,
                     "lastUpdated": TODAY.isoformat()})
    c["profile"] = dict(c["profile"], cik="0000000099")

    def lists(shares):
        rows = []
        for r in c["inc"][-5:]:
            moved = 0.0 if r is c["inc"][-1] or "Cloud Services" not in shares else 0.10
            data = {k: r["revenue"] * (v - moved * (k == "Cloud Services") + moved * k.startswith("Devices"))
                    for k, v in shares.items()}
            rows.append({"symbol": sym, "fiscalYear": int(r["fiscalYear"]), "period": "FY", "reportedCurrency": None,
                         "date": r["date"], "data": data})
        return rows
    return dict(c, earnings=calendar[::-1], filings=filings[::-1], segments={
        "revenue-product-segmentation": lists(BUSINESSES), "revenue-geographic-segmentation": lists(REGIONS)})


def _more_scenarios():
    g = [1.0, 1.08, 1.17, 1.26, 1.36]
    adrx = _in_currency(_company(
        "ADRX", revenue=[30e9 * x for x in g], gm=[0.40] * 5, om=[0.12, 0.12, 0.13, 0.13, 0.14],
        shares=[1.5e9] * 5, cash=[6e9] * 5, debt=[9e9] * 5, sbc_pct=0.005, fcf_ratio=[1.0] * 5, interest=[0.2e9] * 5,
        eps_growth_est=[0.08, 0.07, 0.07], rev_growth_est=[0.06, 0.05, 0.05], multiple_now=13.0, multiple_mid=14.0,
        sector="Consumer Cyclical", industry="Auto - Parts", beta=0.9), JPYUSD[0], "JPY")
    half = _company("HALF", revenue=[12e9 * x for x in g], gm=[0.55] * 5, om=[0.20] * 5, shares=[0.8e9] * 5,
                    cash=[2e9] * 5, debt=[5e9] * 5, sbc_pct=0.01, fcf_ratio=[1.0] * 5, interest=[0.2e9] * 5,
                    eps_growth_est=[0.07, 0.07, 0.06], rev_growth_est=[0.05, 0.05, 0.05], multiple_now=15.0,
                    multiple_mid=16.0, sector="Basic Materials", industry="Industrial Materials")
    half["quarters"] = _interim(half["inc"], half["bs"], half["cf"],
                                [(LAST_FY - 1, 12), (LAST_FY, 6), (LAST_FY, 12), (LAST_FY + 1, 6)])
    b = [1.0, 1.05, 1.10, 1.16, 1.21]
    lend = _company("LEND", revenue=[20e9 * x for x in b], gm=[1.0] * 5, om=[0.45] * 5, shares=[0.5e9] * 5,
                    cash=[60e9] * 5, debt=[80e9] * 5, sbc_pct=0.01, fcf_ratio=[1.0] * 5,
                    interest=[6e9 * x for x in b], eps_growth_est=[0.05, 0.06, 0.06], rev_growth_est=[0.04, 0.04, 0.04],
                    multiple_now=11.0, multiple_mid=12.0, sector="Financial Services", industry="Banks - Diversified",
                    equity_ratio=0.10, asset_turn=15.0)
    for r in lend["inc"]:  # FMP's revenue of a bank: interest income (65%) plus other revenue
        r["interestIncome"] = r["revenue"] * 0.65
        r["operatingIncome"] = r["ebit"] = r["incomeBeforeTax"]   # and its operating income is after interest expense
        r["ebitda"] = r["ebit"] + r["depreciationAndAmortization"]
    mdia = _media(_company(
        "MDIA", revenue=[25e9 * x for x in (1.0, 1.1, 1.22, 1.38, 1.58)], gm=[0.42, 0.42, 0.43, 0.45, 0.47],
        om=[0.19, 0.18, 0.21, 0.26, 0.29], shares=[4.5e9, 4.5e9, 4.4e9, 4.35e9, 4.3e9], cash=[8e9] * 5, debt=[15e9] * 5,
        sbc_pct=0.01, fcf_ratio=[0.9] * 5, interest=[0.7e9] * 5, eps_growth_est=[0.18, 0.16, 0.15],
        rev_growth_est=[0.13, 0.11, 0.10], multiple_now=26.0, multiple_mid=30.0, sector="Communication Services",
        industry="Entertainment", adjusted=(1.0, 2.0)), own=0.01, content=0.36, gain=2.8e9)
    lags = _lagging(_company(
        "LAGS", revenue=[40e9 * x for x in g], gm=[0.45] * 5, om=[0.12] * 5, shares=[1.5e9] * 5, cash=[9e9] * 5,
        debt=[10e9] * 5, sbc_pct=0.01, fcf_ratio=[1.0] * 5, interest=[0.3e9] * 5, eps_growth_est=[0.07, 0.07, 0.07],
        rev_growth_est=[0.05, 0.05, 0.05], multiple_now=22.0, multiple_mid=25.0, sector="Consumer Cyclical",
        industry="Apparel - Footwear & Accessories"))
    segs = _record(_company(
        "SEGS", revenue=[30e9 * x for x in (1.0, 1.15, 1.30, 1.25, 1.45)], gm=[0.60, 0.61, 0.62, 0.61, 0.63],
        om=[0.25, 0.26, 0.28, 0.25, 0.29], shares=[2.0e9, 1.98e9, 1.96e9, 1.94e9, 1.92e9], cash=[12e9] * 5,
        debt=[8e9] * 5, sbc_pct=0.03, fcf_ratio=[1.0] * 5, interest=[0.3e9] * 5, eps_growth_est=[0.12, 0.11, 0.10],
        rev_growth_est=[0.10, 0.09, 0.09], multiple_now=24.0, multiple_mid=27.0, sector="Technology",
        industry="Software - Infrastructure"))
    peak = _peak(_company(
        "PEAK", revenue=[100e9 * x for x in (1.0, 1.10, 1.22, 1.36, 1.50)], gm=[0.60] * 5, om=[0.30] * 5,
        shares=[1.0e9] * 5, cash=[60e9] * 5, debt=[40e9] * 5, sbc_pct=0.05, fcf_ratio=[1.0] * 5, interest=[1.0e9] * 5,
        eps_growth_est=[0.12, 0.11, 0.10], rev_growth_est=[0.10, 0.09, 0.09], multiple_now=22.0, multiple_mid=25.0,
        sector="Technology", industry="Software - Infrastructure"))
    return {"ADRX": adrx, "HALF": half, "LEND": lend, "MDIA": mdia, "LAGS": lags, "SEGS": segs, "PEAK": peak}


def _fx_history():
    """JPYUSD: 0.0080 at the start of the price history, falling in a straight line to 0.0065 today (weekdays)."""
    days = list(_days(dt.date(LAST_FY - 4, 12, 1), TODAY))
    return [(d.isoformat(), round(0.0080 - 0.0015 * j / (len(days) - 1), 8)) for j, d in enumerate(days)]


_JPY = _fx_history()
JPYUSD = (_JPY[-1][1], _JPY)   # today's rate and the daily history
# FMP forex pairs the offline client knows (tests remove them to see what happens without a rate)
FX = {"JPYUSD": JPYUSD}

SCENARIOS = _scenarios()
SCENARIOS.update(_more_scenarios())


def _earnings(sym, c):
    """FMP's earnings calendar, newest first: the day of each report and the EPS the company announced, on the basis
    its analysts forecast (ADJE's is adjusted), an equal part of the fiscal year's for each quarter (HALF: half-year).
    The next report, still to come, has no EPS yet."""
    days = [(0, 4, 30), (0, 7, 30), (0, 10, 30), (1, 1, 30)] if sym != "HALF" else [(0, 8, 15), (1, 2, 20)]
    eps = {int(r["fiscalYear"]): r["epsDiluted"] * c["announced_x"] for r in c["inc"]}
    rows = []
    for fy in range(LAST_FY - 4, LAST_FY + 2):
        for later, month, day in days:
            date = dt.date(fy + later, month, day)
            known = fy <= LAST_FY or date <= TODAY
            rows.append({"symbol": sym, "date": date.isoformat(), "epsEstimated": None, "revenueActual": None,
                         "epsActual": eps.get(fy, eps[LAST_FY] * 1.05) / len(days) if known else None,
                         "revenueEstimated": None, "lastUpdated": TODAY.isoformat()})
            if not known:
                return rows[::-1]
    return rows[::-1]


EARNINGS = {sym: c.get("earnings") or _earnings(sym, c) for sym, c in SCENARIOS.items()}

# FMP's list of QUAL's peers, in alphabetical order as FMP gives it: a listing in Seoul and one in Shenzhen (no data
# on the plan), another share class of QUAL and three US companies
PEERS = {"QUAL": [("000660.KS", "Seoul Chips"), ("300750.SZ", "Shenzhen Cells"), ("ADJE", "ADJE Test Corp"),
                  ("EXCH", "EXCH Test Corp"), ("QUALP", "QUAL Test Corp"), ("UTIL", "UTIL Test Corp")]}
# FMP's company screener: the companies of QUAL's industry
SCREENER = {"Software - Application": ["ADJE", "QUAL", "NOPE", "QTRS", "TRAP"]}


def _between(rows, params):
    lo, hi = params.get("from", "0000"), params.get("to", "9999")
    return [r for r in rows if lo <= r["date"] <= hi]


def _market():
    tsy = [{"date": d.isoformat(), "month3": 4.0, "year2": 3.8, "year5": 3.9, "year10": 4.2, "year30": 4.6}
           for d in _days(TODAY - dt.timedelta(days=400), TODAY)]
    group_pe = {}
    for name, mid in (("Technology", 32.0), ("Software - Application", 34.0), ("Consumer Cyclical", 22.0),
                      ("Department Stores", 12.0), ("Financial Services", 15.0), ("Banks - Regional", 12.5),
                      ("Financial - Data & Stock Exchanges", 30.0), ("Utilities", 18.0), ("Regulated Electric", 17.0),
                      ("Software - Infrastructure", 36.0), ("Real Estate", 35.0), ("REIT - Industrial", 40.0)):
        rows = []
        for j, d in enumerate(_days(TODAY - dt.timedelta(days=5 * 365 + 2), TODAY)):
            rows.append({"date": d.isoformat(), "pe": round(mid * (1 + 0.15 * math.sin(j / 90)), 2), "exchange": "NASDAQ"})
        group_pe[name] = rows
    spy = [(d.isoformat(), round(500 * (1 + 0.0004) ** j, 2)) for j, d in enumerate(_days(TODAY - dt.timedelta(days=372), TODAY))]
    return tsy, group_pe, spy


TREASURY, GROUP_PE, SPY = _market()


def _insider():
    """Form 4 rows in FMP's insider-trading/search shape, newest filing first. QUAL: three directors buy
    within two months (a cluster), the CFO sells, plus awards, a tax withholding, a Form 3, an amended
    repeat of one purchase and a purchase from before the 12-month window. TRAP: only sales and a tax
    withholding. The other scenarios have no Form 4 filings."""
    def row(days_ago, name, owner, code, shares, price, form="4", cik="0000000001"):
        d = (TODAY - dt.timedelta(days=days_ago)).isoformat()
        f = (TODAY - dt.timedelta(days=days_ago - 2)).isoformat()
        return {"symbol": None, "filingDate": f, "transactionDate": d, "reportingCik": cik, "companyCik": "0000000099",
                "transactionType": code, "securitiesOwned": 50000, "reportingName": name, "typeOfOwner": owner,
                "acquisitionOrDisposition": "A" if code[:1] in "PAM" else ("D" if code else ""),
                "directOrIndirect": "D", "formType": form, "securitiesTransacted": shares, "price": price,
                "securityName": "Common Stock", "url": "https://www.sec.gov/Archives/edgar/data/0/0-index.htm"}
    q = SCENARIOS["QUAL"]["profile"]["price"]
    t = SCENARIOS["TRAP"]["profile"]["price"]
    qual = [
        row(20, "Stone Maria", "officer: EVP, CFO", "S-Sale", 4000, q * 1.02, cik="0000000011"),
        row(45, "Stone Maria", "officer: EVP, CFO", "F-InKind", 1500, q, cik="0000000011"),
        row(70, "Diaz Carlos", "director, officer: President &amp; Chief Exec Officer", "P-Purchase", 3000, q * 0.95, cik="0000000012"),
        row(70, "Diaz Carlos", "director, officer: President &amp; Chief Exec Officer", "P-Purchase", 3000, q * 0.95, form="4/A", cik="0000000012"),
        row(95, "Park Min", "director", "P-Purchase", 1500, q * 0.93, cik="0000000013"),
        row(120, "Lee Ann", "director", "P-Purchase", 2000, q * 0.9, cik="0000000014"),
        row(150, "New Director", "director", "", 0, 0, form="3", cik="0000000015"),
        row(200, "Stone Maria", "officer: EVP, CFO", "S-Sale", 6000, q * 0.98, cik="0000000011"),
        row(300, "Diaz Carlos", "director, officer: President &amp; Chief Exec Officer", "A-Award", 20000, 0, cik="0000000012"),
        row(330, "Stone Maria", "officer: EVP, CFO", "M-Exempt", 5000, q * 0.5, cik="0000000011"),
        row(420, "Lee Ann", "director", "P-Purchase", 9000, q * 0.8, cik="0000000014"),
    ]
    trap = [
        row(30, "Holt Ray", "director, officer: CEO", "S-Sale", 50000, t, cik="0000000021"),
        row(31, "Holt Ray", "director, officer: CEO", "F-InKind", 8000, t, cik="0000000021"),
        row(160, "Fox Dana", "officer: COO", "S-Sale", 12000, t * 1.1, cik="0000000022"),
    ]
    out = {k: [] for k in SCENARIOS}
    out.update(QUAL=qual, TRAP=trap)
    for k, rows in out.items():
        for r in rows:
            r["symbol"] = k
        rows.sort(key=lambda r: r["filingDate"], reverse=True)
    return out


INSIDER = _insider()


def answer(endpoint, params):
    """The synthetic response for one request, or raise RestrictedEndpoint."""
    sym = params.get("symbol")
    c = SCENARIOS.get(sym) if sym else None
    period = params.get("period", "annual")
    if endpoint == "profile" and c:
        return [c["profile"]]
    if endpoint in ("income-statement", "balance-sheet-statement", "cash-flow-statement") and c:
        if period != "annual":
            if not c["quarters"]:
                raise RestrictedEndpoint(f"{endpoint}: not included in your plan (quarterly)")
            return list(reversed(c["quarters"][endpoint][-int(params.get("limit", 4)):]))
        rows = {"income-statement": c["inc"], "balance-sheet-statement": c["bs"], "cash-flow-statement": c["cf"]}[endpoint]
        return list(reversed(rows[-int(params.get("limit", 5)):]))
    if endpoint == "cash-flow-statement-as-reported" and c and "as_reported" in c:
        return list(reversed(c["as_reported"][period][-int(params.get("limit", 5)):]))
    if endpoint == "balance-sheet-statement-as-reported" and c:
        return list(reversed(c.get("own_sheets", [])[-int(params.get("limit", 5)):]))
    if endpoint in ("revenue-product-segmentation", "revenue-geographic-segmentation") and c:
        return list(reversed(c.get("segments", {}).get(endpoint, [])))   # FMP gives every year, whatever the limit
    if endpoint == "sec-filings-search/symbol" and c:
        return [r for r in c.get("filings", []) if params["from"] <= r["filingDate"][:10] <= params["to"]]
    if endpoint == "analyst-estimates" and c:
        return list(reversed(c["est"]))
    if endpoint == "earnings" and c:
        return EARNINGS[sym][:int(params.get("limit", 100))]
    if endpoint == "stock-peers" and sym in PEERS:
        return [{"symbol": s, "companyName": name, "price": 1.0, "mktCap": 1e9} for s, name in PEERS[sym]]
    if endpoint == "company-screener":
        rows = [(s, (SCENARIOS.get(s) or {"profile": {"marketCap": 5e11}})["profile"]["marketCap"])
                for s in SCREENER.get(params.get("industry"), [])]
        return [{"symbol": s, "companyName": f"{s} Test Corp", "marketCap": m, "industry": params["industry"]}
                for s, m in rows if params["marketCapMoreThan"] < m < params["marketCapLowerThan"]]
    if endpoint == "price-target-consensus" and c:
        return [c["target"]]
    if endpoint == "quote" and c:
        p = c["profile"]
        return [{"symbol": sym, "price": p["price"], "marketCap": p["marketCap"], "changePercentage": 0.5}]
    if endpoint == "quote" and sym in FX:
        return [{"symbol": sym, "price": FX[sym][0], "timestamp": int(dt.datetime(TODAY.year, TODAY.month, TODAY.day,
                                                                               20).timestamp())}]
    if endpoint == "historical-price-eod/light" and sym in FX:
        return list(reversed(_between([{"date": d, "price": v} for d, v in FX[sym][1]], params)))
    if endpoint == "historical-price-eod/light":
        rows = c["prices"] if c else (SPY if sym == "SPY" else None)
        if rows is None:
            raise RestrictedEndpoint(f"{endpoint}: unknown symbol {sym}")
        return _between([{"date": d, "price": p} for d, p in rows], params)
    if endpoint == "historical-price-eod/full" and c:
        # daily bars for the page's candlestick chart: each opens at the previous close and trades a little beyond
        # both, on a volume that varies from day to day
        rows, bars = c["prices"], []
        for i, (d, p) in enumerate(rows):
            o = rows[i - 1][1] if i else p
            bars.append({"date": d, "open": o, "high": round(max(o, p) * 1.006, 2), "low": round(min(o, p) * 0.994, 2),
                         "close": p, "volume": 2_000_000 + 150_000 * (i * 7 % 11)})
        return list(reversed(_between(bars, params)))
    if endpoint == "insider-trading/search" and c:
        page, limit = int(params.get("page", 0)), int(params.get("limit", 100))
        return INSIDER[sym][page * limit:(page + 1) * limit]
    if endpoint == "treasury-rates":
        return list(reversed(_between(TREASURY, params)))
    if endpoint == "market-risk-premium":
        return [{"country": "United States", "totalEquityRiskPremium": 4.6}]
    if endpoint in ("historical-sector-pe", "historical-industry-pe"):
        name = params.get("sector") or params.get("industry")
        rows = GROUP_PE.get(name)
        if rows is None:
            return []
        key = "sector" if "sector" in params else "industry"
        return [dict(r, **{key: name}) for r in _between(rows, params)]
    if endpoint in ("historical-sector-performance", "historical-industry-performance"):
        return [{"date": r["date"], "averageChange": 0.03} for r in _between(TREASURY, params)]
    raise RestrictedEndpoint(f"{endpoint}: not included in your plan (offline test data)")


class FakeClient(FMPClient):
    """FMPClient answering from the synthetic scenarios above; no network, no cache."""

    def __init__(self, *a, **kw):
        kw.update(api_key="offline-test", use_cache=False)
        super().__init__(*a, **kw)

    def _fetch(self, endpoint, params):
        self._count("network_calls")
        return answer(endpoint, params)

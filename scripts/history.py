"""
The record around the main tables (fa-2.0: quarters, next_report, long_history): the last eight quarters with what the
company announced beside what analysts expected, the date of its next report, and the fiscal years before the main ones.

analyze.py hands in the periods as it read them from FMP's statements (oldest first, in one currency, a lender's revenue
net of interest expense) and FMP's earnings calendar; nothing is fetched here, and only the result's dicts go out.
"""
from __future__ import annotations

import statistics

from fmp_client import iso_day

SHOWN = 8                  # interim periods given: quarters, or half-years for a company that reports every six months
ANNOUNCED = (5, 95)        # days after a period's end within which its results come out
YEAR_AGO = (345, 385)      # days between a period and the same one a year before
# A fiscal year whose periods add up to another figure than its annual statement: off by more than this share of the
# figure, and of the year's revenue (a small profit is easily 10% off).
SUM_GAPS = {"revenue": (0.02, 0.0), "operating_income": (0.10, 0.01), "net_income": (0.10, 0.01), "fcf": (0.10, 0.01)}
MARGIN_JUMP = 0.10         # a gross margin that moves by more than this without the operating margin: see _two_costs
REVENUE_BASIS = (2 / 3, 1.5)  # announced / statement revenue outside this: not the revenue the statements hold
LONG_YEARS, LONG_MORE = 7, 2  # a long record has at least so many years, and so many more than the main tables
YEAR_LENGTH = (350, 385)   # days between two fiscal year ends in a row
SHARE_STEP = (0.55, 1.8)   # diluted shares of two years in a row outside this ratio: see long_history


def _number(row, key):
    v = (row or {}).get(key)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def _days(a, b):
    return (iso_day(b["date"]) - iso_day(a["date"])).days


def _announcement(period, calendar):
    """The calendar's row about the period: the only one within ANNOUNCED days of its end, or None."""
    rows = [r for r in calendar if ANNOUNCED[0] <= _days(period, r) <= ANNOUNCED[1]]
    return rows[0] if len(rows) == 1 else None


def sum_gaps(periods, basis, years):
    """Where the periods of a fiscal year add up to another figure than its annual statement has, because one of the
    two was restated (a business sold, spun off or merged since: Honeywell's aerospace) or FMP counted a one-time item
    in one of them alone: [{"fy", "field", "periods": their sum, "annual", "ends": their end dates}]."""
    out = []
    for y in years:
        rows = [p for p in periods if -10 <= _days(p, y) <= 350]
        if len(rows) != (4 if basis == "quarters" else 2):
            continue
        for k, (of_figure, of_revenue) in SUM_GAPS.items():
            parts, annual = [p.get(k) for p in rows], y.get(k)
            if annual is None or None in parts:
                continue
            gap = abs(sum(parts) - annual)
            if gap > of_figure * abs(annual) and gap > of_revenue * abs(y.get("revenue") or 0):
                out.append({"fy": y["label"], "field": k, "periods": sum(parts), "annual": annual,
                            "ends": {p["date"] for p in rows}})
    return out


def _two_costs(rows):
    """True when the gross margin jumps between two periods and the operating margin does not go with it: FMP then
    counts some costs as cost of sales in one of them and not in the other (Oracle, Verizon, Unilever), so the gross
    margins do not compare."""
    for a, b in zip(rows, rows[1:]):
        if None in (a["gross_margin"], b["gross_margin"], a["operating_margin"], b["operating_margin"]):
            continue
        gross, operating = (b[k] - a[k] for k in ("gross_margin", "operating_margin"))
        if min(abs(gross), abs(gross) - (operating if gross > 0 else -operating)) > MARGIN_JUMP:
            return True
    return False


def quarters(periods, basis, years, calendar):
    """The last SHOWN of `periods`: {"status": "ok", "basis", "rows", "withheld", "sum_gaps"}.

    Each row gets "revenue_yoy", the change on the same period a year before (None when either is in a fiscal year
    whose periods do not add up to its revenue), and from the calendar "report_date" and the announced and expected EPS
    and revenue. Those are on the basis the company announces and analysts forecast (often adjusted), so they compare
    with each other, not with the statements. withheld: ["gross_margin"] when FMP's do not compare (_two_costs)."""
    calendar = [r for r in calendar or [] if isinstance(r, dict) and iso_day(r.get("date"))]
    gaps = sum_gaps(periods, basis, years)
    unclear = {d for g in gaps if g["field"] == "revenue" for d in g["ends"]}
    rows, compared = [], set()
    for p in periods[-SHOWN:]:
        before = next((q for q in periods if YEAR_AGO[0] <= _days(q, p) <= YEAR_AGO[1]), {})
        ends, now, then = {p["date"], before.get("date")}, p.get("revenue"), before.get("revenue")
        compared |= ends
        r = _announcement(p, calendar)
        rows.append(dict(
            p, revenue_yoy=now / then - 1 if now is not None and (then or 0) > 0 and not ends & unclear else None,
            report_date=str(r["date"])[:10] if r else None,
            eps_announced=_number(r, "epsActual"), eps_estimate=_number(r, "epsEstimated"),
            revenue_announced=_number(r, "revenueActual"), revenue_estimate=_number(r, "revenueEstimated")))
    withheld = ["gross_margin"] if _two_costs(rows) else []
    rows = [dict(r, **dict.fromkeys(withheld)) for r in rows]
    shown = {r["date"] for r in rows}
    return {"status": "ok", "basis": basis, "rows": rows, "withheld": withheld,
            "sum_gaps": [{k: v for k, v in g.items() if k != "ends"} for g in gaps
                         if g["ends"] & (compared if g["field"] == "revenue" else shown)]}


def next_report(calendar, today, rows=()):
    """The company's next report in FMP's calendar: {"date", "eps_estimate", "revenue_estimate"}, or None. rows:
    quarters()'s rows; without announced revenue near the statements' in them, the expected revenue is left out (it is
    on another basis, or in another unit)."""
    ahead = sorted((r for r in calendar or [] if isinstance(r, dict) and iso_day(r.get("date"))
                    and iso_day(r["date"]) >= today and _number(r, "epsActual") is None), key=lambda r: str(r["date"]))
    if not ahead:
        return None
    pairs = [q["revenue_announced"] / q["revenue"] for q in rows if q.get("revenue_announced") and q.get("revenue")]
    same = pairs and REVENUE_BASIS[0] <= statistics.median(pairs) <= REVENUE_BASIS[1]
    return {"date": str(ahead[0]["date"])[:10], "eps_estimate": _number(ahead[0], "epsEstimated"),
            "revenue_estimate": _number(ahead[0], "revenueEstimated") if same else None}


def long_history(years, older):
    """The main tables' `years` with the `older` fiscal years before them: {"status", "rows", "per_share_from",
    "withheld"} (as in quarters()).

    It goes back until a year is missing, or has another length or currency or no revenue (as for a lender's year that
    cannot be given net of interest expense). EPS and shares go back to the year `per_share_from` only when a listing,
    a merger or a split FMP did not adjust for changed the share count between two years. status "not_longer" without
    rows: fewer than LONG_YEARS years, or not LONG_MORE more than the main tables."""
    chain = list(older) + list(years)
    first = len(chain) - 1
    while first > 0:
        a, b = chain[first - 1], chain[first]
        if a.get("currency") != b.get("currency") or not a.get("revenue") \
                or not YEAR_LENGTH[0] <= _days(a, b) <= YEAR_LENGTH[1]:
            break
        first -= 1
    chain = chain[first:]
    if len(chain) < max(LONG_YEARS, len(years) + LONG_MORE):
        return {"status": "not_longer", "rows": []}
    since = len(chain) - 1
    while since > 0:
        a, b = chain[since - 1].get("shares"), chain[since].get("shares")
        if a and b and not SHARE_STEP[0] <= a / b <= SHARE_STEP[1]:
            break
        since -= 1
    withheld = ["gross_margin"] if _two_costs(chain) else []
    rows = [dict(y, **dict.fromkeys(withheld + (["eps", "shares"] if i < since else []))) for i, y in enumerate(chain)]
    return {"status": "ok", "rows": rows, "per_share_from": chain[since]["label"] if since else None,
            "withheld": withheld}

"""
Revenue by business and by region, from FMP's two lists (revenue-product-segmentation and
revenue-geographic-segmentation), which FMP reads out of the tagged tables of each annual report.

The lists are uneven: some leave lines out, some hold a subtotal beside its parts ("Non-US" beside the regions), some
stopped years ago, and companies rename or regroup their lines. So a list is only used when it adds up to the revenue
of its fiscal year; otherwise the split has a status saying what is wrong with it, and no lines. analyze.py puts both
splits into the fa-2.0 document (segments.business, segments.region) and scripts/facts_report.py shows them.
"""
from __future__ import annotations

import re

from fmp_client import iso_day

ADDS_UP = 0.02      # the lines add up to the revenue within this: they are the whole of it
MIN_COVERED = 0.90  # lines that cover at least this much of the revenue are shown, with a row for the rest
MAX_LAG = 385       # days the newest list may lag the last fiscal year: a 10-K comes weeks after the results
# A line that is exactly what the list has too much repeats other lines (Unilever's "Americas"). Exactly, as a share of
# the revenue: a line that repeats nothing can be near it (Deere's regions were 10.1% over its revenue after interest in
# one year, and Asia was 10.2% of that)
SAME_VALUE = 0.0001
# With more than this much of the revenue in lines without a counterpart in the other year, the company has regrouped
# its lines, and those that kept their name may hold other things too: no growth per line. Unless only names have
# changed (Microsoft's Gaming is Xbox now): as many lines are gone as are new, and each pair is of about the same size
REGROUPED, SAME_SIZE = 0.10, (0.8, 1.25)
# How FMP names lines that add up others (they may be further off, up to ADDS_UP: a region missing from the parts)
SUBTOTAL = re.compile(r"^(?:outside the us|total|foreign|non-?us)\b|concentration risk", re.I)
REGIONS = {"korea, republic of": "South Korea", "taiwan, province of china": "Taiwan", "viet nam": "Vietnam",
           "non-us": "Outside the US", "non us": "Outside the US", "non-united states": "Outside the US",
           "europe/middle east/africa": "EMEA"}


def _number(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else 0.0


def line_name(name, region):
    """FMP's name of a line as a reader knows it: without the taxonomy's words, spaced capitals joined ("H U M I R A"),
    small words in small letters, and a region written in capitals in normal case."""
    s = " ".join(re.sub(r"\[member\]|\(segment\)", " ", str(name), flags=re.I).replace("|", "/").split())
    s = re.sub(r"\b[A-Z](?: [A-Z])+\b", lambda m: m.group(0).replace(" ", ""), s)
    s = re.sub(r" (?:Segment|Member)$", "", s)
    if region:
        s = REGIONS.get(s.lower()) or (re.sub(r"\bU[ks]\b", lambda m: m.group(0).upper(), s.title())
                                       if s.isupper() and len(s) > 4 else s)
    return re.sub(r"(?<= )(?:And|Of|The|For|In)(?= )", lambda m: m.group(0).lower(), s)


def _key(name):
    """A name for comparing two years: without case and punctuation ("Asia-Pacific" is "Asia Pacific")."""
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def _lines(row, region):
    """{name: amount} of one fiscal year's list, without its empty lines."""
    out = {}
    for name, v in ((row or {}).get("data") or {}).items():
        if _number(v):
            name = line_name(name, region)
            out[name] = out.get(name, 0.0) + _number(v)
    return {name: v for name, v in out.items() if v}


def _rows(answer, region=False):
    """FMP's rows that hold lines, oldest first."""
    rows = [r for r in answer if isinstance(r, dict) and iso_day(r.get("date")) and _lines(r, region)] \
        if isinstance(answer, list) else []
    return sorted(rows, key=lambda r: str(r["date"]))


def _without_subtotal(lines, total):
    """The lines without the one that repeats others: it is as large as what the list has too much against `total`.
    None when no line is."""
    excess = sum(lines.values()) - total
    fits = [(abs(v - excess) / total, name) for name, v in lines.items()
            if abs(v - excess) <= (ADDS_UP if SUBTOTAL.search(name) else SAME_VALUE) * total]
    if len(lines) < 4 or excess <= ADDS_UP * total or not fits:
        return None
    return {k: v for k, v in lines.items() if k != min(fits)[1]}


def _whole(lines, totals):
    """(the lines to show, the revenue they are a split of, how much of it they cover). The revenue is the one of
    `totals` they add up to, else the first."""
    for total in totals:
        for some in (lines, _without_subtotal(lines, total)):
            if some and abs(sum(some.values()) / total - 1) <= ADDS_UP:
                return some, total, sum(some.values()) / total
    return lines, totals[0], sum(lines.values()) / totals[0]


def _revenues(year, lender):
    """The revenue a list may be a split of: FMP's, which is before a lender's interest expense, or, for a lender, the
    one after it, which its filings show. For other companies the second would hide what a list leaves out: AbbVie's
    lacks 5% of the revenue, and its interest is another 5%."""
    revenue, interest = _number(year["revenue"]), _number(year.get("interestExpense"))
    return [revenue] + ([revenue - interest] if lender and 0 < interest < revenue else [])


def split(answer, income, region=False, others=(), lender=False):
    """One split, of the newest fiscal year FMP has it for: {"status", "period", "previous", "covered", "yoy_status",
    "lines": [{"name", "revenue", "previous", "yoy", "share"}]}, the largest line first.

    answer: FMP's list; income: the annual income statements it is set against; others: the names of the lines by
    business, which FMP also gives as the regions of some companies; lender: a bank, broker or card company (see
    _revenues). The status is "ok", or, without lines:
    "unavailable" (FMP has no list), "stale" (its newest one is more than a fiscal year old), "one_line", "partial" (it
    covers less than MIN_COVERED of the revenue), "overlap" (more than all of it) or "same_as_business". yoy_status is
    "ok", or why the lines have no growth: "no_list" (none of the year before), "other_total" (that one does not add up
    to its year's revenue: Honeywell's still has the business it spun off since, which the income statement no longer
    has) or "regrouped" (its lines are different ones)."""
    out = {"status": "unavailable", "period": None, "previous": None, "covered": None, "yoy_status": "no_list",
           "lines": []}
    rows = _rows(answer, region)
    years = sorted(((iso_day(y["date"]), y) for y in income
                    if iso_day(y.get("date")) and _number(y.get("revenue")) > 0), key=lambda x: x[0])
    if not rows or not years:
        return out

    def fiscal_year(row):
        """(its label, its income statement or None)"""
        day = iso_day(row["date"])
        y = next((y for d, y in years if abs((d - day).days) <= 10), None)
        return f"FY{(y or row).get('fiscalYear') or day.year}", y

    day = iso_day(rows[-1]["date"])
    out["period"], year = fiscal_year(rows[-1])
    if not year or (years[-1][0] - day).days > MAX_LAG:
        return dict(out, status="stale")
    lines, total, covered = _whole(_lines(rows[-1], region), _revenues(year, lender))
    out["covered"] = covered
    if len(lines) < 2:
        return dict(out, status="one_line")
    if {_key(k) for k in lines} <= {_key(k) for k in others}:
        return dict(out, status="same_as_business")
    if not MIN_COVERED <= covered <= 1 + ADDS_UP:
        return dict(out, status="partial" if covered < 1 else "overlap")

    before = next((r for r in reversed(rows[:-1]) if 350 <= (day - iso_day(r["date"])).days <= 385), None)
    label, was = fiscal_year(before) if before else (None, None)
    earlier = {}
    if was:
        out["previous"] = label
        found, base, share = _whole(_lines(before, region), _revenues(was, lender))
        earlier, now = ({_key(k): v for k, v in some.items()} for some in (found, lines))
        gone, new = (sorted(a[k] for k in a if k not in b) for a, b in ((earlier, now), (now, earlier)))
        names_only = len(gone) == len(new) and all(SAME_SIZE[0] <= w / v <= SAME_SIZE[1] for v, w in zip(gone, new))
        regrouped = max(sum(map(abs, gone)) / base, sum(map(abs, new)) / total) > REGROUPED and not names_only
        out["yoy_status"] = "other_total" if not MIN_COVERED <= share <= 1 + ADDS_UP else \
            "regrouped" if regrouped else "ok"
        earlier = earlier if out["yoy_status"] == "ok" else {}
    for name, v in sorted(lines.items(), key=lambda x: -abs(x[1])):
        was = earlier.get(_key(name))
        out["lines"].append({"name": name, "revenue": v, "previous": was,
                             "yoy": v / was - 1 if was and was > 0 and v > 0 else None, "share": v / total})
    return dict(out, status="ok")


def splits(business, region, income, rate=1.0, lender=False):
    """Both splits, with the amounts times `rate` (the exchange rate the statements are converted at)."""
    newest = _rows(business)[-1:]
    out = {"business": split(business, income, lender=lender),
           "region": split(region, income, True, _lines(newest[0], True) if newest else (), lender)}
    for s in out.values():
        for line in s["lines"]:
            line["revenue"] *= rate
            line["previous"] = None if line["previous"] is None else line["previous"] * rate
    return out

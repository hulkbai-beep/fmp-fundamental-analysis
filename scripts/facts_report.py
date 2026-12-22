#!/usr/bin/env python3
"""
The facts report: one fa-2.0 document (scripts/facts.py) as markdown, in English; the web page translates it.

analyze.py prints it, the web page shows it, and the decision engine loads this file by path to show runs it
converted from older versions, so it uses the standard library only and imports none of the skill's modules.
It shows the statements, ratios, multiples and standard models the document holds, and nothing else: no score,
label, flag, price level, price target or margin of safety, and the distributions of the forward multiples are
statistics only, never turned into prices.

  render(f, macro_md=None, calls=None) -> str
    f           a fa-2.x document
    macro_md    the body of the rates & macro section (analyze.py --macro); None: no such section
    calls       (network calls, cache hits) for the data notes; None: no such line
"""
from __future__ import annotations

import statistics

# Company types other than "general" (company.kind), and the measures named in company.not_meaningful.
KINDS = {
    "financial": "Financial company",
    "fee_financial": ("Fee-based financial company (exchange, data provider, insurance broker, payment network or "
                      "asset manager), analysed like other companies; clearing margin and client money may sit on "
                      "its balance sheet"),
    "reit": "REIT; net income is after property depreciation",
    "utility": "Regulated utility, capital-heavy",
}
MEASURES = {"gross_margin": "gross margin", "ev_ebitda": "EV/EBITDA", "ev_sales": "EV / sales",
            "fcf": "free cash flow", "dcf": "DCF", "altman": "Altman Z", "current_ratio": "current ratio",
            "pe": "P/E", "quick_ratio": "quick ratio", "interest_coverage": "interest coverage",
            "net_debt": "net debt", "net_debt_to_ebitda": "net debt / EBITDA", "debt_to_equity": "debt / equity",
            "enterprise_value": "enterprise value", "roic": "ROIC", "piotroski": "Piotroski F-score"}
CAPTIVE_NOTE = ("**Captive finance arm:** the company lends to its customers and dealers (vehicle or equipment loans "
                "and leases), and that lender's borrowing is in the consolidated debt.")
REVENUE_NET_NOTE = ("Revenue is net of interest expense (FMP's revenue, which includes interest income, less interest "
                    "expense), roughly as banks report it and analysts forecast it; margins, growth and P/S use it.")
PIOTROSKI_TESTS = {
    "roa_positive": "ROA > 0", "ocf_positive": "Operating cash flow > 0", "roa_improved": "ROA improved",
    "ocf_above_net_income": "Cash flow > net income (accruals)", "leverage_fell": "Long-term leverage fell",
    "current_ratio_improved": "Current ratio improved", "no_dilution": "No net share dilution",
    "gross_margin_improved": "Gross margin improved", "asset_turnover_improved": "Asset turnover improved",
}
# Why the multiple history is not comparable (valuation.vs_own_history.status, forward_band.status).
HISTORY_PROBLEMS = {
    "share_basis": ("The share counts in the statements do not match today's share basis (for example a stock "
                    "split the statements do not reflect, an ADR ratio or several share classes)"),
    "price_jump": ("The price history has a one-day fall of more than 50% or rise of more than 100% (possibly a "
                   "stock split the prices do not reflect)"),
    "no_fx_rate": "The statements are in another currency than the price and FMP has no exchange rate",
}
# Items outside operating income of more than this share of the pre-tax profit: the P/E on operating profit is shown,
# and a quarter is named when they are in its announced EPS and that is more than EPS_GAP off the analysts' average.
NON_OPERATING_SHARE = 0.15
EPS_GAP = 0.10
# A quarter's revenue growth below the first, or above the growth of the quarter before by more than the second: a
# business may have been bought, sold or spun off.
REVENUE_FALL, REVENUE_JUMP = -0.20, 0.40
SPLIT_LINES, WHOLE = 8, 0.98  # lines of a revenue split shown (the smaller ones are added up); all of the revenue
# A tax rate outside these is a one-time tax item: the P/E on operating profit takes the standard rate (analyze.py).
USUAL_TAX_RATES, STANDARD_TAX_RATE = (0.0, 0.5), 0.21
# Why the forward P/E's history uses diluted EPS for the reported years (valuation.forward_band.eps_history.reason).
EPS_REASONS = {
    "other_currency": ("the company reports in another currency than its price, and FMP does not say which one its "
                       "quarterly EPS list is in"),
    "no_announcements": "FMP gave no quarterly EPS announcements for the company",
    "quarters_missing": "FMP's list of the quarterly EPS the company announced has gaps",
    "no_estimate": "there is no analysts' figure for the last reported year to check the announced EPS against",
    "off_estimate": ("the quarterly EPS the company announced does not add up to the analysts' figure for the last "
                     "reported year"),
}
# The statement figures named in quarters.sum_gaps, and why a revenue split is not shown (segments.*.status).
STATEMENT_NAMES = {"revenue": "revenue", "operating_income": "operating income", "net_income": "net income",
                   "fcf": "free cash flow"}
SPLIT_PROBLEMS = {
    "unavailable": "FMP has none for this company",
    "stale": "the newest one FMP has is of {period}",
    "one_line": "FMP's list has one line only",
    "partial": "FMP's list covers {covered} of the revenue",
    "overlap": "lines of FMP's list overlap (they add up to {covered} of the revenue)",
    "same_as_business": "FMP's list repeats the one by business",
}
NO_SPLIT_YOY = {  # segments.*.yoy_status, in words
    "no_list": "FMP has no list of the year before, so there is no growth per line.",
    "other_total": "FMP's list for {period} does not add up to that year's revenue, so there is no growth per line.",
    "regrouped": "The lines of {period} are different ones, so there is no growth per line.",
}
INTERIM_PROBLEMS = {"unavailable": "FMP has no interim statements for this company",
                    "irregular": "FMP's interim statements do not follow each other at regular intervals"}
GROWTH_SOURCES = {"user": "user input", "revenue_cagr_clamped_0_15": "historical revenue CAGR, clamped to 0-15%",
                  "default_5pct": "default (no usable revenue history)"}
DCF_SKIPS = {
    "skipped_financial": "Financial-sector company: an FCF-based DCF is not meaningful, so none is computed.",
    "skipped_captive_finance": ("Industrial company with a captive finance arm: its loan book's debt and cash flows "
                                "are in the consolidated figures, so an FCF-based DCF is not meaningful and none is "
                                "computed."),
    "no_fx_rate": ("The statements are in another currency than the price and FMP has no exchange rate, so no DCF is "
                   "computed."),
    "fcf_not_positive": "The starting cash flow is not positive, so no DCF is computed.",
    "fcf_missing": "FMP has no free cash flow for the period the valuation uses, so no DCF is computed.",
    "invalid_inputs": "DCF inputs invalid (discount rate must exceed terminal growth).",
}
REVERSE_DCF = {
    "below_range": "Reverse DCF: the implied growth is below -50% a year, outside the range searched.",
    "above_range": "Reverse DCF: the implied growth is above 100% a year, outside the range searched.",
    "not_computable": "Reverse DCF: not computable.",
}


# ---------------------------------------------------------------------------- formatting (as analyze.py)
def money(v):
    if v is None:
        return "n/a"
    a, s = abs(v), "-" if v < 0 else ""
    for div_, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div_:
            return f"{s}{a / div_:.2f}{suf}"
    return f"{s}{a:.0f}"


def change(v):
    """An amount added (+) or taken off (-)."""
    return ("+" if v is not None and v > 0 else "") + money(v)


def txt(v):
    return "n/a" if v is None else str(v)


def one_line(v):
    """A text from FMP (a name, an endpoint, an error) on one line: a line break inside it (\\r, \\n, U+2028,
    U+2029) would split a list item or a table row."""
    return "n/a" if v is None else " ".join(str(v).split())


def pct(v):
    if v is None:
        return "n/a"
    return "0.0%" if abs(v) < 0.0005 else f"{v * 100:.1f}%"


def pct_digits(v, digits):
    """A percentage with fixed decimals, as macro.py prints yields (2) and percentiles (0)."""
    return "n/a" if v is None else f"{v * 100:.{digits}f}%"


def mult(v):
    if v is None:
        return "n/a"
    return "0.0x" if abs(v) < 0.05 else f"{v:.1f}x"


def ratio(v):
    return "n/a" if v is None else f"{v:.2f}"


def per_share(v):
    return "n/a" if v is None else f"{v:,.2f}"


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def metric_rows(periods, spec):
    """spec: [(label, key, formatter, CAGR text, or False for no CAGR column)]"""
    rows = []
    for label, key, f, extra in spec:
        row = [label] + [f(p.get(key)) for p in periods]
        if extra is not False:
            row.append(extra if isinstance(extra, str) else "")
        rows.append(row)
    return rows


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# ---------------------------------------------------------------------------- reading the document
def get(d, *path):
    """d[k1][k2]..., or None where a level is missing or null."""
    for k in path:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def latest(f, block, key):
    """The latest fiscal year's value in a statements / metrics column."""
    col = get(f, block, key) or []
    return col[-1] if col else None


def pos_div(a, b):
    return a / b if a is not None and b is not None and b > 0 else None


def no_fx_rate(f):
    """Statements and price in two currencies and no exchange rate (data_quality.currency_mismatch since 2.1.0;
    in 2.0.0 the mismatch only meant the figures were mixed)."""
    return bool(get(f, "data_quality", "currency_mismatch")) and get(f, "method_version") != "2.0.0"


def median(vals):
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def periods(f):
    """The columns of the statement tables, oldest first: each fiscal year, then the TTM when there is one, as
    dicts of the statement and metric values under their fa-2.0 names."""
    blocks = [f.get("statements") or {}, f.get("metrics") or {}]
    out = []
    for i, label in enumerate(blocks[0].get("period") or []):
        p = {}
        for b in blocks:
            p.update({k: col[i] if i < len(col) else None for k, col in b.items() if isinstance(col, list)})
        out.append(dict(p, label=label or p.get("end") or "n/a"))
    if f.get("ttm"):
        out.append(dict(f["ttm"], label=f["ttm"].get("period") or "TTM"))
    return out


def rows_of(block):
    """A block of columns (quarters, long_history) as one dict per period, oldest first."""
    n = len(get(block, "period") or [])
    cols = {k: col for k, col in (block or {}).items() if isinstance(col, list) and len(col) == n}
    return [{k: col[i] for k, col in cols.items()} for i in range(n)]


def price_text(f):
    px = f.get("price") or {}
    return per_share(px.get("value")) + (f" {px['currency']}" if px.get("currency") else "")


# ---------------------------------------------------------------------------- sections
def header(f):
    c, px, per = f.get("company") or {}, f.get("price") or {}, f.get("periods") or {}
    out = [f"# {f.get('ticker')} - {one_line(c['name'])}" if c.get("name") else f"# {f.get('ticker')}"]
    sector, industry, exchange = (one_line(c.get(k) or None) for k in ("sector", "industry", "exchange"))
    out.append(f"{sector} / {industry} | {exchange} | Price {price_text(f)} | Market cap {money(c.get('market_cap'))} "
               f"| Beta {ratio(c.get('beta'))}")
    fys, ccy = per.get("fiscal_years") or [], c.get("statement_currency") or px.get("currency")
    span = "n/a" if not fys else txt(fys[0]) if len(fys) == 1 else f"{txt(fys[0])}-{txt(fys[-1])}"
    ttm = f.get("ttm")
    fx = get(f, "data_quality", "fx")
    halves = " (two half-years)" if per.get("ttm_basis") == "half_years" else ""
    out.append(f"\nData basis: annual {span}" + (f" in {ccy}" if ccy else "") +
               (f", converted from {fx.get('from')}" if fx else "") +
               (f" + TTM to {txt(ttm.get('end'))}{halves}" if ttm else " (TTM unavailable: using last fiscal year)") +
               f". Valuation uses {per.get('valuation_basis') or 'n/a'} figures. As of {f.get('as_of') or 'n/a'}.")
    out.append(f"Method version {txt(f.get('method_version'))}.")
    out += [line for line in (_next_report(f), _filings(f)) if line]
    awaited = get(f, "data_quality", "cash_flow_awaited")
    if awaited:
        used = f.get("statements_through") or ""
        out.append(f"\n**Newest cash flow statement missing:** FMP has the income statement to {awaited} but not the "
                   f"cash flow statement yet, so " +
                   (f"the figures stop at {used}." if used < awaited else
                    f"{fys[-1] if fys else 'the last fiscal year'} has no free cash flow figures."))
    kind = c.get("kind") or "general"
    names = [MEASURES.get(k, k) for k in c.get("not_meaningful") or []]
    if kind != "general":
        line = f"**Company type:** {KINDS.get(kind, kind)}."
        if c.get("revenue_basis") == "net_of_interest_expense":
            line += " " + REVENUE_NET_NOTE
        if names:
            line += f" Not meaningful for this type of company: {', '.join(names)}."
        out.append("\n" + line)
    elif c.get("captive_finance"):
        out.append("\n" + CAPTIVE_NOTE + (f" Not meaningful for this company: {', '.join(names)}." if names else ""))
    return out


def _next_report(f):
    if f.get("quarters") is None:  # saved by a version that did not look for it
        return None
    n = f.get("next_report")
    if not n:
        return "Next report: FMP has no date yet."
    average = [f"{name} {fmt(n[k])}" for name, k, fmt in (
        ("EPS", "eps_estimate", per_share), ("revenue", "revenue_estimate", money)) if n.get(k) is not None]
    return f"Next report: {txt(n.get('date'))} (FMP's date, which can still move)." + \
        (f" Analysts' average for it: {', '.join(average)}." if average else "")


def _filings(f):
    """The company's SEC filings as links; the page opens addresses on www.sec.gov alone."""
    links = f.get("filings") or {}
    out = [f"[{x['form']}]({x['url']}) of {x['date']}{what}" for k, what in (
        ("annual", ""), ("quarterly", ""), ("results", " with the latest results")) for x in [links.get(k)] if x]
    if links.get("all"):
        out.append(f"[all filings]({links['all']})")
    return f"SEC filings: {', '.join(out)}." if out else None


def _means_little(f, k):
    return k in (get(f, "company", "not_meaningful") or [])


def _gross_margin_note(block, f, one):
    """Why the quarters or the long record have no gross margin; [] when they have one or it means little."""
    if "gross_margin" not in (block.get("withheld") or []) or _means_little(f, "gross_margin"):
        return []
    return [f"Gross margin is left out: it jumps from one {one} to the next while the operating margin does not, so "
            f"FMP seems to sort costs differently in them."]


def _quarter_notes(f, q, rows, one):
    """The sentences under the table of the last quarters (or half-years, `one` of them)."""
    def above(announced, average):
        pairs = [(r[announced], r[average]) for r in rows if None not in (r[announced], r[average])]
        return f"in {sum(a > b for a, b in pairs)} of {len(pairs)}" if pairs else None
    out, eps, revenue = [], above("eps_announced", "eps_estimate"), above("revenue_announced", "revenue_estimate")
    rates = "" if not get(f, "data_quality", "fx") else \
        f" FMP gives both in {txt(get(f, 'price', 'currency'))} at the exchange rates of the time."
    if eps:
        out.append(f"The EPS the company announced was above the analysts' average {eps} {one}s" +
                   (f", its revenue {revenue}" if revenue else "") + ". Announced EPS is often adjusted: compare it "
                   f"with the analysts' average, not with the diluted EPS.{rates}")
    # the announced EPS holds everything when it is the diluted EPS (converted ones are not at the same rate)
    gains = [f"{r['label']} ({pct(r['non_operating_share'])})" for r in rows
             if not rates and None not in (r["eps_announced"], r["eps_estimate"], r["eps_diluted"])
             and round(r["eps_announced"], 2) == round(r["eps_diluted"], 2)
             and abs(r["non_operating_share"] or 0) > NON_OPERATING_SHARE
             and abs(r["eps_announced"] - r["eps_estimate"]) > EPS_GAP * abs(r["eps_estimate"])]
    if gains:
        out.append(f"The announced EPS of these {one}s includes items outside operating income, which analysts do not "
                   f"usually forecast (their share of the pre-tax profit in brackets): {', '.join(gains)}.")
    moves = [f"{b['label']} ({pct(b['revenue_yoy'])})" for a, b in zip([{}] + rows, rows)
             if b["revenue_yoy"] is not None and (b["revenue_yoy"] < REVENUE_FALL or a.get("revenue_yoy") is not None
                                                  and b["revenue_yoy"] - a["revenue_yoy"] > REVENUE_JUMP)]
    if moves:
        out.append(f"Revenue changed abruptly in {', '.join(moves)}: see in the filing whether a business was bought, "
                   f"sold or spun off, because FMP does not always restate the {one}s before.")
    gaps = q.get("sum_gaps") or []
    if gaps:
        what = [f"{txt(g.get('fy'))} {STATEMENT_NAMES.get(g.get('field'), g.get('field'))} "
                f"({money(g.get('periods'))} against {money(g.get('annual'))})" for g in gaps]
        out.append(f"The {one}s add up to another figure than the annual statement: {', '.join(what)}. One of the two "
                   f"was restated, or FMP counts an item in one of them alone" +
                   (", so there is no growth rate where revenue differs." if any(
                       g.get("field") == "revenue" for g in gaps) else "."))
    return out + _gross_margin_note(q, f, one)


def quarters_table(f):
    """The last eight quarters (or half-years), and what the company announced beside the analysts' average."""
    q = f.get("quarters") or {}
    rows, one = rows_of(q), "half-year" if q.get("basis") == "half_years" else "quarter"
    if not rows:
        return []
    for r in rows:
        r["label"] = txt(r.get("period"))
        r["eps_pair"] = "n/a" if r["eps_announced"] is None else \
            f"{per_share(r['eps_announced'])} / {per_share(r['eps_estimate'])}"
        r["revenue_gap"] = None if r["revenue_announced"] is None or not (r["revenue_estimate"] or 0) > 0 else \
            r["revenue_announced"] / r["revenue_estimate"] - 1
    spec = [(label, k, fmt, False) for label, k, fmt in (
        ("Revenue", "revenue", money), ("Revenue YoY", "revenue_yoy", pct), ("Gross margin", "gross_margin", pct),
        ("Operating margin", "operating_margin", pct), ("EPS (diluted)", "eps_diluted", per_share),
        ("Free cash flow", "fcf", money), ("EPS announced / analysts' average", "eps_pair", txt),
        ("Revenue against the analysts' average", "revenue_gap", pct))
            if k not in (q.get("withheld") or []) and not _means_little(f, k)]
    notes = _quarter_notes(f, q, rows, one)
    return [f"\n### Last {len(rows)} {one}s",
            table(["Metric"] + [r["label"] for r in rows], metric_rows(rows, spec))] + ([""] + notes if notes else [])


def long_table(f):
    """The long record: up to eleven fiscal years, one row per measure."""
    h = f.get("long_history") or {}
    rows, left_out = rows_of(h), list(h.get("withheld") or [])
    if len(rows) < 2:
        return []
    if h.get("per_share_from"):
        left_out += ["eps_diluted", "shares_diluted"]
    first, last, lines = rows[0], rows[-1], []
    for label, k, fmt, grows in (
            ("Revenue", "revenue", money, True), ("Operating income", "operating_income", money, True),
            ("EPS (diluted)", "eps_diluted", per_share, True), ("Free cash flow", "fcf", money, True),
            ("Diluted shares", "shares_diluted", money, True), ("Gross margin", "gross_margin", pct, False),
            ("Operating margin", "operating_margin", pct, False), ("ROE", "roe", pct, False),
            ("ROIC (after tax)", "roic", pct, False)):
        found = [(r[k], txt(r["period"])) for r in rows if r[k] is not None]
        if not found or k in left_out or _means_little(f, k):
            continue
        a, b = first[k], last[k]
        growth = (b / a) ** (1 / (len(rows) - 1)) - 1 if None not in (a, b) and a > 0 and b > 0 else None
        low, high = min(found, key=lambda x: x[0]), max(found, key=lambda x: x[0])
        lines.append([label, fmt(a), fmt(b), pct(growth) if grows else "", f"{fmt(low[0])} ({low[1]})",
                      fmt(median([v for v, _ in found])), f"{fmt(high[0])} ({high[1]})"])
    fell = [txt(b["period"]) for a, b in zip(rows, rows[1:])
            if None not in (a["revenue"], b["revenue"]) and b["revenue"] < a["revenue"]]
    burnt = [txt(r["period"]) for r in rows if r["fcf"] is not None and r["fcf"] < 0]
    notes = [f"Revenue fell in {', '.join(fell)}." if fell else "Revenue rose in every year."]
    if burnt and not _means_little(f, "fcf"):
        notes.append(f"Free cash flow was negative in {', '.join(burnt)}.")
    if h.get("per_share_from"):
        notes.append(f"EPS and shares are left out: a listing, a merger or a stock split changed the share count "
                     f"before {h['per_share_from']}.")
    names = [txt(r["period"]) for r in (first, last)]
    return [f"\n### Long record, {names[0]} to {names[1]}",
            table(["Metric"] + names + ["CAGR", "Lowest", "Median", "Highest"], lines), ""] + notes + \
        _gross_margin_note(h, f, "year")


def split_table(f, by):
    """Revenue by business or by region of the newest fiscal year FMP has it for."""
    s = get(f, "segments", by) or {}
    lines = s.get("lines") or []
    if s.get("status") != "ok" or not lines:
        return []
    period, before = txt(s.get("period")), s.get("previous") if any(x.get("previous") for x in lines) else None
    small = lines[SPLIT_LINES:] if len(lines) > SPLIT_LINES + 1 else []
    rows = [(one_line(x.get("name")), x) for x in lines[:len(lines) - len(small)]]
    if small:
        rest = {k: sum(x[k] for x in small) if all(x.get(k) is not None for x in small) else None
                for k in ("revenue", "previous", "share")}
        rest["yoy"] = rest["revenue"] / rest["previous"] - 1 if (rest["previous"] or 0) > 0 else None
        rows.append((f"{len(small)} smaller lines together", rest))
    if s.get("covered") is not None and s["covered"] < WHOLE:
        missing = 1 - s["covered"]
        rows.append(("Not in FMP's list", {"revenue": sum(x["revenue"] for x in lines) / s["covered"] * missing,
                                           "share": missing}))
    columns = [(before, "previous", money)] * bool(before) + [(period, "revenue", money)] + \
        [("YoY", "yoy", pct)] * bool(before) + [("Share", "share", pct)]
    out = [f"\n### Revenue by {by}, {period}", table(["Line"] + [head for head, _, _ in columns], [
        [name] + [fmt(x.get(k)) for _, k, fmt in columns] for name, x in rows])]
    last = (get(f, "statements", "period") or [None])[-1]
    why = NO_SPLIT_YOY.get(s.get("yoy_status"))
    unmatched = [name for name, x in rows[:len(lines) - len(small)] if x.get("previous") is None] if before else []
    notes = ([why.format(period=txt(s.get("previous")))] if why else []) + \
        ([f"Not in FMP's list for {before} under the same name: {'; '.join(unmatched)}."] if unmatched else []) + \
        ([f"FMP does not have this split for {last} yet."] if last and period != last else [])
    return out + ([""] + notes if notes else [])


def statement_sections(f):
    """Sections 1-4: the same tables, rows and formatting as the reports before v2.0, and in section 1 the record
    around them (quarters, long record, revenue by business and by region)."""
    ps = periods(f)
    heads = [p["label"] for p in ps]
    g = f.get("growth") or {}
    cg = g.get("cagr") or {}
    out = ["\n## 1. Growth"]
    n = g.get("years") or 0
    out.append(f"Last column: compound annual growth (CAGR) over {n} year{'' if n == 1 else 's'}, "
               f"{txt(g.get('from'))} to {txt(g.get('to'))}." if n else
               "Last column: compound annual growth (CAGR), which needs at least 2 fiscal years.")
    out.append(table(["Metric"] + heads + ["CAGR"], metric_rows(ps, [
        ("Revenue", "revenue", money, pct(cg.get("revenue"))),
        ("Revenue YoY", "revenue_yoy", pct, ""),
        ("Gross profit", "gross_profit", money, pct(cg.get("gross_profit"))),
        ("Operating income", "operating_income", money, pct(cg.get("operating_income"))),
        ("Net income", "net_income", money, pct(cg.get("net_income"))),
        ("EPS (diluted)", "eps_diluted", per_share, pct(cg.get("eps"))),
        ("EPS YoY", "eps_yoy", pct, ""),
        ("Free cash flow", "fcf", money, pct(cg.get("fcf"))),
        ("Diluted shares", "shares_diluted", money, pct(cg.get("shares"))),
    ])))
    out += quarters_table(f) + long_table(f) + split_table(f, "business") + split_table(f, "region")

    out.append("\n## 2. Profitability & returns")
    out.append(table(["Metric"] + heads, metric_rows(ps, [
        ("Gross margin", "gross_margin", pct, False),
        ("Operating margin", "operating_margin", pct, False),
        ("Net margin", "net_margin", pct, False),
        ("EBITDA margin", "ebitda_margin", pct, False),
        ("FCF margin", "fcf_margin", pct, False),
        ("R&D % revenue", "rnd_pct", pct, False),
        ("ROE", "roe", pct, False),
        ("ROA", "roa", pct, False),
        ("ROIC (after tax)", "roic", pct, False),
    ])))

    out.append("\n## 3. Balance sheet & liquidity")
    out.append(table(["Metric"] + heads, metric_rows(ps, [
        ("Cash & ST investments", "cash", money, False),
        ("Total debt", "debt", money, False),
        ("Net debt (neg = net cash)", "net_debt", money, False),
        ("Net debt / EBITDA", "net_debt_to_ebitda", mult, False),
        ("Debt / equity", "debt_to_equity", ratio, False),
        ("Current ratio", "current_ratio", ratio, False),
        ("Quick ratio", "quick_ratio", ratio, False),
        ("Interest coverage (EBIT/int.)", "interest_coverage", mult, False),
        ("Shareholders' equity", "equity", money, False),
        ("Goodwill & intangibles", "goodwill_intangibles", money, False),
    ])))

    out.append("\n## 4. Cash flow quality & capital allocation")
    out.append(table(["Metric"] + heads, metric_rows(ps, [
        ("Operating cash flow", "ocf", money, False),
        ("Capex", "capex", money, False),
        ("Capex % revenue", "capex_pct", pct, False),
        ("FCF / net income", "fcf_conversion", ratio, False),
        ("Stock comp % revenue", "sbc_pct", pct, False),
        ("Buybacks", "buybacks", money, False),
        ("Dividends", "dividends", money, False),
        ("Share count YoY", "shares_yoy", pct, False),
    ])))
    return out


def _non_operating_note(f):
    """What the items outside operating income do to the P/E, when they are more than NON_OPERATING_SHARE of the
    pre-tax profit of the period the valuation uses; else None (and when the P/E is missing or means little)."""
    basis, now = periods(f)[-1:], get(f, "valuation", "now") or {}
    y = basis[0] if basis else {}
    items, pretax, share = (y.get(k) for k in ("non_operating_income", "pretax_income", "non_operating_share"))
    if None in (items, pretax, share, now.get("pe")) or abs(share) <= NON_OPERATING_SHARE \
            or "pe" in (get(f, "company", "not_meaningful") or []):
        return None
    if items > 0:
        what = (f"{money(items)} of the {y['label']} pre-tax profit of {money(pretax)} ({pct(share)}) came from items "
                f"outside operating income (for example gains on investments, a share in other companies' profits, "
                f"interest income or a one-time payment)")
    else:
        what = (f"items outside operating income (for example losses on investments, a write-down or a one-time "
                f"charge) took {money(-items)} off the {y['label']} pre-tax profit, leaving {money(pretax)}")
    if now.get("pe_operating") is None:
        return f"**Non-operating items:** {what}. Without them there is no profit, so no P/E."
    rate, (lowest, highest) = y.get("effective_tax_rate"), USUAL_TAX_RATES
    tax = "" if rate is None or lowest <= rate <= highest else \
        f", and with tax at {pct_digits(STANDARD_TAX_RATE, 0)} instead of the reported {pct(rate)},"
    return (f"**Non-operating items:** {what}. Without them{tax} the P/E is {mult(now['pe_operating'])}, not "
            f"{mult(now['pe'])}.")


def valuation_section(f):
    now = get(f, "valuation", "now") or {}
    vh = get(f, "valuation", "vs_own_history") or {}
    out = ["\n## 5. Valuation", f"Price {price_text(f)}, {get(f, 'periods', 'valuation_basis') or 'n/a'} fundamentals."]
    rows = []
    outside = _non_operating_note(f)
    for k, name in (("pe", "P/E"), ("pe_operating", "P/E on operating profit"), ("ev_ebitda", "EV/EBITDA"),
                    ("ps", "P/S"), ("p_fcf", "P/FCF"), ("pb", "P/B")):
        if k == "pe_operating" and not outside:
            continue
        h = vh.get(k) or {}
        rng = f"{mult(h.get('min'))} - {mult(h.get('max'))}" if h.get("n") else "n/a"
        rows.append([name, mult(now.get(k)), mult(h.get("median")), rng, pct(h.get("vs_median"))])
    out.append(table(["Multiple", "Now", "Hist. median", "Hist. range", "Now vs median"], rows))
    out.append("\n(History = price on each fiscal-year-end date x that year's fundamentals.)")
    if outside:
        out.append(outside)
    if vh.get("status") in HISTORY_PROBLEMS:
        out.append(f"{HISTORY_PROBLEMS[vh['status']]}, so the fiscal-year-end history is not comparable.")
    out.append("\n" + table(["Measure", "Value"], [
        ["Enterprise value", money(get(f, "company", "enterprise_value"))],
        ["EV / sales", mult(now.get("ev_sales"))],
        ["Earnings yield", pct(now.get("earnings_yield"))],
        ["FCF yield", pct(now.get("fcf_yield"))],
        ["Dividend yield (cash paid)", pct(now.get("dividend_yield"))],
        ["Shareholder yield (div + buyback - issuance)", pct(now.get("shareholder_yield"))],
    ]))
    return out


def _band_lines(b, name, base, years, start, end):
    """A forward multiple's daily distribution and where today sits in it. name: 'P/E' or 'EV/EBITDA'."""
    out = [f"{years}-year forward {name} on next-12-month {base}: 25th percentile {mult(b.get('p25'))}, median "
           f"{mult(b.get('median'))}, 75th percentile {mult(b.get('p75'))} (10th-90th {mult(b.get('p10'))} - "
           f"{mult(b.get('p90'))}; {txt(b.get('n'))} trading days, {txt(start)} to {txt(end)})."]
    p = b.get("pctile")
    if p is None or b.get("now") is None:
        out.append(f"Today's next-12-month {base} is not positive, so there is no forward {name} for today.")
        return out
    where = ("below every day of that history" if p == 0 else "above every day of that history" if p == 1 else
             f"at the {_ordinal(min(max(round(p * 100), 1), 99))} percentile of that history")
    out.append(f"Today's forward {name}: {mult(b['now'])}, {where}.")
    return out


def _band_missing(b, name, ev_why):
    """ev_why: "financial", "captive" or None, why EV multiples do not apply to the company."""
    status = b.get("status")
    if status == "not_applicable":
        if ev_why == "financial":
            return f"No forward {name} distribution: EV multiples do not apply to a financial company."
        if ev_why == "captive":
            return (f"No forward {name} distribution: EV multiples are not meaningful for a company with a captive "
                    f"finance arm (the arm's borrowing is in the enterprise value).")
        return f"No forward {name} distribution: no net debt or share count for the enterprise value."
    if status == "ebitda_not_positive":
        return f"No forward {name} distribution: next-12-month EBITDA is not positive."
    if status == "other_basis":
        return (f"No forward {name} distribution: the analysts' EBITDA is on another basis than the company's (see "
                f"below).")
    word = "earnings" if name == "P/E" else "EBITDA"
    return f"Not enough positive-{word} price history for a forward {name} distribution (needs about 6 months)."


def forward_section(f):
    fw = get(f, "valuation", "forward") or {}
    fb = get(f, "valuation", "forward_band") or {}
    ev_why = ("financial" if get(f, "company", "kind") == "financial" else
              "captive" if get(f, "company", "captive_finance") else None)
    out = ["\n## 6. Forward multiples"]
    open_est = [e for e in get(f, "consensus", "estimates") or [] if not e.get("ended")][:2]
    eps_of = {e.get("fy"): e.get("eps_avg") for e in open_est}
    rows = []
    for i in (1, 2):
        fy = fw.get(f"fy{i}")
        if fy:
            rows.append(["P/E", f"FY{fy} EPS (consensus)", per_share(eps_of.get(fy)), mult(fw.get(f"pe_fy{i}"))])
    ntm = fw.get("ntm")
    if ntm:
        fys, w = ntm.get("fys") or [], ntm.get("weight")
        blend = ""
        if len(fys) == 2 and None not in fys and w is not None:
            w = round(w * 100)
            blend = f" ({w}% FY{fys[0]} + {100 - w}% FY{fys[1]})"
        rows.append(["P/E", f"next-12-month EPS{blend}", per_share(ntm.get("eps")), mult(fw.get("pe_ntm"))])
        if not ev_why:
            rows.append(["EV/EBITDA", f"next-12-month EBITDA{blend}", money(ntm.get("ebitda")),
                         mult(fw.get("ev_ebitda_ntm"))])
    status = fb.get("status")
    if not rows:
        out.append("Needs analyst estimates for the current and next fiscal years (not on this FMP plan or none "
                   "published); forward multiples not available.")
        return out
    out.append(table(["Multiple", "Based on", "Figure used", "Now"], rows))
    if no_fx_rate(f):
        out.append("\nn/a = the statements are in another currency than the price and FMP has no exchange rate, so "
                   "no multiple is computed.")
    elif any(r[3] == "n/a" for r in rows):
        out.append("\nn/a = the EPS or EBITDA used is zero or negative (or missing), so there is no multiple.")

    out.append("")
    years, start, end = fb.get("lookback_years") or 3, fb.get("from"), fb.get("to")
    if status == "no_estimates":
        out.append(f"No {years}-year distribution: it needs analyst estimates for the current and next fiscal years.")
        return out
    if status in HISTORY_PROBLEMS:
        out.append(f"{HISTORY_PROBLEMS[status]}, so the multiple history is not comparable and no distribution is "
                   f"shown.")
        return out
    if status != "ok" and get(fb, "ev_ebitda", "status") != "other_basis":
        out.append("Not enough positive-earnings price history for a distribution of the forward multiples (needs "
                   "about 6 months).")
        return out
    shown = []
    for key, name, base in (("pe", "P/E", "EPS"), ("ev_ebitda", "EV/EBITDA", "EBITDA")):
        b = fb.get(key) or {}
        if b.get("status") in ("ok", "now_not_positive"):
            out += _band_lines(b, name, base, years, start, end)
            shown.append(key)
        else:
            out.append(_band_missing(b, name, ev_why))
    if shown:
        out.append("\nForward P/E each day = close / next-12-month EPS: the fiscal year in progress and the one after "
                   "it, weighted by the time left in the year (reported EPS once a year is reported, the analysts' "
                   "average otherwise). This is how published forward P/E histories are built; a single fiscal year's "
                   "EPS would make the multiple jump at every year end for a fast grower and skew the range.")
    hist = fb.get("eps_history") or {}
    if "pe" in shown and hist.get("basis") == "analysts":
        fy, eps, diluted = (hist.get("period") or [None])[-1], (hist.get("eps") or [None])[-1], \
            latest(f, "statements", "eps_diluted")
        out.append(f"Reported EPS here is the quarterly EPS the company announced, added up ({txt(fy)}: "
                   f"{per_share(eps)}, against diluted EPS of {per_share(diluted)}). Analysts forecast on the same, "
                   f"often adjusted, basis, so today's multiple and its history compare like with like.")
    elif "pe" in shown and hist.get("reason") in EPS_REASONS:
        out.append(f"Reported EPS here is diluted EPS from the income statement, because "
                   f"{EPS_REASONS[hist['reason']]}.")
    if "ev_ebitda" in shown:
        out.append("EV each day = price x shares + net debt + minority interest of the latest reported fiscal year; "
                   "next-12-month EBITDA as for EPS above.")
    vr = get(f, "consensus", "vs_reported") or {}
    gap = vr.get("eps") or {}
    if "pe" in shown and hist.get("basis") != "analysts" and gap.get("gap") is not None and abs(gap["gap"]) > 0.05:
        out.append(f"Analysts' {txt(vr.get('fy'))} EPS ({per_share(gap.get('estimate'))}) differs from reported "
                   f"diluted EPS ({per_share(gap.get('reported'))}) by {pct(gap['gap'])}: the estimates may be on an "
                   f"adjusted (non-GAAP) basis, while the P/E history uses reported EPS for reported years.")
    gap = vr.get("ebitda") or {}
    if get(fb, "ev_ebitda", "status") == "other_basis":
        out.append(f"Analysts' {txt(vr.get('fy'))} EBITDA ({money(gap.get('estimate'))}) differs from the company's "
                   f"operating income plus D&A ({money(gap.get('reported'))}) by {pct(gap.get('gap'))}, so they "
                   f"measure something else (for example before stock-based compensation, or before a media company's "
                   f"content amortization): the forward EV/EBITDA above does not compare with the EV/EBITDA in section "
                   f"5.")
    elif "ev_ebitda" in shown and gap.get("gap") is not None and abs(gap["gap"]) > 0.10:
        out.append(f"Analysts' {txt(vr.get('fy'))} EBITDA ({money(gap.get('estimate'))}) differs from reported EBITDA "
                   f"({money(gap.get('reported'))}) by {pct(gap['gap'])}: the estimates may be on an adjusted basis "
                   f"(for example before stock-based compensation), while the EV/EBITDA history uses reported EBITDA "
                   f"for reported years.")
    return out


def _group_now(g):
    if g.get("status") == "negative":
        return f"negative ({txt(g.get('date'))})"
    if g.get("status") == "stale":
        return f"n/a (last {txt(g.get('date'))})"
    return mult(g.get("pe"))


def group_section(f):
    out = ["\n## 7. Industry & sector P/E"]
    vg = get(f, "valuation", "vs_group")
    if not vg:
        out.append("No industry or sector data: market data was skipped (--no-market).")
        return out
    hist = get(f, "valuation", "vs_own_history", "pe") or {}
    rows = [[f"{f.get('ticker')} (company)", mult(vg.get("company_pe")), mult(hist.get("median")),
             f"{mult(hist.get('min'))} - {mult(hist.get('max'))}" if hist.get("n") else "n/a", "", ""]]
    groups = [(key, vg.get(key) or {}) for key in ("industry", "sector")]
    for key, g in groups:
        name = f"{key.capitalize()}: {one_line(g.get('name') or None)}"
        if (g.get("status") or "unavailable") == "unavailable":
            rows.append([name] + ["n/a"] * 5)
            continue
        rows.append([name, _group_now(g), mult(g.get("median")), f"{mult(g.get('min'))} - {mult(g.get('max'))}",
                     pct_digits(g.get("pe_pctile"), 0), mult(g.get("year_ago"))])
    out.append(table(["P/E", "Now", "Hist. median", "Hist. range", "Percentile in hist.", "1y ago"], rows))
    spans = [f"{key} daily since {txt(g.get('since'))} (latest {txt(g.get('date'))})" for key, g in groups
             if (g.get("status") or "unavailable") != "unavailable"]
    if hist.get("n"):
        spans.insert(0, f"company at its last {hist['n']} fiscal year-ends")
    ex = f" ({one_line(vg['exchange'])}-listed companies)" if vg.get("exchange") else ""
    out.append(f"\nCompany P/E vs industry: {pct(get(vg, 'industry', 'premium'))}; vs sector: "
               f"{pct(get(vg, 'sector', 'premium'))}. Industry/sector P/E is FMP's aggregate for the group{ex}, not a "
               f"market-cap-weighted index. History: {'; '.join(spans) or 'n/a'}.")
    return out


def quality_section(f):
    out = ["\n## 8. Quality scores"]
    pio = get(f, "models", "piotroski")
    if pio:
        out.append(f"**Piotroski F-score {txt(pio.get('fy'))}: {txt(pio.get('score'))} / {txt(pio.get('out_of'))}** "
                   f"(tests passed / tests with data)")
        out.append(table(["Test", "Result"], [[PIOTROSKI_TESTS.get(t.get("id"), t.get("id")),
                                               {True: "pass", False: "fail"}.get(t.get("pass"), "n/a")]
                                              for t in pio.get("tests") or []]))
    else:
        out.append("Piotroski F-score: needs at least 2 fiscal years.")
    alt = get(f, "models", "altman") or {}
    parts = []
    if alt.get("z") is not None:
        parts.append(f"Altman Z {alt['z']:.2f} ({txt(alt.get('z_zone'))}; >2.99 safe, <1.81 distress)")
    if alt.get("z2") is not None:
        parts.append(f"Z'' (non-manufacturer) {alt['z2']:.2f} ({txt(alt.get('z2_zone'))}; >2.6 safe, <1.1 distress)")
    out.append("\n" + (" | ".join(parts) or "Altman Z: not available (needs working capital, retained earnings, EBIT, "
                                            "revenue, total assets and total liabilities)."))
    if alt.get("status") == "not_meaningful" and (get(f, "company", "kind") or "general") == "general":
        out.append("(Altman Z is not meaningful for a company with a captive finance arm: the arm's loan book is in "
                   "its assets and liabilities.)")
    elif alt.get("status") == "not_meaningful":
        out.append("(Altman Z was built for industrial companies and is not meaningful for this type of company.)")
    return out


def _capm_note(d):
    """How the CAPM rate was set, as analyze.py wrote it (macro.capm_note)."""
    note = (f"CAPM: 10Y Treasury {pct_digits(d.get('rf'), 2)} ({txt(d.get('rf_date'))}) + beta {ratio(d.get('beta'))} "
            f"x US equity risk premium {pct_digits(d.get('erp'), 2)}")
    if d.get("beta_source") == "default_1":
        note += " [beta defaulted to 1.0]"
    note += f" = {pct_digits(d.get('raw'), 2)}"
    if d.get("clamped"):
        note += ", kept within 7%-13%"
    elif None not in (d.get("value"), d.get("raw")) and abs(d["value"] - d["raw"]) > 5e-5:
        note += ", rounded"
    return note


def _discount_source(d):
    method = d.get("method")
    if method == "user":
        return "user input"
    if method == "capm":
        return _capm_note(d)
    return ("fixed default; --no-market" if d.get("reason") == "no_market" else
            "fixed default; Treasury/risk-premium data unavailable")


def _basis_name(f):
    """The period the valuation uses, inside a sentence."""
    basis = txt(get(f, "periods", "valuation_basis"))
    return "the TTM" if basis == "TTM" else basis


def _starting_cash_flow(f, d):
    """The rows from the reported free cash flow to the DCF's starting cash flow; [] for a document before 2.4.0, whose
    DCF started from the reported one."""
    c, years = d.get("cash_flow"), get(f, "periods", "fiscal_years") or [None]
    if not c:
        return []
    rows = [["Free cash flow" + (", average of the last 3 fiscal years" if c["basis"] == "average_3y" else
                                 f" ({txt(get(f, 'periods', 'valuation_basis'))})"), money(c["reported"])]]
    if c["capex_pct_average"] is not None:
        span = "-".join(dict.fromkeys((txt(years[0]), txt(years[-1]))))   # one label for a single year
        rows.append(["Capex at its average share of revenue",
                     f"{change(c['capex'])} ({pct(c['capex_pct_average'])} of revenue on average in {span}, "
                     f"{pct(c['capex_pct'])} in {_basis_name(f)})"])
    return rows + [
        ["Stock-based compensation", change(c["sbc"]) if c["sbc"] else "n/a (FMP gives none)"],
        ["Net interest after tax, counted through net debt", change(c["interest"])],
        ["Starting cash flow", money(sum(c[k] for k in ("reported", "capex", "sbc", "interest")))]]


def _at_current_capex(f, d):
    """The same DCF with the period's own capex, in one sentence."""
    now = d.get("at_current_capex")
    if not now:
        return []
    return [f"\nAt the capex of {_basis_name(f)} the starting cash flow is {money(now['fcf_start'])}" + (
        f" and the value {per_share(now['value_per_share'])} per share." if now["value_per_share"] is not None else
        ": no DCF.")]


def dcf_section(f):
    out = ["\n## 9. DCF"]
    d = get(f, "models", "dcf") or {}
    inp, rows = d.get("inputs"), _starting_cash_flow(f, d)
    if not inp or d.get("value_per_share") is None:
        out.append(DCF_SKIPS.get(d.get("status"), "DCF not available."))
        if rows:
            out += [table(["Assumption", "Value"], rows)] + _at_current_capex(f, d)
        return out
    out.append("FCF-based, 10 years + terminal value.")
    if not rows:
        basis = (f"{txt(get(f, 'periods', 'valuation_basis'))} FCF" if inp.get("fcf_start_basis") == "valuation_basis"
                 else "average FCF of last 3 fiscal years")
        rows = [["Starting FCF", f"{money(inp.get('fcf_start'))} ({basis})"]]
    disc, bridge = inp.get("discount_rate") or {}, d.get("bridge") or {}
    leases, investments = bridge.get("operating_leases"), bridge.get("long_term_investments")
    rows += [
        ["Growth yrs 1-5", f"{pct(inp.get('growth_1_5'))} "
                           f"({GROWTH_SOURCES.get(inp.get('growth_source'), inp.get('growth_source'))})"],
        ["Growth yrs 6-10", f"fades linearly to terminal {pct(inp.get('terminal_growth'))}"],
        ["Discount rate", f"{pct(disc.get('value'))} ({_discount_source(disc)})"],
        ["Net debt deducted", money(inp.get("net_debt")) +
         (f" (without {money(leases)} of operating leases: their rent is in the cash flow)" if leases else "")],
    ]
    rows += [[name, money(bridge[k])] for name, k in (("Minority interests deducted", "minority_interest"),
                                                      ("Preferred stock deducted", "preferred_stock")) if bridge.get(k)]
    rows.append(["Shares", money(inp.get("shares"))])
    if investments and inp.get("shares"):
        rows.append(["Long-term investments, not counted",
                     f"{money(investments)} ({per_share(investments / inp['shares'])} per share)"])
    out.append(table(["Assumption", "Value"], rows))
    v = d["value_per_share"]
    head = (f"Base-case value {per_share(v)} per share." if v > 0 else
            f"Base-case value {per_share(v)} per share is not positive: net debt exceeds the discounted cash flows.")
    out.append(f"\n**{head}** Range (discount rate +/-1pt, growth +/-2pt): {per_share(d.get('low'))} - "
               f"{per_share(d.get('high'))}. Terminal value is {pct(d.get('terminal_value_share'))} of the total.")
    out += _at_current_capex(f, d)
    sens = d.get("sensitivity") or {}
    if sens.get("value_per_share"):
        out.append("\nValue per share (rows = discount rate, columns = growth yrs 1-5):")
        out.append(table(["r \\ g"] + [pct(g) for g in sens.get("growth_1_5") or []],
                         [[pct(r)] + [per_share(x) for x in row]
                          for r, row in zip(sens.get("discount_rates") or [], sens["value_per_share"])]))
    rev = get(f, "models", "reverse_dcf") or {}
    if rev.get("implied_growth_1_5") is not None:
        now = get(d, "at_current_capex", "implied_growth_1_5")
        out.append(f"\n**Reverse DCF:** today's price implies ~{pct(rev['implied_growth_1_5'])} cash flow growth "
                   f"per year for 5 years (then fading), at a {pct(rev.get('discount_rate'))} discount rate" +
                   (f"; ~{pct(now)} at the capex of {_basis_name(f)}." if now is not None else "."))
    elif rev.get("status") in REVERSE_DCF:
        out.append("\n" + REVERSE_DCF[rev["status"]])
    return out


def consensus_section(f):
    out = ["\n## 10. Analyst consensus"]
    est = get(f, "consensus", "estimates") or []
    if not est:
        out.append("No analyst estimates (not on this FMP plan, or none published).")
    else:
        # the old report's columns, plus the EBITDA consensus it showed in its forward EV/EBITDA tables
        out.append(table(["FY", "EPS est. (low-high)", "Fwd P/E", "Revenue est.", "Rev. growth", "EBITDA est.",
                          "# analysts"],
                         [[f"{txt(e.get('fy'))} (ended, not yet reported)" if e.get("ended") else txt(e.get("fy")),
                           f"{per_share(e.get('eps_avg'))} ({per_share(e.get('eps_low'))}-{per_share(e.get('eps_high'))})",
                           mult(e.get("pe_on_fy_eps")), money(e.get("revenue_avg")), pct(e.get("revenue_growth")),
                           money(e.get("ebitda_avg")), "n/a" if e.get("analysts") is None else e["analysts"]]
                          for e in est]))
    vr = get(f, "consensus", "vs_reported") or {}
    rows = [[name, fmt((vr.get(key) or {}).get("estimate")), fmt((vr.get(key) or {}).get("reported")),
             pct((vr.get(key) or {}).get("gap"))]
            for key, name, fmt in (("eps", "EPS (diluted)", per_share), ("ebitda", "EBITDA", money),
                                   ("revenue", "Revenue", money)) if vr.get(key)]
    if rows:
        out.append(f"\nAnalysts' figures for {txt(vr.get('fy'))}, the last reported year, against the reported ones:")
        out.append(table(["Item", "Analysts", "Reported", "Gap"], rows))
        notes = []
        if vr.get("revenue"):
            notes.append("The analysts use another revenue basis (often net instead of gross revenue), so the first "
                         "year's revenue growth above is measured from their figure.")
        if vr.get("eps") or vr.get("ebitda"):
            notes.append("A gap in EPS or EBITDA usually means the estimates are on an adjusted (non-GAAP) basis, for "
                         "example before stock-based compensation.")
        out.append("\n" + "\n".join(notes))
    return out


def own_row(f):
    """The company's latest fiscal year with the formulas used for each peer (market cap now, statements of
    that year), so the rows compare like with like. Statements in another currency and no rate: no multiples."""
    mcap = get(f, "company", "market_cap")
    priced = None if no_fx_rate(f) else mcap
    debt, cash = latest(f, "statements", "debt"), latest(f, "statements", "cash")
    ev = priced + debt - cash + (latest(f, "statements", "minority_interest") or 0) \
        if None not in (priced, debt, cash) else None
    return {"symbol": f.get("ticker"), "market_cap": mcap,
            "pe": pos_div(priced, latest(f, "statements", "net_income")),
            "ev_ebitda": pos_div(ev, latest(f, "statements", "ebitda")),
            "ps": pos_div(priced, latest(f, "statements", "revenue")),
            "p_fcf": pos_div(priced, latest(f, "statements", "fcf")),
            **{k: latest(f, "metrics", k) for k in ("revenue_yoy", "gross_margin", "operating_margin", "roic",
                                                     "net_debt_to_ebitda")}}


PEER_COLUMNS = (("pe", mult), ("ev_ebitda", mult), ("ps", mult), ("p_fcf", mult), ("revenue_yoy", pct),
                ("gross_margin", pct), ("operating_margin", pct), ("roic", pct), ("net_debt_to_ebitda", mult))


def peers_section(f, number):
    peers = f.get("peers") or []
    out = [f"\n## {number}. Peer comparison", "Each company's last fiscal year, same method for all (* = this company)."]
    rows = []
    for p in [dict(own_row(f), status="self")] + peers:
        if p.get("status") == "no_data":
            rows.append([txt(p.get("symbol")), "no data (plan restriction or unknown ticker)"] + [""] * 9)
            continue
        symbol = txt(p.get("symbol"))
        rows.append([f"{symbol} *" if p.get("status") == "self" else symbol, money(p.get("market_cap"))]
                    + [fmt(p.get(k)) for k, fmt in PEER_COLUMNS])
    ok = [p for p in peers if p.get("status") == "ok"]
    if ok:
        rows.append(["Peer median", money(median([p.get("market_cap") for p in ok]))] +
                    [fmt(median([p.get(k) for p in ok])) for k, fmt in PEER_COLUMNS])
    out.append(table(["Ticker", "Mkt cap", "P/E", "EV/EBITDA", "P/S", "P/FCF", "Rev YoY", "Gross m.", "Op m.", "ROIC",
                      "ND/EBITDA"], rows))
    return out


def data_notes(f, calls):
    dq, px = f.get("data_quality") or {}, f.get("price") or {}
    out = ["\n## Data notes"]
    route = dq.get("route")
    if route and route.startswith("official"):
        out.append("- Data route: official FMP API.")
    elif route:
        out.append(f"- Data route: {one_line(route)}. Data is not served by FMP directly; spot-check key figures "
                   f"against company filings.")
    if px.get("source") == "quote":
        out.append(f"- Price from the latest quote at {px['time']} New York time." if px.get("time") else
                   "- Price from the latest quote.")
    else:
        out.append("- Price from the company profile, which is cached for up to a day (no current quote).")
    rates = f.get("rates")
    fixed = get(f, "models", "dcf", "inputs", "discount_rate", "method") == "fixed_default"
    if rates is None and get(f, "valuation", "vs_group") is None:
        out.append("- Treasury, sector and industry data skipped (--no-market).")
    elif rates and rates.get("treasury_10y") is not None:
        out.append(f"- Treasury yields as of {txt(rates.get('date'))} (FMP treasury-rates).")
        if rates.get("equity_risk_premium") is None:
            out.append("- US equity risk premium unavailable" +
                       (": DCF used the fixed default discount rate." if fixed else "."))
    else:
        missing = "Treasury yields" + (" and US equity risk premium" if get(rates, "equity_risk_premium") is None
                                       else "")
        out.append(f"- {missing} unavailable" + (": DCF used the fixed default discount rate." if fixed else "."))
    fx = dq.get("fx")
    if fx:
        out.append(f"- Statements are reported in {fx.get('from')}; they, the TTM and the analysts' figures FMP gives "
                   f"in {fx.get('from')} are converted to {fx.get('to')} at today's rate, {fx.get('rate'):.6g} "
                   f"{fx.get('to')} per {fx.get('from')} ({txt(fx.get('date'))}, FMP forex), so growth rates are in "
                   f"{fx.get('from')}. "
                   + ("The multiple history uses each day's rate." if fx.get("history") else
                      "FMP had no daily rates: the multiple history uses today's rate too."))
    cm = dq.get("currency_mismatch")
    if cm and get(f, "method_version") == "2.0.0":
        out.append(f"- Statements are in {cm.get('statements')} and the price in {cm.get('price')}: the multiples and "
                   f"yields mix the two currencies, and the DCF value per share is in {cm.get('statements')}.")
    elif cm:
        out.append(f"- Statements are in {cm.get('statements')} and the price in {cm.get('price')}, and FMP has no "
                   f"exchange rate: the multiples, yields, multiple history, DCF and Altman Z are not computed; Altman "
                   f"Z'' does not use the price and is.")
    last = (periods(f) or [{}])[-1]
    if (last.get("content_amortization") or 0) > 0:
        out.append(f"- EBITDA leaves out content amortization ({last['label']}: "
                   f"{money(last['content_amortization'])}), which FMP counts as D&A: films and programmes are a "
                   f"media company's running cost.")
    for b in dq.get("borrowed_depreciation") or []:
        out.append(f"- FMP has no full D&A for {txt(b.get('period'))}: EBITDA uses that of {txt(b.get('from'))}.")
    zeros = dq.get("suspect_zeros") or []
    if zeros:
        out.append("- FMP gives 0 for " + ", ".join(f"{z.get('field')} ({z.get('period')})" for z in zeros) +
                   " while other periods are not 0: treated as missing.")
    interim = INTERIM_PROBLEMS.get(get(f, "quarters", "status"))
    if interim:
        out.append(f"- No table of the last quarters: {interim}.")
    for by, split in (f.get("segments") or {}).items():
        why = SPLIT_PROBLEMS.get(split.get("status"))
        if why:
            why = why.format(period=txt(split.get("period")), covered=pct(split.get("covered")))
            out.append(f"- No revenue by {by}: {why}. The notes of the annual report say how the company splits it.")
    if dq.get("restricted"):
        out.append(f"- Skipped (not in your FMP plan): {', '.join(one_line(r) for r in dq['restricted'])}")
    for e in dict.fromkeys(one_line(e) for e in dq.get("errors") or []):
        out.append(f"- Error: {e}")
    if calls is not None:
        out.append(f"- API calls: {calls[0]} network, {calls[1]} from cache.")
    out.append("- Source: Financial Modeling Prep. Computed figures are approximations; verify against filings before "
               "acting.")
    return out


def render(f, macro_md=None, calls=None):
    """The report of a fa-2.x document. macro_md: the rates & macro section's body; calls: (network, cache)."""
    if not str(f.get("contract") or "").startswith("fa-2"):
        raise ValueError(f"not a fa-2.x document (contract {f.get('contract')!r})")
    out = header(f) + statement_sections(f) + valuation_section(f) + forward_section(f) + group_section(f) + \
        quality_section(f) + dcf_section(f) + consensus_section(f)
    number = 11
    if f.get("peers"):
        out += peers_section(f, number)
        number += 1
    if macro_md:
        out += [f"\n## {number}. Rates & macro backdrop", macro_md.strip("\n")]
    out += data_notes(f, calls)
    return "\n".join(out)

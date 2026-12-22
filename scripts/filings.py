#!/usr/bin/env python3
"""
A company's SEC filings: the links the report gives (filing_links, for analyze.py), and the tables of its 10-K, 10-Q or
20-F notes, read when a question needs them:

  python filings.py GOOG                     the filings FMP has the notes of, and the tables of the newest one
  python filings.py GOOG --find backlog      only the tables with these words in the title, a row or the text
  python filings.py GOOG --page 43,66        these tables in full
  python filings.py GOOG --period 2025-FY    another filing than the newest

The notes hold what the three statements leave out: the profit of each segment, the backlog, debt by maturity, leases,
large customers, stock compensation. FMP has them some days after the filing (financial-reports-json: one call for a
filing, cached for a month); companies that file a 20-F have one filing a year. Management's discussion and guidance are
not in them.

Options:
  --find WORDS     list only the tables that hold all these words in one place, with the rows or the text they are in
  --page LIST      print these tables (their numbers in the list, comma-separated)
  --period P       the filing: 2026-Q3, or 2025-FY for the annual report (default: the newest)
  --refresh        ignore the local cache

Exit codes: 0 ok; 1 FMP error or nothing found; 2 API-key problem or a usage error.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fmp_client import DAY, FMPClient, FMPError, InvalidKey, iso_day  # noqa: E402
from symbols import normalize_symbol  # noqa: E402

# ============================================================ links to the filings
ANNUAL, QUARTERLY, CURRENT = ("10-K", "20-F", "40-F"), ("10-Q",), ("8-K", "6-K")
RESULTS_WITHIN = (-1, 3)  # days from the report day within which the filing with the results is made
RESULTS_BEFORE = 80       # days the results come before their 10-Q, 10-K or 20-F at most
RESULTS_NAME = re.compile(r"ex[-_]?99|exhibit|earn|press|result", re.I)
SEC_URL = re.compile(r"https://www\.sec\.gov/[^\s()<>\"]+")


def filing_links(rows, reported=None, cik=None):
    """{"annual", "quarterly", "results": {"form", "date", "url"} or None each, "all": the company's page on EDGAR}.

    rows: FMP's list of the company's filings over the last year or so; reported: the day of its latest report. results
    is the filing with that report's press release (its index page, which lists the exhibits), unless a 10-Q or annual
    report shows that FMP's calendar has missed a report since; quarterly only one later than the annual report."""
    found = sorted(((iso_day(r.get("filingDate")), i, r) for i, r in enumerate(rows or []) if isinstance(r, dict)
                    and iso_day(r.get("filingDate"))), key=lambda x: (x[0], -x[1]))

    def link(row, key):
        url = str(row.get(key) or row.get("finalLink") or "")
        return {"form": row["formType"], "date": str(row["filingDate"])[:10], "url": url} if SEC_URL.fullmatch(url) \
            else None

    def newest(forms, after=None):
        rows = [r for day, _, r in found if r.get("formType") in forms and not (after and day <= after)]
        return link(rows[-1], "finalLink") if rows else None
    annual, day = newest(ANNUAL), iso_day(reported)
    near = [r for d, _, r in found if day and r.get("formType") in CURRENT
            and RESULTS_WITHIN[0] <= (d - day).days <= RESULTS_WITHIN[1]]
    named = [r for r in near if RESULTS_NAME.search(str(r.get("finalLink") or "").rsplit("/", 1)[-1])]
    cik = str(cik or "").strip()
    quarterly = newest(QUARTERLY, iso_day(annual["date"]) if annual else None)
    last = quarterly or annual
    if last and near and (iso_day(last["date"]) - day).days > RESULTS_BEFORE:
        near = []
    return {"annual": annual, "quarterly": quarterly, "results": link((named or near)[0], "link") if near else None,
            "all": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&owner=exclude&count=40"
            if cik.isdigit() else None}


# ============================================================ the notes
NOTES_TTL = 30 * DAY   # a filing's notes do not change
PERIODS = ("Q1", "Q2", "Q3", "Q4", "FY")
FOUND_PAGES = 20       # pages --find lists, and how much of each it shows
FOUND_ROWS = 6
NEAR = 200             # characters around a word of a text in which the other words must be
LONG_TEXT = 8000       # characters of a text --page prints
# FMP repeats each note's text under these titles, cut into its tables and its accounting policies
REPEATS = re.compile(r"\((?:tables|policies)\)", re.I)
NOISE = re.compile(r"\[(?:abstract|line items|table|roll forward)\]$", re.I)  # the taxonomy's headings
MARK = re.compile(r"\[\d+\]")  # a footnote's


def periods_available(client, symbol):
    """[(fiscal year, period)] of the filings FMP has the notes of, the newest first."""
    rows = client.get("financial-reports-dates", symbol=symbol)
    out = {(int(r["fiscalYear"]), str(r["period"])) for r in rows or []
           if isinstance(r, dict) and str(r.get("fiscalYear")).isdigit() and r.get("period") in PERIODS}
    return sorted(out, key=lambda x: (x[0], PERIODS.index(x[1])), reverse=True)


def _clean(text):
    return " ".join(str(text).split()).replace("|", "/")


def read_pages(report):
    """The tables and texts of one filing, in its order: [{"number", "title", "columns", "rows": [(label, values)],
    "notes": the footnotes, "text": True for a note in words}].

    FMP gives each as a list of one-key rows. The first is the title with the units, with either the columns' dates or
    the length of each column's period ("3 Months Ended"; null: the same as the column before it); the dates are then in
    a second row named "items", where null is a column of footnote marks. A later "items" row starts the copy of a
    table that is in the text or the footnotes."""
    report = report[0] if isinstance(report, list) and report else report
    out, number = [], 0
    for page in (report.values() if isinstance(report, dict) else ()):
        given = [next(iter(r.items())) for r in page if isinstance(r, dict) and r] if isinstance(page, list) else []
        if not given:
            continue
        number += 1
        (title, heads), given = given[0], [(_clean(k.replace("[Member]", "")), v if isinstance(v, list) else [v])
                                           for k, v in given[1:]]
        if REPEATS.search(title):
            continue
        heads = heads if isinstance(heads, list) else [heads]
        if given and given[0][0] == "items":
            lengths, heads, length = heads, list(given.pop(0)[1]), ""
            for i, date in enumerate(heads):
                if i < len(lengths) and lengths[i] is not None:
                    length = _clean(lengths[i]).replace("Ended", "to")
                heads[i] = date if date is None else f"{length} {date}"
        columns = {i: _clean(h) for i, h in enumerate(heads) if h is not None}
        notes = [f"{k} {_clean(v[0])}" for k, v in given if MARK.fullmatch(k) and v]
        rows = []
        for label, values in given:
            if label == "items" or MARK.match(label):
                break
            if not NOISE.search(label):
                marks = sorted({v for i, v in enumerate(values) if i not in columns and MARK.match(str(v))})
                rows.append((" ".join([label] + marks), [values[i] if i < len(values) else None for i in columns]))
        cells = [v for _, values in rows for v in values]
        out.append({"number": number, "title": _clean(title), "columns": list(columns.values()), "rows": rows,
                    "notes": notes, "text": any(isinstance(v, str) and len(v) > NEAR for v in cells)
                    and not any(isinstance(v, (int, float)) for v in cells)})
    return out


def _cell(v, limit=NEAR):
    if isinstance(v, bool) or v is None:
        return ""
    if isinstance(v, (int, float)):
        return f"{v:,.0f}" if v == int(v) else f"{v:,.4f}".rstrip("0")
    v = _clean(v)
    return v if len(v) <= limit else f"{v[:limit]} ... ({len(v) - limit:,} more characters)"


def print_page(page):
    """One table as markdown, or the text of a note."""
    lines = [f"## {page['number']}. {page['title']}", ""]
    if page["text"]:
        for label, values in page["rows"]:
            lines += [f"**{label}**", " ".join(_cell(v, LONG_TEXT) for v in values if v), ""]
        return "\n".join(lines).rstrip()
    lines += ["|  | " + " | ".join(page["columns"]) + " |", "|" + "---|" * (len(page["columns"]) + 1)]
    for label, values in page["rows"]:
        cells = [_cell(v) for v in values]
        # a row without figures names the segment, product or date the rows under it are about
        lines.append(f"| {label if any(cells) else f'**{label}**'} | " + " | ".join(cells) + " |")
    return "\n".join(lines + ([""] + page["notes"] if page["notes"] else []))


def find(pages, query):
    """[(page, [what was found in it])], tables before texts: the pages with all the words of `query` in the title, in
    one row (with the name of the group of rows it is in) or near each other in a text."""
    words = _clean(query).lower().split()

    def holds(text):
        return all(w in text.lower() for w in words)
    out = []
    for page in pages:
        hits, group = [], ""
        for label, values in page["rows"]:
            if page["text"]:
                text, end = " ".join(_clean(v) for v in values if v), -1
                for m in re.finditer(re.escape(words[0]), text.lower()):
                    start = max(m.start() - NEAR, 0)
                    if m.start() > end and holds(text[start:m.start() + NEAR]):
                        end = m.start() + NEAR
                        hits.append(f"... {text[start:end]} ...")
                continue
            shown = " / ".join(c for c in map(_cell, values) if c)
            if not shown:
                group = label.rstrip(":")
            elif holds(f"{group} {label}"):
                hits.append(f"{group}{': ' if group else ''}{label}: {shown}")
        if hits or holds(page["title"]):
            out.append((page, hits))
    return sorted(out, key=lambda x: x[0]["text"])


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="The tables in the notes of a company's 10-K, 10-Q or 20-F (from FMP)")
    ap.add_argument("symbol")
    ap.add_argument("--find", default=None)
    ap.add_argument("--page", default=None)
    ap.add_argument("--period", default=None)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    if a.find is not None and not a.find.strip():
        ap.error("--find needs at least one word")
    try:
        numbers = [int(x) for x in a.page.split(",") if x.strip()] if a.page else []
        wanted = re.fullmatch(r"(\d{4})-?(Q[1-4]|FY)", a.period.strip().upper()) if a.period else None
        if a.period and not wanted:
            raise ValueError
    except ValueError:
        ap.error("--page takes table numbers (43,66) and --period a filing (2026-Q3 or 2025-FY)")
    try:
        symbol = normalize_symbol(a.symbol)
    except ValueError as e:
        print(f"Cannot read {a.symbol!r}: {e}", file=sys.stderr)
        return 1
    try:
        client = FMPClient(refresh=a.refresh)
        available = periods_available(client, symbol)
        if not available:
            print(f"FMP has no filing notes for {symbol}.", file=sys.stderr)
            return 1
        year, period = (int(wanted[1]), wanted[2]) if wanted else available[0]
        if (year, period) not in available:
            print(f"FMP has no {year}-{period} filing for {symbol}. It has: "
                  f"{', '.join(f'{y}-{p}' for y, p in available[:12])}", file=sys.stderr)
            return 1
        pages = read_pages(client.get("financial-reports-json", ttl=NOTES_TTL, symbol=symbol, year=year, period=period))
    except InvalidKey as e:
        print(f"API key problem: {e}", file=sys.stderr)
        return 2
    except FMPError as e:
        print(f"FMP error: {e}", file=sys.stderr)
        return 1
    print(f"# {symbol} {year}-{period}: the notes FMP has of this filing\n")
    if numbers:
        chosen = [p for p in pages if p["number"] in numbers]
        print("\n\n".join(map(print_page, chosen)) if chosen else "No table has this number.")
        return 0 if chosen else 1
    if a.find:
        found = find(pages, a.find)
        for p, hits in found[:FOUND_PAGES]:
            print("\n".join([f"{p['number']}. {p['title']}"] + [f"   - {h}" for h in hits[:FOUND_ROWS]]))
        more = len(found) - FOUND_PAGES
        print(f"... and {more} more." if more > 0 else "" if found else f"Nothing holds all these words: {a.find}")
        return 0 if found else 1
    print("Filings: " + ", ".join(f"{y}-{p}" for y, p in available[:12]) + "\n\nTables:")
    print("\n".join(f"{p['number']}. {p['title']} ({len(p['rows'])} rows)" for p in pages if not p["text"]))
    print("\nTexts:\n" + "\n".join(f"{p['number']}. {p['title']}" for p in pages if p["text"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

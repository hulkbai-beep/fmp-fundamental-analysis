#!/usr/bin/env python3
"""
S&P 500 earnings and valuation from FactSet Earnings Insight, read from the weekly history tables.

FactSet publishes Earnings Insight (free, usually every Friday): S&P 500 earnings and revenue growth, beat rates,
guidance, forward and trailing P/E and some sector figures. A weekly task copies the key figures of each issue into
two tables:
  index_history.csv   one row per issue (report_date): the S&P 500 figures
  sector_history.csv  one row per issue x sector x metric (eps_growth: the quarter's growth in %, fwd_pe)
This module reads them and makes no request to FactSet. With an FMP key it also fetches the S&P 500 level (2 calls:
the quote of ^GSPC, and its daily closes to date the close FactSet used).

  python factset.py                    the latest issue against the previous one, estimates at the current S&P 500
                                       level, the trend of the last 8 issues and the sectors
  python factset.py --weeks 12         issues in the trend table (default 8)
  python factset.py --dir DIR          read the tables from DIR
  python factset.py --price 7297.49    use this S&P 500 level instead of FMP's (add --price-date YYYY-MM-DD)
  python factset.py --no-price         no API call: FactSet's own close only
  python factset.py --json out.json    also write the figures to a JSON file
  python factset.py --refresh          ignore the local cache for the S&P 500 level

Where the tables are read from: --dir, else the FACTSET_DIR environment variable; else, of the folders below that
hold index_history.csv, the one whose latest issue is the newest:
  /mnt/project-files/factset   the Claude project's shared folder, where the weekly task writes them
  data/factset                 in this skill's folder (kept out of git; a copy on your computer)

Estimates (derived here, not published by FactSet; the output labels each one):
- Next-12-month EPS = FactSet's close / its forward 12-month P/E.
- The next 12 months from FactSet's close date are taken as a time-weighted blend of the current calendar year and
  the next (weight w of the current year = days left in it / days in the year), so
  EPS(CY1) = NTM EPS / (w + (1 - w) x (1 + growth of CY2)) and EPS(CY2) = EPS(CY1) x (1 + growth of CY2).
- P/E now = the current S&P 500 level / those EPS: it assumes the estimates have not moved since FactSet's date.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fmp_client import FMPError, InvalidKey  # noqa: E402

INDEX_FILE, SECTOR_FILE = "index_history.csv", "sector_history.csv"
PROJECT_DIR = Path("/mnt/project-files/factset")   # the Claude project's shared folder (cloud sessions)
SKILL_DIR = HERE.parent / "data" / "factset"         # a local copy in the skill's folder (ignored by git)
INDEX = "^GSPC"                                      # FMP's symbol of the S&P 500 index
PDF_URL = ("https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/"
           "EarningsInsight_{:%m%d%y}.pdf")
STALE_DAYS = 8       # an issue a week, plus a day for the weekly task, which runs on Saturdays
GAP_DAYS = 8         # two issues further apart than this have a missing week between them
CLOSE_MATCH = 0.015  # FactSet and FMP both give the close to the cent
NUMERIC = ("eps_growth", "rev_growth", "net_margin", "beat_eps_pct", "beat_rev_pct", "guidance_neg", "guidance_pos",
           "q_next_eps_growth", "cy_eps_growth", "cy_next_eps_growth", "fwd_pe", "fwd_pe_5y", "fwd_pe_10y", "ttm_pe",
           "target", "close", "buy_pct", "hold_pct", "sell_pct")
# FactSet's analyst figures that the skill does not show (v2.0 has no analyst price targets or ratings); they stay
# in the tables, and build() leaves them out of the view.
NOT_SHOWN = ("target", "buy_pct", "hold_pct", "sell_pct")


# ============================================================ reading the tables
def num(s):
    """A number from a table cell, or None for an empty or non-numeric cell ("NOT FOUND", "n/a")."""
    try:
        v = float(str(s).strip().replace(",", ""))
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def iso_day(s):
    s = str(s or "").strip()[:10]
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def reported_of(text):
    """The "reported" cell: "93%" (share of the S&P 500 that has reported) or "2 cos" (a count, early in a season)."""
    s = str(text or "").strip()
    m = re.fullmatch(r"([\d.]+)\s*%", s)
    if m:
        return {"text": s, "pct": float(m.group(1)), "count": None}
    m = re.fullmatch(r"(\d+)\s*(?:cos?|companies)\.?", s, re.I)
    if m:
        return {"text": s, "pct": None, "count": int(m.group(1))}
    return {"text": s, "pct": None, "count": None} if s else None


def year_of(label):
    """2026 from "CY 2026" (or "Q4 2026"), else None."""
    m = re.search(r"(\d{4})\s*$", str(label or ""))
    return int(m.group(1)) if m else None


def latest_date(folder):
    """(the newest report_date in folder/index_history.csv or None, why the file could not be read or None). A folder
    without the file gives (None, None)."""
    path = Path(folder) / INDEX_FILE
    if not path.is_file():
        return None, None
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            days = [iso_day(r.get("report_date")) for r in csv.DictReader(fh)]
    except (OSError, csv.Error, UnicodeDecodeError) as e:
        return None, f"{type(e).__name__}: {e}"
    days = [d for d in days if d]
    return (max(days) if days else None), None


def find_tables(folder=None, env=None, candidates=None, option="--dir"):
    """Where the tables are: {"dir": Path or None, "how": what chose it, "looked": the folders checked, "skipped":
    candidate folders whose table could not be read, "option": the command-line option that names a folder,
    "error": why there is none}. An explicit folder (folder, given with `option`, else FACTSET_DIR) is the only one
    tried, and is used whenever it holds index_history.csv (load() then says what is wrong with it); otherwise the
    candidate folder with the newest issue wins (the first one listed on a tie)."""
    env = os.environ if env is None else env
    explicit = [(folder, option)] if folder else ([(env["FACTSET_DIR"], "FACTSET_DIR")] if env.get("FACTSET_DIR")
                                                  else [])
    if explicit:
        path, how = Path(explicit[0][0]).expanduser(), explicit[0][1]
        base = {"how": how, "looked": [str(path)], "skipped": [], "option": option}
        if (path / INDEX_FILE).is_file():
            return dict(base, dir=path, error=None)
        return dict(base, dir=None, error=f"no {INDEX_FILE} in {path} ({how})")
    cands = candidates if candidates is not None else (
        (PROJECT_DIR, "the Claude project's shared folder"), (SKILL_DIR, "the skill's data/factset folder"))
    found, skipped = [], []
    for i, (p, how) in enumerate(cands):
        day, err = latest_date(p)
        if err:
            skipped.append(f"{Path(p) / INDEX_FILE} ({err})")
        elif day:
            found.append((day, i, Path(p), how))
    looked = [str(p) for p, _ in cands]
    base = {"looked": looked, "skipped": skipped, "option": option}
    if not found:
        error = f"no {INDEX_FILE} with a dated issue in " + " or ".join(looked)
        if skipped:
            error += "; could not read " + ", ".join(skipped)
        return dict(base, dir=None, how=None, error=error)
    day, _, path, how = max(found, key=lambda f: (f[0], -f[1]))
    others = [f"{p} (latest {d})" for d, _, p, _ in found if p != path]
    if others:
        how += "; newest of the folders found, also " + ", ".join(others)
    return dict(base, dir=path, how=how, error=None)


def load(folder):
    """{"issues": the index rows oldest first, "sectors": the sector rows, "warnings": [...]}. Numbers are floats
    (None when the cell is empty); a row without a valid report_date is skipped, and of two rows for one date the
    later one is kept, each with a warning."""
    folder, warnings = Path(folder), []
    by_day = {}
    with open(folder / INDEX_FILE, encoding="utf-8-sig", newline="") as fh:
        for n, r in enumerate(csv.DictReader(fh), start=2):
            d = iso_day(r.get("report_date"))
            if not d:
                warnings.append(f"{INDEX_FILE} line {n}: no valid report_date, skipped")
                continue
            if d in by_day:
                warnings.append(f"{INDEX_FILE}: two rows for {d}, the later one kept")
            issue = {k: (v or "").strip() for k, v in r.items() if k}
            issue.update({k: num(r.get(k)) for k in NUMERIC})
            issue["report_date"], issue["reported"] = d.isoformat(), reported_of(r.get("reported"))
            by_day[d] = issue
    sectors = []
    path = folder / SECTOR_FILE
    if path.exists():
        try:
            with open(path, encoding="utf-8-sig", newline="") as fh:
                for n, r in enumerate(csv.DictReader(fh), start=2):
                    d, v = iso_day(r.get("report_date")), num(r.get("value"))
                    metric = (r.get("metric") or "").strip()
                    if not d or v is None or metric not in ("eps_growth", "fwd_pe") or not (r.get("sector") or "").strip():
                        warnings.append(f"{SECTOR_FILE} line {n}: incomplete row, skipped")
                        continue
                    sectors.append({"report_date": d.isoformat(), "quarter": (r.get("quarter") or "").strip(),
                                    "sector": r["sector"].strip(), "metric": metric, "value": v,
                                    "extraction": (r.get("extraction") or "").strip()})
        except (UnicodeDecodeError, csv.Error, OSError) as e:
            sectors = []
            warnings.append(f"could not read {SECTOR_FILE} ({type(e).__name__}: {e}), so no sectors are shown; "
                            "save it as UTF-8 CSV")
    else:
        warnings.append(f"no {SECTOR_FILE} in {folder}")
    return {"issues": [by_day[d] for d in sorted(by_day)], "sectors": sectors, "warnings": warnings}


# ============================================================ the S&P 500 level (FMP)
def level_requests(client, issue_date, today):
    """The requests behind the current S&P 500 level, as {name: (fn, args, kwargs)} for macro.run_requests(): the
    quote of ^GSPC, and its daily closes from 10 days before the latest issue (to date the close FactSet used)."""
    start = (dt.date.fromisoformat(issue_date) - dt.timedelta(days=10)).isoformat()
    return {"fs_quote": (_quote, (client,), {}),
            "fs_closes": (_closes, (client, start, today.isoformat()), {})}


def _quote(client):
    """FMP's quote of the S&P 500, or None (with the reason in client.errors); a rejected key still raises."""
    try:
        return client.get("quote", symbol=INDEX)
    except InvalidKey:
        raise
    except FMPError as e:
        client.add_error(f"{INDEX} quote: {e}")
        return None


def _closes(client, start, end):
    try:
        return client.prices(INDEX, start, end)
    except InvalidKey:
        raise
    except Exception as e:  # noqa: BLE001 - an optional figure: record why and go on
        client.add_error(f"{INDEX} closes: {e}")
        return []


def us_eastern(ts):
    """A Unix timestamp as naive New York time (US daylight saving rules computed here, as analyze.py does: Python
    on Windows has no time zone database without the tzdata package)."""
    utc = dt.datetime.fromtimestamp(ts, dt.timezone.utc).replace(tzinfo=None)
    mar1, nov1 = dt.datetime(utc.year, 3, 1), dt.datetime(utc.year, 11, 1)
    start = mar1 + dt.timedelta(days=(6 - mar1.weekday()) % 7 + 7, hours=7)
    end = nov1 + dt.timedelta(days=(6 - nov1.weekday()) % 7, hours=6)
    return utc - dt.timedelta(hours=4 if start <= utc < end else 5)


def level_of(res):
    """The current S&P 500 level from the results of level_requests(): the quote, else the last daily close.
    {"value", "date", "time" (New York, "YYYY-MM-DD HH:MM", quote only), "source": "quote" | "close"} or None."""
    q = res.get("fs_quote")
    if isinstance(q, list):
        q = next((r for r in q if isinstance(r, dict)), None)
    q = q if isinstance(q, dict) else None
    px = num((q or {}).get("price"))
    if px and px > 0:
        ts = num(q.get("timestamp"))
        when = us_eastern(ts / 1000 if ts > 1e12 else ts) if ts and ts > 0 else None
        return {"value": px, "date": when.date().isoformat() if when else None,
                "time": when.strftime("%Y-%m-%d %H:%M") if when else None, "source": "quote"}
    closes = res.get("fs_closes") or []
    if closes:
        d, v = closes[-1]
        return {"value": v, "date": d, "time": None, "source": "close"}
    return None


def close_date(closes, issue):
    """The trading day whose FMP close is the close FactSet used for an issue (within the 7 days up to the issue
    date), or None when none matches."""
    c, d = issue.get("close"), iso_day(issue.get("report_date"))
    if c is None or not d:
        return None
    hits = [day for day, v in closes or [] if abs(v - c) < CLOSE_MATCH
            and d - dt.timedelta(days=7) <= dt.date.fromisoformat(day) <= d]
    return max(hits) if hits else None


def previous_weekday(d):
    """The weekday before d (market holidays are not known here)."""
    d -= dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d


# ============================================================ the view
def estimates(issue, asof, level=None):
    """The derived EPS and P/E of an issue (see the module docstring). {"status": "ok", "ntm": the next-12-month row,
    "cy_status": "ok" or why there are no calendar-year rows, "cy": those rows, ...}, or {"status": why not} when
    the issue's close or forward P/E is not usable. asof: the date of FactSet's close (a date)."""
    close, pe, g2 = issue.get("close"), issue.get("fwd_pe"), issue.get("cy_next_eps_growth")
    y1 = year_of(issue.get("cy"))
    missing = [k for k, v in (("close", close), ("fwd_pe", pe)) if v is None]
    if missing:
        return {"status": "missing", "missing": missing}
    if close <= 0 or pe <= 0:
        return {"status": "invalid"}
    lv = (level or {}).get("value")

    def row(label, eps, growth, pe_close):
        return {"label": label, "eps": eps, "growth": growth, "pe_factset_close": pe_close,
                "pe_now": lv / eps if lv else None}

    out = {"status": "ok", "asof": asof.isoformat(), "ntm": row("Next 12 months", close / pe, None, pe), "cy": []}
    cy_missing = [k for k, v in (("cy_next_eps_growth", g2), ("cy", y1)) if v is None]
    if cy_missing:
        return dict(out, cy_status="missing", cy_missing=cy_missing)
    if g2 <= -100:
        return dict(out, cy_status="invalid")
    if asof.year != y1:
        return dict(out, cy_status="window", asof_year=asof.year, cy_year=y1)
    days = (dt.date(y1, 12, 31) - asof).days
    year_days = (dt.date(y1 + 1, 1, 1) - dt.date(y1, 1, 1)).days
    w, g = days / year_days, g2 / 100

    def calendar(p, wt, gg):
        ntm = close / p
        e1 = ntm / (wt + (1 - wt) * (1 + gg))
        return ntm, e1, e1 * (1 + gg)

    _, e1, e2 = calendar(pe, w, g)
    # how far the one-decimal rounding of the P/E and the growth, and a weighting by whole months, move the EPS
    alt_w = ((12 - asof.month) / 12, (13 - asof.month) / 12, w)
    spread = 0.0
    for p in (pe - 0.05, pe, pe + 0.05):
        for wt in alt_w:
            for gg in (g - 0.0005, g, g + 0.0005):
                _, a1, a2 = calendar(p, wt, gg)
                spread = max(spread, abs(a1 / e1 - 1), abs(a2 / e2 - 1))
    return dict(out, cy_status="ok", weight=w, days_left=days, year_days=year_days, growth_next=g2, spread=spread,
                cy=[row(f"CY {y1}", e1, issue.get("cy_eps_growth"), close / e1),
                    row(f"CY {y1 + 1}", e2, g2, close / e2)])


# (key, label, kind, period field): the rows set side by side for two issues. A label's {} is the row's period.
COMPARE = {
    "valuation": (("fwd_pe", "Forward 12-month P/E", "pe", None),
                  ("fwd_pe_5y", "5-year average forward P/E", "pe", None),
                  ("fwd_pe_10y", "10-year average forward P/E", "pe", None),
                  ("ttm_pe", "Trailing 12-month P/E", "pe", None),
                  ("close", "S&P 500 close FactSet used", "level", None)),
    "earnings": (("eps_growth", "{} EPS growth", "pct", "headline_q"),
                 ("rev_growth", "{} revenue growth", "pct", "headline_q"),
                 ("net_margin", "{} net margin", "pct", "headline_q"),
                 ("q_next_eps_growth", "{} EPS growth (estimate)", "pct", "q_next"),
                 ("cy_eps_growth", "{} EPS growth", "pct", "cy"),
                 ("cy_next_eps_growth", "{} EPS growth", "pct", "cy_next")),
    "season": (("reported", "Companies reported", "reported", "scorecard_q"),
               ("beat_eps_pct", "Beat EPS estimates", "pct", "scorecard_q"),
               ("beat_rev_pct", "Beat revenue estimates", "pct", "scorecard_q"),
               ("guidance", "{} EPS guidance: negative / positive", "guidance", "guidance_q")),
}


def period(issue, field):
    if not issue or not field:
        return None
    if field == "cy_next":
        y = year_of(issue.get("cy"))
        return f"CY {y + 1}" if y else None
    return issue.get(field) or None


def value(issue, key):
    if not issue:
        return None
    if key == "guidance":
        neg, pos = issue.get("guidance_neg"), issue.get("guidance_pos")
        return None if neg is None and pos is None else [neg, pos]
    return issue.get(key)


def compare(latest, prev):
    """{group: [row]} for the latest issue against the previous one. A row: {"key", "label", "kind", "period",
    "latest", "prev", "prev_period" (when the previous issue's period differs, which leaves no change), "change"}.
    The change is a difference (points for percentages, P/E points) except for the close (a ratio - 1)."""
    out = {}
    for group, rows in COMPARE.items():
        out[group] = []
        for key, label, kind, field in rows:
            per, pper = period(latest, field), period(prev, field)
            a, b = value(latest, key), value(prev, key)
            same = per == pper
            change = None
            if same and a is not None and b is not None:
                if kind == "level":
                    change = a / b - 1 if b else None
                elif kind == "guidance":
                    change = [x - y if x is not None and y is not None else None for x, y in zip(a, b)]
                elif kind in ("pe", "pct"):
                    change = a - b
                elif kind == "reported" and a.get("pct") is not None and b.get("pct") is not None:
                    change = a["pct"] - b["pct"]
            if key == "eps_growth" and latest.get("growth_type"):
                label = "{} EPS growth (" + latest["growth_type"] + ")"
            # FactSet's growth is "estimated" before a season and "blended" during it: say so when the two differ
            note = (prev.get("growth_type") if key == "eps_growth" and prev and b is not None
                    and prev.get("growth_type") != latest.get("growth_type") else None) or None
            out[group].append({"key": key, "label": label.format(per or "n/a") if "{}" in label else label,
                               "kind": kind, "period": per, "latest": a, "prev": b,
                               "prev_period": None if same or prev is None else pper, "prev_note": note,
                               "change": change})
    return out


def gaps(issues):
    """The pairs of consecutive issues more than GAP_DAYS apart (a missing week between them)."""
    days = [dt.date.fromisoformat(i["report_date"]) for i in issues]
    return [[a.isoformat(), b.isoformat()] for a, b in zip(days, days[1:]) if (b - a).days > GAP_DAYS]


def extreme(issues, key):
    vals = [(i[key], i["report_date"]) for i in issues if i.get(key) is not None]
    if not vals:
        return None
    lo, hi = min(vals), max(vals, key=lambda x: (x[0], x[1]))
    return {"low": lo[0], "low_date": lo[1], "high": hi[0], "high_date": hi[1], "issues": len(vals)}


def sector_view(sectors, latest, prev):
    """The sectors FactSet's text named in the latest issue: each one's growth for the quarter and forward P/E, and
    the previous issue's (growth only for the same quarter)."""
    def of(day):
        out = {}
        for r in sectors:
            if r["report_date"] == day:
                out.setdefault(r["sector"], {})[r["metric"]] = (r["value"], r["quarter"])
        return out
    now = of(latest["report_date"])
    before = of(prev["report_date"]) if prev else {}
    rows = []
    for name, m in now.items():
        b = before.get(name, {})
        g, q = m.get("eps_growth", (None, None))
        gp = b.get("eps_growth", (None, None))
        gp = gp[0] if gp[1] == q else None
        pe = m.get("fwd_pe", (None, None))[0]
        pp = b.get("fwd_pe", (None, None))[0]
        rows.append({"sector": name, "quarter": q or None, "eps_growth": g, "eps_growth_prev": gp,
                     "eps_growth_change": g - gp if g is not None and gp is not None else None,
                     "fwd_pe": pe, "fwd_pe_prev": pp,
                     "fwd_pe_change": pe - pp if pe is not None and pp is not None else None})
    quarters = sorted({r["quarter"] for r in rows if r["quarter"]}, key=quarter_key)
    rows.sort(key=lambda r: (r["eps_growth"] is None, quarter_key(r["quarter"] or ""), -(r["eps_growth"] or 0),
                             -(r["fwd_pe"] or 0)))
    # one quarter: it heads the growth column; several (FactSet's text sometimes names next quarter's revisions):
    # each row carries its own
    return {"rows": rows, "quarter": quarters[0] if len(quarters) == 1 else None, "quarters": quarters}


def quarter_key(q):
    """("Q3 2026" -> (2026, 3)) for sorting; anything else sorts last."""
    m = re.fullmatch(r"Q([1-4])\s*(\d{4})", str(q).strip())
    return (int(m.group(2)), int(m.group(1))) if m else (9999, 9)


def public(issue):
    """An issue without the analyst figures the skill does not show."""
    return {k: v for k, v in issue.items() if k not in NOT_SHOWN} if issue else None


def build(data, today, level=None, closes=None, weeks=8, source=None, level_note=None):
    """The view of the tables: everything the report and the page show. data: load(); level: the current S&P 500
    level (level_of(), or {"value", "date", "source": "given"}); closes: FMP's daily closes of ^GSPC, to date
    FactSet's close; source: find_tables(); level_note: why there is no level."""
    issues = data["issues"]
    if not issues:
        return {"status": "empty", "source": shown(source), "warnings": data.get("warnings", [])}
    latest, prev = issues[-1], (issues[-2] if len(issues) > 1 else None)
    d = dt.date.fromisoformat(latest["report_date"])
    matched = close_date(closes, latest)
    asof = dt.date.fromisoformat(matched) if matched else previous_weekday(d)
    # closes covering the days before the issue that match none of them point to a wrong close in the table
    first = min((day for day, _ in closes or []), default=None)
    checked = latest.get("close") is not None and first is not None and \
        dt.date.fromisoformat(first) <= d - dt.timedelta(days=4)
    close_check = "matched" if matched else ("no_match" if checked else "unchecked")
    warnings = list(data.get("warnings", [])) + [f"could not read {x}" for x in (source or {}).get("skipped", [])]
    lv = dict(level) if level else None
    if lv and latest.get("close"):
        lv["change"] = lv["value"] / latest["close"] - 1
    age = (today - d).days
    trend = [public(i) for i in reversed(issues[-max(1, weeks):])]
    return {
        "status": "ok", "today": today.isoformat(),
        "source": dict(shown(source), issues=len(issues), first=issues[0]["report_date"], last=latest["report_date"]),
        "latest": dict(public(latest), pdf=PDF_URL.format(d)),
        "previous": public(prev),
        "close_date": matched, "asof": asof.isoformat(), "asof_confirmed": bool(matched), "close_check": close_check,
        "age_days": age, "stale": age > STALE_DAYS,
        "level": lv, "level_note": level_note,
        "estimates": estimates(latest, asof, lv),
        "compare": compare(latest, prev),
        "range": {"fwd_pe": extreme(issues, "fwd_pe"), "ttm_pe": extreme(issues, "ttm_pe")},
        "trend": trend, "gaps": gaps(issues),
        "history": [{k: i.get(k) for k in ("report_date", "fwd_pe", "fwd_pe_5y", "fwd_pe_10y", "ttm_pe", "close")}
                    for i in issues],
        "sectors": sector_view(data["sectors"], latest, prev),
        "warnings": warnings,
    }


def shown(src):
    """find_tables() as the view gives it (plain JSON: the folder as a string)."""
    return dict(src or {}, dir=str(src["dir"]) if (src or {}).get("dir") else None)


def prepare(folder=None, option="--dir"):
    """(source, data, view) for a run: source is find_tables(), data is load(); view is the final answer when there is
    nothing to build (no tables, unreadable, no issue), else None. option: how the caller's command line names a
    folder (for the advice when there are no tables)."""
    src = find_tables(folder, option=option)
    if not src["dir"] and src.get("skipped"):              # tables there, but none could be read
        return src, None, {"status": "unreadable", "source": shown(src),
                           "error": "could not read " + ", ".join(src["skipped"])}
    if not src["dir"]:
        return src, None, {"status": "not_found", "source": shown(src),
                           "pattern": PDF_URL.replace("{:%m%d%y}", "MMDDYY")}
    try:
        data = load(src["dir"])
    except (OSError, csv.Error, UnicodeDecodeError) as e:
        return src, None, {"status": "unreadable", "source": shown(src), "error": f"{type(e).__name__}: {e}"}
    if not data["issues"]:
        return src, None, {"status": "empty", "source": shown(src), "warnings": data["warnings"]}
    return src, data, None


def finish(src, data, res, today, client=None, weeks=8, price=None, price_date=None, note=None):
    """build() from the results of level_requests() (res; None when they were not run). price: a level given by the
    user, used instead of FMP's; note: why there is no level, when the requests were not run."""
    res = res or {}
    closes = res.get("fs_closes") or []
    if price is not None:
        level = {"value": price, "date": price_date, "time": None, "source": "given"}
    else:
        level = level_of(res)
        if not level and note is None:
            errs = [e for e in (client.errors if client else []) if INDEX in e]
            note = "unavailable from FMP" + (f" ({'; '.join(dict.fromkeys(errs))})" if errs else "")
    return build(data, today, level=level, closes=closes, weeks=weeks, source=src, level_note=note)


def collect(folder=None, today=None, client=None, weeks=8, price=None, price_date=None, no_price=False):
    """prepare() + the S&P 500 level + finish(), for the command line and the local page. client: an FMPClient (None:
    no level from FMP)."""
    today = today or dt.date.today()
    src, data, done = prepare(folder)
    if done:
        return done
    res, note = None, None
    if no_price:
        note = "not fetched (--no-price)"
    elif client is None:
        note = "not fetched (no FMP key)"
    else:
        reqs = level_requests(client, data["issues"][-1]["report_date"], today)
        if price is not None:
            reqs.pop("fs_quote")  # the closes still date FactSet's close
        try:
            res = {k: fn(*a, **kw) for k, (fn, a, kw) in reqs.items()}
        except InvalidKey as e:  # a key that is set but rejected: the tables need none
            res, note = None, f"not fetched: {e}"
    return finish(src, data, res, today, client=client, weeks=weeks, price=price, price_date=price_date, note=note)


# ============================================================ rendering
def fnum(v, digits=1):
    return "n/a" if v is None else f"{v:,.{digits}f}"


def fpct(v, digits=1):
    return "n/a" if v is None else f"{v:.{digits}f}%"


def fbeat(v):
    """A beat rate as FactSet gives it: whole percents, or one decimal when worked out from counts."""
    return "n/a" if v is None else (f"{v:.0f}%" if abs(v - round(v)) < 1e-9 else f"{v:.1f}%")


def signed(v, digits=1, unit=""):
    """A change with its sign; no sign when it rounds to zero."""
    if v is None:
        return ""
    if abs(v) < 0.5 * 10 ** -digits:
        return f"{0:.{digits}f}{unit}"
    return f"{v:+.{digits}f}{unit}"


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(" ".join(str(c).split()) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def cell(row, which):
    v = row[which]
    k = row["kind"]
    if k == "pe":
        s = fnum(v)
    elif k == "level":
        s = fnum(v, 2)
    elif k == "pct":
        s = fbeat(v) if row["key"].startswith("beat") else fpct(v)
    elif k == "reported":
        s = "n/a" if not v else (f"{v['count']} companies" if v.get("count") is not None else v["text"])
    else:  # guidance
        s = "n/a" if not v else " / ".join("n/a" if x is None else f"{x:.0f}" for x in v)
    if which == "prev" and s != "n/a":
        extra = [x for x in (row.get("prev_period"), row.get("prev_note")) if x]
        if extra:
            s += f" ({', '.join(extra)})"
    return s


def change_cell(row):
    c, k = row["change"], row["kind"]
    if c is None:
        return ""
    if k == "level":
        return signed(c * 100, 1, "%")
    if k == "guidance":
        return " / ".join("" if x is None else signed(x, 0) for x in c)
    if k == "reported":
        return signed(c, 0 if abs(c - round(c)) < 1e-9 else 1, "pt")
    return signed(c, 1, "pt" if k == "pct" else "")


def compare_table(v, group, first):
    prev = v["previous"]
    heads = [first, v["latest"]["report_date"]] + ([prev["report_date"], "Change"] if prev else [])
    rows = []
    for r in v["compare"][group]:
        rows.append([r["label"], cell(r, "latest")] + ([cell(r, "prev"), change_cell(r)] if prev else []))
    return table(heads, rows)


def level_text(lv):
    if lv["source"] == "quote":
        when = f"FMP quote, {lv['time']} New York time" if lv.get("time") else "FMP quote"
    elif lv["source"] == "close":
        when = f"FMP close of {lv['date']}"
    else:
        when = "given on the command line" + (f", {lv['date']}" if lv.get("date") else "")
    return f"{fnum(lv['value'], 2)} ({when})"


def close_sentence(v):
    """What the text says about the date of FactSet's close when FMP's closes did not confirm it, else None."""
    if v["close_check"] == "no_match":
        return (f"FactSet's close of {fnum(v['latest'].get('close'), 2)} matches none of FMP's S&P 500 closes in the "
                f"week before the issue (check the table for an extraction slip); its date is taken as {v['asof']}, "
                "the weekday before the issue.")
    if v["close_check"] == "unchecked":
        return (f"FactSet's close date is taken as {v['asof']}, the weekday before the issue; it could not be checked "
                "against FMP's closes.")
    return None


def estimates_md(v, compact=False):
    e, lv, latest = v["estimates"], v["level"], v["latest"]
    out = []
    if lv:
        s = f"S&P 500 now: {level_text(lv)}"
        if lv.get("change") is not None:
            s += f", {signed(lv['change'] * 100, 1, '%')} from FactSet's close of {fnum(latest.get('close'), 2)}"
        out.append(s + ".")
    else:
        out.append(f"S&P 500 now: {v.get('level_note') or 'not available'}" +
                   ("; the P/E below is at FactSet's close only." if e["status"] == "ok" else "."))
    if e["status"] != "ok":
        why = {"missing": "the issue lacks " + ", ".join(e.get("missing", [])),
               "invalid": "the issue's close or forward P/E is not positive"}.get(e["status"], e["status"])
        out.append(f"No estimates: {why}.")
        return out
    rows = []
    for r in [e["ntm"]] + e["cy"]:
        pe_close = f"{fnum(r['pe_factset_close'])} (FactSet)" if r is e["ntm"] else fnum(r["pe_factset_close"])
        rows.append([r["label"], fnum(r["eps"]), "" if r["growth"] is None else fpct(r["growth"]), pe_close,
                     fnum(r["pe_now"]) if lv else "n/a"])
    out.append(table(["Earnings", "EPS (USD, estimate)", "EPS growth (FactSet)", "P/E at FactSet's close", "P/E now"],
                     rows))
    method = (f"The EPS, and every P/E but FactSet's own forward P/E, are estimates worked out from FactSet's figures, "
              f"not published by FactSet: next-12-month EPS = {fnum(latest['close'], 2)} / {fnum(latest['fwd_pe'])}")
    if e["cy_status"] == "ok":
        cy1, cy2 = e["cy"][0]["label"], e["cy"][1]["label"]
        g = 1 + e["growth_next"] / 100
        out.append(method + f"; the next 12 months from {v['asof']} count {e['weight']:.3f} of {cy1} ({e['days_left']} "
                   f"of {e['year_days']} days) and {1 - e['weight']:.3f} of {cy2}, so {cy1} EPS = "
                   f"{fnum(e['ntm']['eps'])} / ({e['weight']:.3f} + {1 - e['weight']:.3f} x {g:.3f}) and {cy2} EPS = "
                   f"{cy1} EPS x {g:.3f}.")
        out.append(f"The one-decimal rounding of FactSet's P/E and growth, and a weighting by whole months instead of "
                   f"days, move the calendar-year EPS by up to {e['spread'] * 100:.1f}%." +
                   (f" P/E now assumes the estimates have not changed since {v['asof']}." if lv else ""))
    else:
        y, c = e.get("asof_year") or 0, e.get("cy_year") or 0
        lacks = {"cy_next_eps_growth": "next year's EPS growth", "cy": "the calendar year its growth is for"}
        why = {"missing": "the issue lacks " + " and ".join(lacks.get(k, k) for k in e.get("cy_missing", [])),
               "invalid": "the issue's growth for the next calendar year is not usable",
               "window": (f"the next 12 months from {v['asof']} fall in CY {y} and CY {y + 1}, and the issue gives "
                          f"growth for CY {c} and CY {c + 1}")}.get(e["cy_status"], e["cy_status"])
        out.append(method + f". No calendar-year estimates: {why}." +
                   (f" P/E now assumes the estimates have not changed since {v['asof']}." if lv else ""))
    note = close_sentence(v)
    if note:
        out.append(note)
    return out


def reported_words(rep):
    """ "93% of the S&P 500" or "2 companies" from a reported_of() dict."""
    if rep.get("count") is not None:
        return f"{rep['count']} {'company' if rep['count'] == 1 else 'companies'}"
    return f"{fnum(rep['pct'], 0)}% of the S&P 500" if rep.get("pct") is not None else rep.get("text") or "n/a"


def season_note(v):
    rep = v["latest"].get("reported") or {}
    small = rep.get("count") is not None or (rep.get("pct") is not None and rep["pct"] < 20)
    return (f"Only {reported_words(rep)} had reported for {v['latest'].get('scorecard_q') or 'the quarter'}: the beat "
            "rates rest on a small sample." if small else None)


def trend_table(v):
    rows = []
    for i in v["trend"]:
        q = i.get("headline_q") or "n/a"
        g = "n/a" if i.get("eps_growth") is None else f"{q} {fpct(i['eps_growth'])}"
        cy = "n/a" if i.get("cy_eps_growth") is None else f"{i.get('cy') or 'CY'} {fpct(i['cy_eps_growth'])}"
        y = year_of(i.get("cy"))
        cyn = "n/a" if i.get("cy_next_eps_growth") is None else f"CY {y + 1 if y else '?'} {fpct(i['cy_next_eps_growth'])}"
        beat = f"{fbeat(i.get('beat_eps_pct'))} / {fbeat(i.get('beat_rev_pct'))}"
        neg, pos = i.get("guidance_neg"), i.get("guidance_pos")
        guide = "n/a" if neg is None and pos is None else (
            f"{i.get('guidance_q') or ''} {'n/a' if neg is None else f'{neg:.0f}'} / "
            f"{'n/a' if pos is None else f'{pos:.0f}'}").strip()
        rows.append([i["report_date"], fnum(i.get("close"), 2), fnum(i.get("fwd_pe")), fnum(i.get("ttm_pe")), g, cy,
                     cyn, beat, guide])
    return table(["Issue", "S&P 500 close", "Fwd P/E", "Trailing P/E", "Quarter EPS growth", "CY EPS growth",
                  "Next CY EPS growth", "Beat EPS / revenue", "Guidance neg / pos"], rows)


def sector_table(v):
    s = v["sectors"]
    one = s.get("quarter")

    def growth(r):
        g = fpct(r["eps_growth"])
        return g if one or r["eps_growth"] is None or not r["quarter"] else f"{r['quarter']} {g}"
    head = f"{one} EPS growth" if one else "EPS growth (quarter)"
    if not v["previous"]:
        return table(["Sector (GICS)", head, "Forward P/E"],
                     [[r["sector"], growth(r), fnum(r["fwd_pe"])] for r in s["rows"]])
    rows = [[r["sector"], growth(r), signed(r["eps_growth_change"], 1, "pt"), fnum(r["fwd_pe"]),
             signed(r["fwd_pe_change"], 1)] for r in s["rows"]]
    return table(["Sector (GICS)", head, "Change", "Forward P/E", "Change"], rows)


def intro(v):
    latest, prev = v["latest"], v["previous"]
    s = (f"Latest issue in the tables: {latest['report_date']}" +
         (f" (previous: {prev['report_date']})." if prev else "."))
    if v["asof_confirmed"]:
        s += f" FactSet's figures use the S&P 500 close of {fnum(latest.get('close'), 2)} on {v['close_date']}."
    out = [s]
    if v["stale"]:
        out.append(f"The latest issue is {v['age_days']} days old: FactSet has not published since (a holiday week, for "
                   "example), or the weekly update has not added the new issue yet.")
    return out


def notes_md(v, compact=False):
    src, latest = v["source"], v["latest"]
    span = (f"1 issue, of {src['first']}" if src["issues"] == 1 else
            f"{src['issues']} issues from {src['first']} to {src['last']}")
    out = [f"- Tables: {src.get('dir')} ({src.get('how')}), {span}" + ("; no issue between " + ", ".join(f"{a} and {b}" for a, b in v["gaps"])
                               if v["gaps"] else "") + "."]
    ext = latest.get("extraction") or "n/a"
    out.append(f"- Extraction of the {latest['report_date']} issue: {ext}" +
               (" (some sentences restated by the extraction tool; figures a little less certain)."
                if "paraphrase" in ext else "."))
    if latest.get("notes") and not compact:
        out.append(f"- Notes on that issue: {latest['notes']}")
    for w in v.get("warnings", []):
        out.append(f"- Warning: {w}")
    out.append(f"- Source: FactSet Earnings Insight of {latest['report_date']} ({latest['pdf']}), weekly figures as "
               "the weekly task extracted them; for personal analysis, not for redistribution.")
    return out


def render(v, depth=2, weeks=True, sectors=True, notes=True):
    """The markdown of a build() view, with its title at heading level `depth`."""
    h, sub = "#" * depth, "#" * (depth + 1)
    title = f"{h} S&P 500 earnings & valuation (FactSet Earnings Insight)"
    if v["status"] == "not_found":
        src = v["source"]
        if src.get("how") == "FACTSET_DIR":
            fix = (f"FACTSET_DIR points at a folder without {INDEX_FILE}: correct it, or remove it to use the default "
                   "folders")
        elif src.get("how"):
            fix = f"Give {src['how']} a folder holding {INDEX_FILE} and {SECTOR_FILE}"
        else:
            fix = (f"Set FACTSET_DIR (or pass {src.get('option') or '--dir'}) to a folder holding {INDEX_FILE} and "
                   f"{SECTOR_FILE}")
        return "\n".join([title, f"No FactSet tables found: {src['error']}. {fix}, or read the latest issue: "
                                 f"{v['pattern']}."])
    if v["status"] in ("empty", "unreadable"):
        src = v["source"]
        why = v.get("error") or "no dated issue in the table"
        where = src.get("dir") or " or ".join(src.get("looked") or []) or "n/a"
        hint = " Save the tables as UTF-8 CSV." if "UnicodeDecodeError" in why else ""
        return "\n".join([title, f"The FactSet tables in {where} could not be used: {why}.{hint}"])
    out = [title] + intro(v)
    out += [f"\n{sub} Valuation", compare_table(v, "valuation", "S&P 500")]
    lat = v["latest"]
    if None not in (lat.get("fwd_pe"), lat.get("fwd_pe_5y"), lat.get("fwd_pe_10y")):
        d5, d10 = lat["fwd_pe"] - lat["fwd_pe_5y"], lat["fwd_pe"] - lat["fwd_pe_10y"]
        word = lambda x: f"{abs(x):.1f} {'below' if x < 0 else 'above'}" if abs(x) >= 0.05 else "level with"
        out.append(f"\nForward 12-month P/E {fnum(lat['fwd_pe'])}: {word(d5)} its 5-year average "
                   f"({fnum(lat['fwd_pe_5y'])}) and {word(d10)} its 10-year average ({fnum(lat['fwd_pe_10y'])}).")
    r = v["range"]["fwd_pe"]
    if r and r["issues"] > 1:
        out.append(f"Forward P/E in the tables' {r['issues']} issues: from {fnum(r['low'])} ({r['low_date']}) to "
                   f"{fnum(r['high'])} ({r['high_date']}).")
    out += [f"\n{sub} Estimates at the current S&P 500 level"] + estimates_md(v)
    out += [f"\n{sub} Earnings", compare_table(v, "earnings", "S&P 500")]
    season = v["compare"]["season"][0]["period"] or "n/a"
    out += [f"\n{sub} Earnings season ({season})", compare_table(v, "season", "S&P 500")]
    note = season_note(v)
    if note:
        out.append(note)
    if weeks:
        n = len(v["trend"])
        out += [f"\n{sub} " + ("Trend (1 issue)" if n == 1 else f"Trend (last {n} issues, newest first)"),
                trend_table(v)]
    if sectors and v["sectors"]["rows"]:
        out += [f"\n{sub} Sectors in the {lat['report_date']} issue", sector_table(v),
                "FactSet's text names only some sectors each week (the highest and lowest growth and P/E): a sector "
                "missing here was not in the text" +
                (", and a blank change means the previous issue did not name it, or gave its growth for another "
                 "quarter. " if v["previous"] else ". ") +
                "Sector names are FactSet's (GICS), not FMP's."]
    if notes:
        out += [f"\n{sub} FactSet data notes"] + notes_md(v)
    return "\n".join(out)


# ============================================================ command line
def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="S&P 500 earnings and valuation from the FactSet Earnings Insight tables")
    ap.add_argument("--dir", default=None, help="folder holding index_history.csv and sector_history.csv")
    ap.add_argument("--weeks", type=int, default=8, help="issues in the trend table (default 8)")
    ap.add_argument("--price", type=float, default=None, help="S&P 500 level to use instead of FMP's")
    ap.add_argument("--price-date", default=None, help="the date of --price (YYYY-MM-DD)")
    ap.add_argument("--no-price", action="store_true", help="no API call: FactSet's close only")
    ap.add_argument("--json", default=None, help="also write the figures to this JSON file")
    ap.add_argument("--refresh", action="store_true", help="ignore the cache for the S&P 500 level")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if a.weeks < 1:
        ap.error("--weeks must be at least 1")
    if a.price is not None and not (math.isfinite(a.price) and a.price > 0):
        ap.error("--price must be a positive number")
    if a.price_date and not iso_day(a.price_date):
        ap.error("--price-date must be YYYY-MM-DD")
    if a.price is not None and a.no_price:
        ap.error("--price and --no-price exclude each other")
    if a.price_date and a.price is None:
        ap.error("--price-date needs --price")
    client, note = None, None
    if not a.no_price:
        from fmp_client import FMPClient, InvalidKey
        try:
            client = FMPClient(refresh=a.refresh)
        except InvalidKey as e:
            note = f"not fetched: {e}"
    v = collect(a.dir, client=client, weeks=a.weeks, price=a.price, price_date=a.price_date, no_price=a.no_price)
    if v.get("status") == "ok" and note and not v.get("level"):
        v["level_note"] = note
    print(render(v, depth=1))
    if client is not None:
        print(f"\n(API calls: {client.stats['network_calls']} network, {client.stats['cache_hits']} from cache.)",
              file=sys.stderr)
    code = 0 if v.get("status") == "ok" else 1
    if a.json:
        try:
            Path(a.json).write_text(json.dumps(v, indent=2, default=str), encoding="utf-8")
            print(f"(JSON written to {a.json})", file=sys.stderr)
        except OSError as e:
            print(f"Cannot write {a.json}: {e}", file=sys.stderr)
            code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())

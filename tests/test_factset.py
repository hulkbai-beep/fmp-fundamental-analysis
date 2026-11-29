"""
Offline tests of scripts/factset.py (the FactSet Earnings Insight tables), its section in macro.py and the page's
/api/factset answer. The tables here are made up (written to a temporary folder by each test), so the tests never
read FactSet's own figures or the project's shared folder. No API key needed:

    python -m unittest discover -s tests
"""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "ui"))

import factset as FS  # noqa: E402
import fake_fmp  # noqa: E402
import fmp_client  # noqa: E402
import macro as M  # noqa: E402
from fmp_client import FMPError, InvalidKey, RestrictedEndpoint  # noqa: E402

HEADER = ["report_date", "headline_q", "growth_type", "eps_growth", "rev_growth", "net_margin", "scorecard_q",
          "reported", "beat_eps_pct", "beat_rev_pct", "guidance_q", "guidance_neg", "guidance_pos", "q_next",
          "q_next_eps_growth", "cy", "cy_eps_growth", "cy_next_eps_growth", "fwd_pe", "fwd_pe_5y", "fwd_pe_10y",
          "ttm_pe", "target", "close", "buy_pct", "hold_pct", "sell_pct", "extraction", "notes"]
BASE = {"headline_q": "Q3 2025", "growth_type": "blended", "eps_growth": "10.0", "rev_growth": "5.0",
        "net_margin": "12.0", "scorecard_q": "Q3 2025", "reported": "90%", "beat_eps_pct": "75",
        "beat_rev_pct": "60", "guidance_q": "Q4 2025", "guidance_neg": "30", "guidance_pos": "20",
        "q_next": "Q4 2025", "q_next_eps_growth": "8.0", "cy": "CY 2025", "cy_eps_growth": "9.0",
        "cy_next_eps_growth": "12.0", "fwd_pe": "20.0", "fwd_pe_5y": "19.0", "fwd_pe_10y": "18.0",
        "ttm_pe": "24.0", "target": "6000.00", "close": "5000.00", "buy_pct": "55.0", "hold_pct": "40.0",
        "sell_pct": "5.0", "extraction": "verbatim", "notes": ""}
# Fridays, with no issue on 2025-10-24
ISSUES = [dict(BASE, report_date=d, close=c, fwd_pe=p, eps_growth=g)
          for d, c, p, g in (("2025-10-03", "4800.00", "19.5", "7.0"), ("2025-10-10", "4850.00", "19.6", "7.5"),
                             ("2025-10-17", "4900.00", "19.8", "8.0"), ("2025-10-31", "5050.00", "20.2", "9.0"),
                             ("2025-11-07", "5100.00", "20.4", "9.5"), ("2025-11-14", "5000.00", "20.0", "10.0"))]
ISSUES[-2].update(reported="85%", guidance_neg="28", guidance_pos="19")
SECTORS = [("2025-11-14", "Q3 2025", "Energy", "eps_growth", "50.0"),
           ("2025-11-14", "Q3 2025", "Information Technology", "eps_growth", "30.0"),
           ("2025-11-14", "", "Information Technology", "fwd_pe", "28.0"),
           ("2025-11-14", "", "Financials", "fwd_pe", "15.0"),
           ("2025-11-07", "Q3 2025", "Energy", "eps_growth", "45.0"),
           ("2025-11-07", "Q2 2025", "Information Technology", "eps_growth", "25.0"),
           ("2025-11-07", "", "Information Technology", "fwd_pe", "29.0")]
TODAY = dt.date(2025, 11, 22)
# FMP's daily closes of ^GSPC: the 5000.00 that the 2025-11-14 issue used is the close of Thursday 2025-11-13
CLOSES = [("2025-11-04", 5090.0), ("2025-11-05", 5110.0), ("2025-11-06", 5100.0), ("2025-11-07", 5120.0),
          ("2025-11-10", 5080.0), ("2025-11-11", 5060.0), ("2025-11-12", 5050.0), ("2025-11-13", 5000.0),
          ("2025-11-14", 5040.0), ("2025-11-17", 5200.0), ("2025-11-18", 5300.0), ("2025-11-19", 5350.0),
          ("2025-11-20", 5420.0), ("2025-11-21", 5480.0)]
QUOTE_TS = int(dt.datetime(2025, 11, 21, 21, 0, tzinfo=dt.timezone.utc).timestamp())   # 16:00 in New York (EST)
JUDGEMENT = re.compile(r"\b(?:targets?|buy|hold|sell|ratings?|undervalued|overvalued|cheap|expensive)\b", re.I)


def write_tables(folder, issues=ISSUES, sectors=SECTORS):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / FS.INDEX_FILE, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER)
        w.writeheader()
        w.writerows(issues)
    if sectors is not None:
        with open(folder / FS.SECTOR_FILE, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["report_date", "quarter", "sector", "metric", "value", "extraction"])
            w.writerows([*r, "verbatim"] for r in sectors)
    return folder


class IndexClient(fake_fmp.FakeClient):
    """FakeClient that also knows the S&P 500 (^GSPC): its quote and daily closes. log: the endpoints it fetched."""
    quote = [{"symbol": "^GSPC", "price": 5500.0, "timestamp": QUOTE_TS}]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.log = []

    def _fetch(self, endpoint, params):
        if params.get("symbol") != FS.INDEX:
            return super()._fetch(endpoint, params)
        self._count("network_calls")
        self.log.append(endpoint)
        if endpoint == "quote" and self.quote is not None:
            return self.quote
        if endpoint == "historical-price-eod/light":
            return [{"date": d, "price": p} for d, p in CLOSES if params["from"] <= d <= params["to"]]
        raise RestrictedEndpoint(f"{endpoint}: not included in your plan (offline test data)")


class NoQuote(IndexClient):
    quote = None


class RejectedKey(IndexClient):
    """A key that is set but that FMP rejects."""
    def _fetch(self, endpoint, params):
        raise InvalidKey("key rejected on quote: Invalid API KEY")


class QuoteDown(IndexClient):
    """The quote fails with an HTTP error and there are no closes."""
    def _fetch(self, endpoint, params):
        if endpoint == "quote":
            raise FMPError("HTTP 503 on quote")
        return []


def keys_of(obj):
    """Every dict key anywhere in obj."""
    if isinstance(obj, dict):
        return set(obj) | set().union(*(keys_of(v) for v in obj.values()))
    if isinstance(obj, list):
        return set().union(*(keys_of(v) for v in obj)) if obj else set()
    return set()


class Tables(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_folder_with_the_newest_issue_wins(self):
        old, new, none = (write_tables(self.dir / "a", ISSUES[:-1]), write_tables(self.dir / "b"), self.dir / "c")
        src = FS.find_tables(env={}, candidates=[(old, "A"), (new, "B"), (none, "C")])
        self.assertEqual(src["dir"], new)
        self.assertIn(f"also {old} (latest 2025-11-07)", src["how"])
        self.assertEqual(src["looked"], [str(old), str(new), str(none)])
        tie = write_tables(self.dir / "d")
        self.assertEqual(FS.find_tables(env={}, candidates=[(tie, "D"), (new, "B")])["dir"], tie)  # the first listed

    def test_an_explicit_folder_is_the_only_one_tried(self):
        good = write_tables(self.dir / "good")
        missing = self.dir / "missing"
        src = FS.find_tables(env={"FACTSET_DIR": str(good)}, candidates=[])
        self.assertEqual((src["dir"], src["how"]), (good, "FACTSET_DIR"))
        src = FS.find_tables(str(missing), env={"FACTSET_DIR": str(good)}, candidates=[(good, "G")])
        self.assertIsNone(src["dir"])
        self.assertEqual(src["looked"], [str(missing)])
        self.assertIn("(--dir)", src["error"])

    def test_nothing_found_says_where_it_looked(self):
        src = FS.find_tables(env={}, candidates=[(self.dir / "x", "X"), (self.dir / "y", "Y")])
        self.assertIsNone(src["dir"])
        self.assertEqual(src["error"], f"no {FS.INDEX_FILE} with a dated issue in {self.dir / 'x'} or {self.dir / 'y'}")
        v = FS.collect(str(self.dir / "x"))
        self.assertEqual(v["status"], "not_found")
        text = FS.render(v)
        for part in ("No FactSet tables found", "Give --dir a folder holding", "EarningsInsight_MMDDYY.pdf"):
            self.assertIn(part, text)
        with mock.patch.dict(os.environ, {"FACTSET_DIR": str(self.dir / "x")}):
            text = FS.render(FS.collect())
        self.assertIn("FACTSET_DIR points at a folder without index_history.csv: correct it, or remove it", text)
        env = {k: v for k, v in os.environ.items() if k != "FACTSET_DIR"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(FS, "PROJECT_DIR", self.dir / "x"), \
                mock.patch.object(FS, "SKILL_DIR", self.dir / "y"):
            text = FS.render(FS.prepare(option="--factset-dir")[2])
        self.assertIn("Set FACTSET_DIR (or pass --factset-dir)", text)

    def test_a_table_that_cannot_be_decoded(self):
        bad, old = self.dir / "bad", write_tables(self.dir / "old", ISSUES[:-1])
        write_tables(bad)
        raw = (bad / FS.INDEX_FILE).read_bytes().replace(b"verbatim", b"verbatim \x96 saved by Excel", 1)
        (bad / FS.INDEX_FILE).write_bytes(raw)
        src = FS.find_tables(env={}, candidates=[(bad, "B"), (old, "O")])
        self.assertEqual(src["dir"], old)
        self.assertEqual(len(src["skipped"]), 1)
        self.assertIn("UnicodeDecodeError", src["skipped"][0])
        data = FS.load(old)
        v = FS.build(data, TODAY, source=src)
        self.assertIn("could not read " + str(bad / FS.INDEX_FILE), " ".join(v["warnings"]))
        v = FS.collect(str(bad), no_price=True)                 # named explicitly: says why it cannot be used
        self.assertEqual(v["status"], "unreadable")
        self.assertIn("could not be used", FS.render(v))

    def test_load_skips_bad_rows_and_keeps_the_later_duplicate(self):
        rows = ISSUES + [dict(BASE, report_date="not a date"), dict(ISSUES[-1], fwd_pe="20.1", net_margin="NOT FOUND")]
        write_tables(self.dir, rows, SECTORS + [("2025-11-14", "Q3 2025", "Energy", "eps_growth", "")])
        data = FS.load(self.dir)
        self.assertEqual([i["report_date"] for i in data["issues"]], [i["report_date"] for i in ISSUES])
        self.assertEqual(data["issues"][-1]["fwd_pe"], 20.1)
        self.assertIsNone(data["issues"][-1]["net_margin"])
        self.assertEqual(len(data["sectors"]), len(SECTORS))
        self.assertEqual(len(data["warnings"]), 3, data["warnings"])
        self.assertEqual(data["issues"][-1]["reported"], {"text": "90%", "pct": 90.0, "count": None})
        self.assertEqual(FS.reported_of("2 cos"), {"text": "2 cos", "pct": None, "count": 2})

    def test_a_folder_without_the_sector_table(self):
        write_tables(self.dir, sectors=None)
        v = FS.collect(str(self.dir), today=TODAY, no_price=True)
        self.assertEqual(v["status"], "ok")
        self.assertEqual(v["sectors"]["rows"], [])
        self.assertIn(f"no {FS.SECTOR_FILE}", " ".join(v["warnings"]))

    def test_a_sector_table_that_cannot_be_decoded(self):
        write_tables(self.dir)
        raw = (self.dir / FS.SECTOR_FILE).read_bytes().replace(b"Energy", b"Energy \x96", 1)
        (self.dir / FS.SECTOR_FILE).write_bytes(raw)
        v = FS.collect(str(self.dir), today=TODAY, no_price=True)
        self.assertEqual(v["status"], "ok")                      # the index rows are still shown
        self.assertEqual(len(v["trend"]), len(ISSUES))
        self.assertEqual(v["sectors"]["rows"], [])
        warn = " ".join(v["warnings"])
        self.assertIn(f"could not read {FS.SECTOR_FILE} (UnicodeDecodeError", warn)
        self.assertIn("save it as UTF-8 CSV", warn)

    def test_unreadable_default_folders_are_not_reported_missing(self):
        bad = write_tables(self.dir / "bad")
        (bad / FS.INDEX_FILE).write_bytes((bad / FS.INDEX_FILE).read_bytes().replace(b"verbatim", b"\x96", 1))
        env = {k: v for k, v in os.environ.items() if k != "FACTSET_DIR"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(FS, "PROJECT_DIR", bad), \
                mock.patch.object(FS, "SKILL_DIR", self.dir / "none"):
            v = FS.prepare()[2]
        self.assertEqual(v["status"], "unreadable")
        self.assertIn("could not read " + str(bad / FS.INDEX_FILE), v["error"])
        text = FS.render(v)
        self.assertIn(f"The FactSet tables in {bad} or {self.dir / 'none'} could not be used", text)
        self.assertIn("Save the tables as UTF-8 CSV.", text)
        self.assertNotIn("No FactSet tables found", text)

    def test_a_single_issue(self):
        write_tables(self.dir, ISSUES[-1:], [r for r in SECTORS if r[0] == "2025-11-14"])
        v = FS.collect(str(self.dir), today=TODAY, no_price=True)
        text = FS.render(v)
        self.assertIn("| Sector (GICS) | Q3 2025 EPS growth | Forward P/E |", text)
        self.assertIn("a sector missing here was not in the text. Sector names", text)
        self.assertNotIn("blank change", text)
        self.assertIn("### Trend (1 issue)", text)
        self.assertIn("1 issue, of 2025-11-14.", text)

    def test_an_early_season_count(self):
        rows = [dict(i) for i in ISSUES]
        rows[-1]["reported"] = "1 co"
        v = FS.collect(str(write_tables(self.dir, rows)), today=TODAY, no_price=True)
        self.assertIn("Only 1 company had reported for Q3 2025: the beat rates rest on a small sample.", FS.render(v))
        self.assertEqual(FS.reported_words({"count": 2, "pct": None}), "2 companies")
        self.assertEqual(FS.reported_words({"count": None, "pct": 12.0}), "12% of the S&P 500")

    def test_a_table_without_a_dated_issue(self):
        write_tables(self.dir, [dict(BASE, report_date="")])
        self.assertIsNone(FS.find_tables(env={}, candidates=[(self.dir, "D")])["dir"])
        v = FS.collect(str(self.dir), no_price=True)
        self.assertEqual(v["status"], "empty")
        self.assertIn("could not be used: no dated issue in the table", FS.render(v))


class Estimates(unittest.TestCase):
    def test_the_calendar_years_blend_into_the_next_12_months(self):
        issue = FS.load(write_tables(tempfile.mkdtemp()))["issues"][-1]
        e = FS.estimates(issue, dt.date(2025, 11, 13), {"value": 5500.0})
        self.assertEqual(e["status"], "ok")
        w = 48 / 365   # 2025-11-13 to 2025-12-31
        self.assertAlmostEqual(e["weight"], w)
        self.assertEqual((e["days_left"], e["year_days"]), (48, 365))
        ntm, (cy1, cy2) = e["ntm"], e["cy"]
        self.assertAlmostEqual(ntm["eps"], 250.0)              # 5000 / 20
        self.assertAlmostEqual(cy1["eps"], 250.0 / (w + (1 - w) * 1.12))
        self.assertAlmostEqual(cy2["eps"], cy1["eps"] * 1.12)
        self.assertAlmostEqual(w * cy1["eps"] + (1 - w) * cy2["eps"], ntm["eps"])
        self.assertEqual((cy1["label"], cy2["label"]), ("CY 2025", "CY 2026"))
        self.assertEqual((cy1["growth"], cy2["growth"]), (9.0, 12.0))
        self.assertAlmostEqual(ntm["pe_factset_close"], 20.0)
        self.assertAlmostEqual(ntm["pe_now"], 22.0)            # 5500 / 250
        self.assertAlmostEqual(cy2["pe_now"], 5500.0 / cy2["eps"])
        self.assertTrue(0 < e["spread"] < 0.02, e["spread"])

    def test_no_estimates_without_their_inputs(self):
        issue = FS.load(write_tables(tempfile.mkdtemp()))["issues"][-1]
        self.assertEqual(FS.estimates(dict(issue, close=None), dt.date(2025, 11, 13)),
                         {"status": "missing", "missing": ["close"]})
        self.assertEqual(FS.estimates(dict(issue, fwd_pe=0.0), dt.date(2025, 11, 13)), {"status": "invalid"})
        self.assertIsNone(FS.estimates(issue, dt.date(2025, 11, 13))["ntm"]["pe_now"])   # no level: no P/E now

    def test_the_next_12_months_without_the_calendar_years(self):
        issue = FS.load(write_tables(tempfile.mkdtemp()))["issues"][-1]
        e = FS.estimates(dict(issue, cy_next_eps_growth=None), dt.date(2025, 11, 13), {"value": 5500.0})
        self.assertEqual((e["status"], e["cy_status"], e["cy_missing"], e["cy"]),
                         ("ok", "missing", ["cy_next_eps_growth"], []))
        self.assertAlmostEqual(e["ntm"]["pe_now"], 22.0)
        # an issue of early January still giving growth for the year just ended
        e = FS.estimates(issue, dt.date(2026, 1, 8), {"value": 5500.0})
        self.assertEqual((e["cy_status"], e["asof_year"], e["cy_year"]), ("window", 2026, 2025))
        self.assertAlmostEqual(e["ntm"]["eps"], 250.0)
        rows = [dict(i) for i in ISSUES]
        rows[-1]["cy_next_eps_growth"] = ""
        v = FS.collect(str(write_tables(tempfile.mkdtemp(), rows)), today=TODAY, price=5500.0)
        text = FS.render(v)
        self.assertIn("| Next 12 months | 250.0 |  | 20.0 (FactSet) | 22.0 |", text)
        self.assertIn("No calendar-year estimates: the issue lacks next year's EPS growth.", text)
        rows[-1]["cy"] = ""
        text = FS.render(FS.collect(str(write_tables(tempfile.mkdtemp(), rows)), today=TODAY, price=5500.0))
        self.assertIn("the issue lacks next year's EPS growth and the calendar year its growth is for.", text)

    def test_the_close_date_comes_from_fmp_or_is_the_day_before(self):
        issue = {"report_date": "2025-11-14", "close": 5000.0}
        self.assertEqual(FS.close_date(CLOSES, issue), "2025-11-13")
        self.assertIsNone(FS.close_date(CLOSES, dict(issue, close=4999.0)))
        self.assertIsNone(FS.close_date([("2025-10-30", 5000.0)], issue))       # more than 7 days before
        self.assertEqual(FS.previous_weekday(dt.date(2025, 11, 17)), dt.date(2025, 11, 14))  # Monday -> Friday

    def test_new_york_time_follows_daylight_saving(self):
        ts = lambda *a: dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp()
        self.assertEqual(FS.us_eastern(ts(2025, 11, 21, 21, 0)), dt.datetime(2025, 11, 21, 16, 0))
        self.assertEqual(FS.us_eastern(ts(2025, 7, 1, 20, 0)), dt.datetime(2025, 7, 1, 16, 0))
        self.assertEqual(FS.us_eastern(ts(2025, 11, 2, 5, 59)), dt.datetime(2025, 11, 2, 1, 59))   # still EDT
        self.assertEqual(FS.us_eastern(ts(2025, 11, 2, 6, 0)), dt.datetime(2025, 11, 2, 1, 0))     # EST

    def test_the_level_is_the_quote_else_the_last_close(self):
        q = {"fs_quote": [{"price": 5500.0, "timestamp": QUOTE_TS * 1000}], "fs_closes": CLOSES}   # milliseconds
        self.assertEqual(FS.level_of(q), {"value": 5500.0, "date": "2025-11-21", "time": "2025-11-21 16:00",
                                          "source": "quote"})
        self.assertEqual(FS.level_of({"fs_quote": None, "fs_closes": CLOSES}),
                         {"value": 5480.0, "date": "2025-11-21", "time": None, "source": "close"})
        self.assertIsNone(FS.level_of({"fs_quote": [{"price": 0}], "fs_closes": []}))


class View(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = write_tables(cls.tmp.name)
        cls.client = IndexClient()
        cls.v = FS.collect(str(cls.dir), today=TODAY, client=cls.client)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_two_api_calls_for_the_level(self):
        self.assertEqual(sorted(self.client.log), ["historical-price-eod/light", "quote"])
        self.assertEqual(self.client.stats["network_calls"], 2)

    def test_the_view(self):
        v = self.v
        self.assertEqual(v["status"], "ok")
        self.assertEqual((v["latest"]["report_date"], v["previous"]["report_date"]), ("2025-11-14", "2025-11-07"))
        self.assertEqual((v["close_date"], v["asof"], v["asof_confirmed"]), ("2025-11-13", "2025-11-13", True))
        self.assertEqual((v["age_days"], v["stale"]), (8, False))
        self.assertEqual(v["level"]["source"], "quote")
        self.assertAlmostEqual(v["level"]["change"], 0.1)        # 5500 / 5000 - 1
        self.assertAlmostEqual(v["estimates"]["ntm"]["pe_now"], 22.0)
        self.assertEqual(v["gaps"], [["2025-10-17", "2025-10-31"]])
        self.assertEqual([i["report_date"] for i in v["trend"]][:2], ["2025-11-14", "2025-11-07"])
        self.assertEqual(len(v["history"]), len(ISSUES))
        self.assertEqual(v["range"]["fwd_pe"], {"low": 19.5, "low_date": "2025-10-03", "high": 20.4,
                                                "high_date": "2025-11-07", "issues": 6})
        self.assertTrue(v["latest"]["pdf"].endswith("/EarningsInsight_111425.pdf"))
        self.assertEqual(v["source"]["issues"], len(ISSUES))
        json.dumps(v)   # the page's answer

    def test_an_old_issue_is_stale(self):
        v = FS.collect(str(self.dir), today=TODAY + dt.timedelta(days=2), no_price=True)
        self.assertEqual((v["age_days"], v["stale"]), (10, True))
        self.assertIn("10 days old", FS.render(v))

    def test_the_change_from_the_previous_issue(self):
        rows = {r["key"]: r for g in self.v["compare"].values() for r in g}
        self.assertAlmostEqual(rows["fwd_pe"]["change"], -0.4)
        self.assertAlmostEqual(rows["close"]["change"], 5000 / 5100 - 1)
        self.assertAlmostEqual(rows["eps_growth"]["change"], 0.5)
        self.assertEqual(rows["eps_growth"]["label"], "Q3 2025 EPS growth (blended)")
        self.assertEqual(rows["cy_next_eps_growth"]["label"], "CY 2026 EPS growth")
        self.assertAlmostEqual(rows["reported"]["change"], 5.0)
        self.assertEqual(rows["guidance"]["change"], [2.0, 1.0])
        self.assertEqual(list(self.v["compare"]), ["valuation", "earnings", "season"])

    def test_a_new_quarter_has_no_change(self):
        issues = [dict(ISSUES[-2], headline_q="Q2 2025", reported="3 cos"), ISSUES[-1]]
        v = FS.collect(str(write_tables(Path(self.tmp.name) / "q", issues)), today=TODAY, no_price=True)
        rows = {r["key"]: r for g in v["compare"].values() for r in g}
        self.assertIsNone(rows["eps_growth"]["change"])
        self.assertEqual(rows["eps_growth"]["prev_period"], "Q2 2025")
        self.assertIsNone(rows["reported"]["change"])            # a count against a share
        self.assertIsNone(rows["fwd_pe"]["prev_period"])

    def test_the_sectors_the_text_named(self):
        s = self.v["sectors"]
        self.assertEqual(s["quarter"], "Q3 2025")
        self.assertEqual([r["sector"] for r in s["rows"]], ["Energy", "Information Technology", "Financials"])
        energy, tech, fin = s["rows"]
        self.assertAlmostEqual(energy["eps_growth_change"], 5.0)
        self.assertIsNone(tech["eps_growth_prev"])               # the previous issue's growth was for Q2
        self.assertAlmostEqual(tech["fwd_pe_change"], -1.0)
        self.assertIsNone(fin["fwd_pe_prev"])

    def test_no_analyst_target_or_ratings(self):
        self.assertEqual(keys_of(self.v) & set(FS.NOT_SHOWN), set())
        self.assertNotIn("6000", json.dumps(self.v))
        self.assertEqual(JUDGEMENT.findall(FS.render(self.v)), [])

    def test_the_report_labels_the_estimates(self):
        text = FS.render(self.v)
        for part in ("## S&P 500 earnings & valuation (FactSet Earnings Insight)", "### Valuation",
                     "### Estimates at the current S&P 500 level", "### Earnings", "### Earnings season (Q3 2025)",
                     "### Trend (last 6 issues, newest first)", "### Sectors in the 2025-11-14 issue",
                     "### FactSet data notes", "EPS (USD, estimate)",
                     "estimates worked out from FactSet's figures, not published by FactSet",
                     "S&P 500 now: 5,500.00 (FMP quote, 2025-11-21 16:00 New York time), +10.0% from FactSet's close",
                     "FactSet's figures use the S&P 500 close of 5,000.00 on 2025-11-13",
                     "no issue between 2025-10-17 and 2025-10-31", "not for redistribution"):
            self.assertIn(part, text)
        short = FS.render(self.v, depth=3, weeks=False, sectors=False, notes=False)
        self.assertTrue(short.startswith("### S&P 500"))
        self.assertNotIn("Trend", short)

    def test_without_the_quote_the_last_close(self):
        client = NoQuote()
        v = FS.collect(str(self.dir), today=TODAY, client=client)
        self.assertEqual((v["level"]["source"], v["level"]["value"]), ("close", 5480.0))
        self.assertIn("FMP close of 2025-11-21", FS.render(v))

    def test_a_level_without_factset_close(self):
        rows = [dict(i) for i in ISSUES]
        rows[-1]["close"] = "NOT FOUND"
        v = FS.collect(str(write_tables(Path(self.tmp.name) / "noclose", rows)), today=TODAY, price=5500.0)
        self.assertNotIn("change", v["level"])
        self.assertEqual(v["estimates"]["status"], "missing")
        text = FS.render(v)
        self.assertIn("S&P 500 now: 5,500.00 (given on the command line).", text)
        self.assertIn("No estimates: the issue lacks close.", text)

    def test_a_close_that_matches_no_fmp_close(self):
        rows = [dict(i) for i in ISSUES]
        rows[-1]["close"] = "5000.50"
        v = FS.collect(str(write_tables(Path(self.tmp.name) / "slip", rows)), today=TODAY, client=IndexClient())
        self.assertEqual((v["close_check"], v["asof_confirmed"], v["asof"]), ("no_match", False, "2025-11-13"))
        self.assertIn("matches none of FMP's S&P 500 closes in the week before the issue", FS.render(v))

    def test_the_previous_growth_type(self):
        rows = [dict(i) for i in ISSUES]
        rows[-2]["growth_type"] = "estimated"
        v = FS.collect(str(write_tables(Path(self.tmp.name) / "gt", rows)), today=TODAY, no_price=True)
        row = v["compare"]["earnings"][0]
        self.assertEqual((row["prev_note"], row["prev_period"]), ("estimated", None))
        self.assertIn("| Q3 2025 EPS growth (blended) | 10.0% | 9.5% (estimated) | +0.5pt |", FS.render(v))

    def test_sectors_of_several_quarters(self):
        sectors = SECTORS + [("2025-11-14", "Q4 2025", "Utilities", "eps_growth", "80.0")]
        v = FS.collect(str(write_tables(Path(self.tmp.name) / "sq", sectors=sectors)), today=TODAY, no_price=True)
        s = v["sectors"]
        self.assertEqual((s["quarter"], s["quarters"]), (None, ["Q3 2025", "Q4 2025"]))
        self.assertEqual([r["sector"] for r in s["rows"]], ["Energy", "Information Technology", "Utilities", "Financials"])
        text = FS.render(v)
        self.assertIn("| Utilities | Q4 2025 80.0% |", text)
        self.assertIn("EPS growth (quarter)", text)

    def test_a_rejected_key_still_shows_the_tables(self):
        v = FS.collect(str(self.dir), today=TODAY, client=RejectedKey())
        self.assertEqual(v["status"], "ok")
        self.assertIsNone(v["level"])
        self.assertEqual(v["level_note"], "not fetched: key rejected on quote: Invalid API KEY")

    def test_why_the_quote_is_missing(self):
        v = FS.collect(str(self.dir), today=TODAY, client=QuoteDown())
        self.assertIsNone(v["level"])
        self.assertEqual(v["level_note"], "unavailable from FMP (^GSPC quote: HTTP 503 on quote)")

    def test_a_level_given_by_hand(self):
        client = IndexClient()
        v = FS.collect(str(self.dir), today=TODAY, client=client, price=5600.0, price_date="2025-11-21")
        self.assertEqual(client.log, ["historical-price-eod/light"])   # the closes still date FactSet's close
        self.assertEqual(v["level"], {"value": 5600.0, "date": "2025-11-21", "time": None, "source": "given",
                                      "change": 5600.0 / 5000.0 - 1})
        self.assertTrue(v["asof_confirmed"])

    def test_without_a_level(self):
        v = FS.collect(str(self.dir), today=TODAY, no_price=True)
        self.assertIsNone(v["level"])
        self.assertEqual(v["level_note"], "not fetched (--no-price)")
        self.assertEqual((v["asof"], v["asof_confirmed"]), ("2025-11-13", False))   # the weekday before the issue
        self.assertEqual(v["estimates"]["status"], "ok")
        text = FS.render(v)
        self.assertIn("S&P 500 now: not fetched (--no-price)", text)
        self.assertIn("could not be checked against FMP's closes", text)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = write_tables(Path(self.tmp.name) / "fs")

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, argv, client=IndexClient):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(fmp_client, "FMPClient", client), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            try:
                code = FS.main(argv)
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_the_report_and_the_json(self):
        path = Path(self.tmp.name) / "fs.json"
        code, out, err = self.run_main(["--dir", str(self.dir), "--weeks", "3", "--json", str(path)])
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("# S&P 500 earnings & valuation"))
        self.assertIn("Trend (last 3 issues", out)
        self.assertIn("(API calls: 2 network, 0 from cache.)", err)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["status"], "ok")

    def test_no_tables_exit_1(self):
        code, out, _ = self.run_main(["--dir", self.tmp.name, "--no-price"])
        self.assertEqual(code, 1)
        self.assertIn("No FactSet tables found", out)

    def test_no_key_still_shows_the_tables(self):
        def no_key(*a, **kw):
            raise InvalidKey("FMP_API_KEY is not set")
        code, out, _ = self.run_main(["--dir", str(self.dir)], client=no_key)
        self.assertEqual(code, 0)
        self.assertIn("S&P 500 now: not fetched: FMP_API_KEY is not set", out)

    def test_options_the_parser_refuses(self):
        for argv in (["--weeks", "0"], ["--price", "-1"], ["--price", "nan"], ["--price-date", "21/11/2025"],
                     ["--price", "5000", "--no-price"], ["--price-date", "2025-11-21"]):
            self.assertEqual(self.run_main(["--dir", str(self.dir), *argv])[0], 2, argv)


class Macro(unittest.TestCase):
    def run_main(self, argv):
        out = io.StringIO()
        with mock.patch.object(M, "FMPClient", IndexClient), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()):
            code = M.main(argv)
        return code, out.getvalue()

    def test_the_section_comes_before_the_data_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_tables(tmp)
            path = Path(tmp) / "m.json"
            code, out = self.run_main(["--factset-dir", tmp, "--sectors", "--json", str(path)])
            self.assertEqual(code, 0)
            order = [out.index(h) for h in ("# Rates & macro backdrop", "### Sectors (FMP aggregates",
                                            "### S&P 500 earnings & valuation", "### Data notes")]
            self.assertEqual(order, sorted(order))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["factset"]["status"], "ok")
            code, out = self.run_main(["--factset-dir", tmp, "--no-factset"])
            self.assertNotIn("S&P 500 earnings", out)
            code, out = self.run_main(["--factset-dir", str(Path(tmp) / "none")])
            self.assertIn("Give --factset-dir a folder holding", out)

    def test_the_dashboard_has_the_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_tables(tmp)
            now = dt.datetime(2025, 11, 22, 15, 0)
            client = IndexClient()
            with contextlib.redirect_stderr(io.StringIO()):
                m = M.build_dashboard(client, TODAY, now, factset_dir=tmp)
            self.assertEqual(m["factset"]["status"], "ok")
            self.assertEqual(m["factset"]["level"]["value"], 5500.0)
            self.assertEqual(sorted(client.log), ["historical-price-eod/light", "quote"])
            client = IndexClient()
            with contextlib.redirect_stderr(io.StringIO()):
                m = M.build_dashboard(client, TODAY, now, factset=False)
            self.assertNotIn("factset", m)
            self.assertEqual(client.log, [])
            with contextlib.redirect_stderr(io.StringIO()):
                m = M.build_dashboard(IndexClient(), TODAY, now, factset_dir=str(Path(tmp) / "none"))
            self.assertEqual(m["factset"]["status"], "not_found")


class Page(unittest.TestCase):
    def test_the_server_answers_api_factset(self):
        import server
        with tempfile.TemporaryDirectory() as tmp:
            write_tables(tmp)
            with mock.patch.dict(os.environ, {"FACTSET_DIR": tmp}), mock.patch.object(server, "FMPClient", IndexClient):
                code, body = server.run_factset({})
            self.assertEqual(code, 200)
            v = body["factset"]
            self.assertEqual((v["status"], v["source"]["how"]), ("ok", "FACTSET_DIR"))
            self.assertEqual(v["level"]["value"], 5500.0)
            self.assertEqual(v["levels"]["status"], "ok")          # the S&P 500 levels: the page only
            self.assertEqual(v["levels"]["level"], 5500.0)
            json.dumps(body)

            def no_key(*a, **kw):
                raise InvalidKey("FMP_API_KEY is not set")
            with mock.patch.dict(os.environ, {"FACTSET_DIR": tmp}), mock.patch.object(server, "FMPClient", no_key):
                code, body = server.run_factset({})
            self.assertEqual((code, body["factset"]["level"]), (200, None))
            self.assertEqual(body["factset"]["level_note"], "not fetched: FMP_API_KEY is not set")
            with mock.patch.dict(os.environ, {"FACTSET_DIR": tmp}), mock.patch.object(server, "FMPClient", RejectedKey):
                code, body = server.run_factset({})
            self.assertEqual((code, body["factset"]["status"]), (200, "ok"))
            self.assertEqual(body["factset"]["level_note"], "not fetched: key rejected on quote: Invalid API KEY")
            with mock.patch.dict(os.environ, {"FACTSET_DIR": str(Path(tmp) / "none")}), \
                    mock.patch.object(server, "FMPClient", IndexClient):
                code, body = server.run_factset({})
            self.assertEqual((code, body["factset"]["status"], body["factset"]["source"]["how"]),
                             (200, "not_found", "FACTSET_DIR"))
            self.assertNotIn("levels", body["factset"])


if __name__ == "__main__":
    unittest.main()

"""
Offline tests of scripts/filings.py: the links to a company's SEC filings, and the reader of the notes of its 10-K,
10-Q or 20-F. No API key needed:

    python -m unittest discover -s tests

The filing below is a small one in the shape FMP gives them (financial-reports-json): a list of one-key rows for each
page, with the columns' dates in the first or the second row.
"""
from __future__ import annotations

import contextlib
import copy
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import filings as L  # noqa: E402
from fmp_client import FMPError, InvalidKey  # noqa: E402

EDGAR = "https://www.sec.gov/Archives/edgar/data/99"


def filed(day, form, name="x.htm", number=1):
    """A row of FMP's list of filings: link is the index page, finalLink the main document."""
    folder = f"{EDGAR}/{day.replace('-', '')}{number}"
    return {"symbol": "X", "cik": "0000000099", "filingDate": f"{day} 00:00:00", "acceptedDate": f"{day} 16:05:00",
            "formType": form, "link": f"{folder}/index.htm", "finalLink": f"{folder}/{name}"}


class Links(unittest.TestCase):
    YEAR = [filed("2024-02-01", "10-K", "x-20231231.htm"), filed("2024-04-25", "8-K", "ex991.htm"),
            filed("2024-04-26", "10-Q", "x-20240331.htm"), filed("2024-05-02", "4", "form4.xml"),
            filed("2024-05-10", "8-K", "vote.htm")]

    def links(self, rows, reported="2024-04-25", cik="0000000099"):
        out = L.filing_links(rows, reported, cik)
        return {k: v and (v["form"], v["date"], v["url"].rsplit("/", 1)[-1]) for k, v in out.items() if k != "all"}

    def test_the_newest_of_each_kind(self):
        want = {"annual": ("10-K", "2024-02-01", "x-20231231.htm"),
                "quarterly": ("10-Q", "2024-04-26", "x-20240331.htm"),
                "results": ("8-K", "2024-04-25", "index.htm")}       # the index page lists the press release
        self.assertEqual(self.links(self.YEAR), want)
        self.assertEqual(self.links(self.YEAR[::-1]), want)
        self.assertEqual(L.filing_links(self.YEAR, "2024-04-25", "0000000099")["all"],
                         "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000000099&owner=exclude"
                         "&count=40")

    def test_a_quarterly_report_before_the_annual_one_is_old(self):
        rows = [filed("2023-10-26", "10-Q"), filed("2024-02-01", "10-K"), filed("2024-02-01", "8-K", "ex991.htm")]
        self.assertIsNone(self.links(rows, "2024-02-01")["quarterly"])
        self.assertIsNone(self.links([filed("2024-03-28", "20-F")], "2024-04-25")["quarterly"])     # files none
        self.assertEqual(self.links([filed("2024-03-28", "20-F")], "2024-04-25")["annual"][0], "20-F")

    def test_the_filing_with_the_results(self):
        def results(rows, reported="2024-04-25"):
            return self.links(rows, reported)["results"]
        # from the day before to three days after the report
        for day, found in (("2024-04-23", False), ("2024-04-24", True), ("2024-04-28", True), ("2024-04-29", False)):
            self.assertEqual(results([filed(day, "8-K")]) is not None, found, day)
        # a press release before a filing about something else on the same days
        two = [filed("2024-04-24", "8-K", "director.htm", 1), filed("2024-04-25", "8-K", "q1earnings.htm", 2)]
        self.assertEqual(results(two)[1], "2024-04-25")
        self.assertEqual(results([filed("2024-04-25", "6-K", "ex99-1.htm")])[0], "6-K")
        self.assertIsNone(results([filed("2024-04-25", "10-Q")]))
        self.assertIsNone(results(self.YEAR, None))
        # a 10-Q three months after them: FMP's calendar lacks a report, these are not the latest results
        later = [filed("2024-04-25", "8-K", "ex991.htm"), filed("2024-07-14", "10-Q")]
        self.assertIsNotNone(results(later))                                        # 80 days
        self.assertIsNone(results(later[:1] + [filed("2024-07-15", "10-Q")]))       # 81

    def test_only_links_to_the_sec(self):
        for url in ("http://www.sec.gov/x.htm", "https://www.sec.gov.example.com/x.htm", "javascript:alert(1)",
                    "https://www.sec.gov/x.htm) [y](https://example.com", 'https://www.sec.gov/"x', None):
            out = L.filing_links([dict(filed("2024-02-01", "10-K"), finalLink=url)], "2024-02-01", "99; x")
            self.assertEqual(out, {"annual": None, "quarterly": None, "results": None, "all": None}, url)

    def test_nothing_to_link(self):
        for rows in (None, [], ["x"], [{"formType": "10-K"}]):
            self.assertEqual(L.filing_links(rows), {"annual": None, "quarterly": None, "results": None, "all": None})


LONG = "Subscriptions run for a year. " + "The company sells access to its platform. " * 8 + \
    "Backlog was $12.5 billion on June 30, 2026. " + "More. " * 80
REPORT = [{
    "symbol": "X", "period": "Q2", "year": "2026",
    "COVER PAGE": [{"COVER PAGE - shares shares in Millions": ["6 Months Ended", ""]},
                   {"items": ["Jun. 30, 2026", "Jul. 15, 2026"]}, {"Document Type": ["10-Q", ""]},
                   {"Entity Common Stock, Shares Outstanding": ["", 5810]}],
    "BALANCE SHEETS": [{"BALANCE SHEETS - USD ($) $ in Millions": ["Jun. 30, 2026", "Dec. 31, 2025"]},
                       {"Current assets:": ["", ""]}, {"Cash and cash equivalents": [55911, 30708]},
                       {"Par value (in dollars per share)": [0.001, 0.001]}],
    "Revenues": [{"Revenues": ["6 Months Ended"]}, {"items": ["Jun. 30, 2026"]},
                 {"Revenue from Contract with Customer [Abstract]": [""]}, {"Revenues": [LONG]}],
    "Revenues (Tables)": [{"Revenues (Tables)": ["6 Months Ended"]}, {"items": ["Jun. 30, 2026"]},
                          {"Disaggregation of Revenue": [LONG]}],
    "Segments (Details)": [
        {"Segments (Details) - USD ($) $ in Millions": ["3 Months Ended", None, "6 Months Ended", None]},
        {"items": ["Jun. 30, 2026", None, "Jun. 30, 2026", "Jun. 30, 2025"]},
        {"Segment Reporting Information [Line Items]": ["", "", "", ""]},
        {"Revenues": [89000, "", 175000, 150500.5]},
        {"Cloud | Platform [Member]": ["", "", "", ""]},
        {"Revenues": [20000, "[1]", 38000, 25500]}, {"Operating income (loss)": [-1500, "", 2400, None]},
        {"Backlog": ["", "", "", ""]}, {"[1]": ["Includes  TPU systems.", "", "", ""]},
        {"items": ["Jun. 30, 2026"]}, {"Copy of the table": [1]}],
    "Empty": [], "Odd": "x"}]


class Notes(unittest.TestCase):
    def setUp(self):
        self.pages = L.read_pages(REPORT)

    def test_the_pages_of_a_filing(self):
        self.assertEqual([(p["number"], p["title"], p["text"], len(p["rows"])) for p in self.pages],
                         [(1, "COVER PAGE - shares shares in Millions", False, 2),
                          (2, "BALANCE SHEETS - USD ($) $ in Millions", False, 3), (3, "Revenues", True, 1),
                          (5, "Segments (Details) - USD ($) $ in Millions", False, 5)])     # 4 repeats the text of 3
        self.assertEqual(L.read_pages(REPORT[0]), self.pages)
        for nothing in ([], {}, None, "x", [{"symbol": "X"}]):
            self.assertEqual(L.read_pages(nothing), [])

    def test_columns_and_footnotes(self):
        self.assertEqual(self.pages[0]["columns"], ["6 Months to Jun. 30, 2026", "Jul. 15, 2026"])
        self.assertEqual(self.pages[1]["columns"], ["Jun. 30, 2026", "Dec. 31, 2025"])
        page = self.pages[3]            # its second column holds footnote marks, its last three rows are no figures
        self.assertEqual(page["columns"], ["3 Months to Jun. 30, 2026", "6 Months to Jun. 30, 2026",
                                           "6 Months to Jun. 30, 2025"])
        self.assertEqual(page["rows"], [
            ("Revenues", [89000, 175000, 150500.5]), ("Cloud / Platform", ["", "", ""]),
            ("Revenues [1]", [20000, 38000, 25500]), ("Operating income (loss)", [-1500, 2400, None]),
            ("Backlog", ["", "", ""])])
        self.assertEqual(page["notes"], ["[1] Includes TPU systems."])

    def test_reading_leaves_the_report_as_it_is(self):
        before = copy.deepcopy(REPORT)
        self.assertEqual(L.read_pages(REPORT), self.pages)
        self.assertEqual(REPORT, before)

    def test_a_table_in_print(self):
        self.assertEqual(L.print_page(self.pages[3]), """\
## 5. Segments (Details) - USD ($) $ in Millions

|  | 3 Months to Jun. 30, 2026 | 6 Months to Jun. 30, 2026 | 6 Months to Jun. 30, 2025 |
|---|---|---|---|
| Revenues | 89,000 | 175,000 | 150,500.5 |
| **Cloud / Platform** |  |  |  |
| Revenues [1] | 20,000 | 38,000 | 25,500 |
| Operating income (loss) | -1,500 | 2,400 |  |
| **Backlog** |  |  |  |

[1] Includes TPU systems.""")
        self.assertIn("| Par value (in dollars per share) | 0.001 | 0.001 |", L.print_page(self.pages[1]))
        text = L.print_page(self.pages[2])
        self.assertTrue(text.startswith("## 3. Revenues\n\n**Revenues**\nSubscriptions run for a year. The company"))
        self.assertTrue(text.endswith("More."))
        cut = L.print_page(dict(self.pages[2], rows=[("Revenues", ["x" * (L.LONG_TEXT + 1234)])]))
        self.assertTrue(cut.endswith("x ... (1,234 more characters)"))

    def test_words_in_a_row_a_group_of_rows_a_title_or_a_text(self):
        def found(words):
            return [(p["number"], hits) for p, hits in L.find(self.pages, words)]
        self.assertEqual(found("cash equivalents"),
                         [(2, ["Current assets: Cash and cash equivalents: 55,911 / 30,708"])])
        self.assertEqual(found("CLOUD operating"),
                         [(5, ["Cloud / Platform: Operating income (loss): -1,500 / 2,400"])])
        self.assertEqual(found("segments details"), [(5, [])])                                       # in its title
        (number, hits), = found("backlog billion")                                                  # in the text
        self.assertEqual((number, len(hits)), (3, 1))
        self.assertIn("Backlog was $12.5 billion on June 30, 2026.", hits[0])
        self.assertLessEqual(len(hits[0]), 2 * L.NEAR + 8)
        self.assertEqual(found("subscriptions backlog"), [])                                        # too far apart
        self.assertEqual(found("no such words"), [])
        # tables come before texts
        self.assertEqual([number for number, _ in found("revenues")], [5, 3])


class FakeClient:
    """Two filings, as FMP lists them; `error` is raised instead of an answer."""
    error, calls = None, []

    def __init__(self, refresh=False):
        type(self).calls = []

    def get(self, endpoint, ttl=None, **params):
        if self.error:
            raise self.error
        self.calls.append((endpoint, ttl, params))
        if endpoint == "financial-reports-dates":
            return [{"symbol": "X", "fiscalYear": y, "period": p, "linkJson": "...", "linkXlsx": "..."}
                    for y, p in ((2025, "FY"), (2026, "Q1"), (2026, "Q2"), (2025, "Q3"), ("x", "Q1"), (2026, "TTM"))]
        return REPORT


class CommandLine(unittest.TestCase):
    def run_main(self, *argv, error=None):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(L, "FMPClient", FakeClient), mock.patch.object(FakeClient, "error", error), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = L.main(list(argv))
            except SystemExit as e:             # argparse
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_the_list_of_tables(self):
        code, out, _ = self.run_main("goog")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("# GOOG 2026-Q2: the notes FMP has of this filing\n\n"
                                       "Filings: 2026-Q2, 2026-Q1, 2025-FY, 2025-Q3\n"), out[:200])
        self.assertIn("\n5. Segments (Details) - USD ($) $ in Millions (5 rows)\n\nTexts:\n3. Revenues\n", out)
        self.assertEqual([(e, p) for e, _, p in FakeClient.calls], [
            ("financial-reports-dates", {"symbol": "GOOG"}),
            ("financial-reports-json", {"symbol": "GOOG", "year": 2026, "period": "Q2"})])
        self.assertEqual(FakeClient.calls[1][1], L.NOTES_TTL)

    def test_one_table_a_search_and_another_filing(self):
        code, out, _ = self.run_main("X", "--page", "5,2")
        self.assertEqual((code, out.count("\n## ")), (0, 2))
        self.assertLess(out.index("## 2. "), out.index("## 5. "))
        code, out, _ = self.run_main("X", "--find", "cloud revenues")
        self.assertEqual((code, out.splitlines()[2:4]),
                         (0, ["5. Segments (Details) - USD ($) $ in Millions",
                              "   - Cloud / Platform: Revenues [1]: 20,000 / 38,000 / 25,500"]))
        for period in ("2025-FY", "2025fy", " 2025-fy "):
            code, out, _ = self.run_main("X", "--period", period)
            self.assertEqual((code, out.split(":")[0]), (0, "# X 2025-FY"))

    def test_nothing_found(self):
        for argv, stream, words in ((("--find", "zebra"), 1, "Nothing holds all these words: zebra"),
                                    (("--page", "4,99"), 1, "No table has this number."),
                                    (("--period", "2019-Q1"), 2, "It has: 2026-Q2, 2026-Q1, 2025-FY, 2025-Q3")):
            result = self.run_main("X", *argv)
            self.assertEqual(result[0], 1, argv)
            self.assertIn(words, result[stream])
        with mock.patch.object(FakeClient, "get", return_value=[]):
            code, _, err = self.run_main("X")
        self.assertEqual((code, err), (1, "FMP has no filing notes for X.\n"))

    def test_errors_and_wrong_options(self):
        self.assertEqual(self.run_main("X", error=InvalidKey("no key"))[::2], (2, "API key problem: no key\n"))
        self.assertEqual(self.run_main("X", error=FMPError("down"))[::2], (1, "FMP error: down\n"))
        self.assertEqual(self.run_main("not a ticker!")[0], 1)
        for argv in (("--page", "x"), ("--period", "2026"), ("--period", "2026-Q5"), ("--find", " ")):
            code, _, err = self.run_main("X", *argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("error: --", err)


if __name__ == "__main__":
    unittest.main()

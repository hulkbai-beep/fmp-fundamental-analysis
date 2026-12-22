"""
Offline tests for scripts/facts_report.py, the facts report of v2.0. No API key needed:

    python -m unittest discover -s tests

The report is rendered from the fa-2.0 documents of the synthetic companies in 22 cases (11 companies and the
options that change the document). The tests check the sections and their order; that sections 1-4 and the peer
table are the report of 8c5ceed byte for byte (tests/data holds those tables for 4 cases as that report printed
them); that no judgement word appears; that ui/i18n.js has a Chinese translation for every text; that the macro
section and the API-call line appear only when given; that documents converted from results saved by v1.x render;
and that the rarer status codes of fa-2.0 render in words.
"""
from __future__ import annotations

import ast
import copy
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import facts as F  # noqa: E402
import fake_fmp  # noqa: E402


def load_report():
    """scripts/facts_report.py loaded from its file, as the decision engine loads it to render the runs it
    converted."""
    spec = importlib.util.spec_from_file_location("fa_report_under_test", ROOT / "scripts" / "facts_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


R = load_report()

CASES = {
    "QUAL": ["QUAL", "--peers", "none"],
    "TRAP": ["TRAP", "--peers", "none"],
    "BANK": ["BANK", "--peers", "none"],
    "EXCH": ["EXCH", "--peers", "none"],
    "UTIL": ["UTIL", "--peers", "none"],
    "QTRS": ["QTRS", "--peers", "none"],
    "ADJE": ["ADJE", "--peers", "none"],
    "REIT": ["REIT", "--peers", "none"],
    "MDIA": ["MDIA", "--peers", "none"],
    "LAGS": ["LAGS", "--peers", "none"],
    "SEGS": ["SEGS", "--peers", "none"],
    "PEAK": ["PEAK", "--peers", "none"],
    "QTRS_no-ttm": ["QTRS", "--peers", "none", "--no-ttm"],
    "QUAL_no-market": ["QUAL", "--peers", "none", "--no-market"],
    "BANK_no-market": ["BANK", "--peers", "none", "--no-market"],
    "QUAL_macro": ["QUAL", "--peers", "none", "--macro"],
    "QUAL_user-dcf": ["QUAL", "--peers", "none", "--discount", "0.1", "--growth", "0.06", "--terminal", "0.03"],
    "QTRS_avg3": ["QTRS", "--peers", "none", "--fcf-base", "avg3"],
    "UTIL_avg3": ["UTIL", "--peers", "none", "--fcf-base", "avg3"],
    "TRAP_avg3": ["TRAP", "--peers", "none", "--fcf-base", "avg3"],
    "PEAK_latest": ["PEAK", "--peers", "none", "--fcf-base", "latest"],
    "QUAL_peers": ["QUAL", "--peers", "TRAP,UTIL,NOPE"],
    "QUAL_years3": ["QUAL", "--peers", "none", "--years", "3"],
    "REIT_years3": ["REIT", "--peers", "none", "--years", "3"],
}
DOCS, REPORTS = {}, {}

SECTIONS = ["1. Growth", "2. Profitability & returns", "3. Balance sheet & liquidity",
            "4. Cash flow quality & capital allocation", "5. Valuation", "6. Forward multiples",
            "7. Industry & sector P/E", "8. Quality scores", "9. DCF", "10. Analyst consensus"]
# Words and phrases that judge or advise; none may appear outside the texts FMP provides.
JUDGEMENT_WORDS = ("upside", "downside", "strong", "stronger", "weak", "weaker", "cheap", "cheaper", "expensive",
                   "attractive", "unattractive", "undervalued", "overvalued", "bargain", "buy", "sell", "target",
                   "targets", "bullish", "bearish", "recommend", "recommended", "recommendation", "verdict", "rating",
                   "signal", "good", "bad", "healthy")
JUDGEMENT_PHRASES = ("lean on", "focus on", "fair value", "intrinsic value", "margin of safety")
# Parts of the report before v2.0 that v2.0 removed.
REMOVED = ("Price range", "Base vs price", "At today's", "Volatility", "volatility", "Insider", "Automated flags",
           "Fundamental score", "Price target", "price target", "52-week", "Margin of safety", "PEG")


def setUpModule():
    import analyze as A
    with mock.patch.object(A, "FMPClient", fake_fmp.FakeClient):
        for name, argv in CASES.items():
            DOCS[name] = F.build(json.loads(json.dumps(A.analyze(A.parse_args(argv)), default=str)))
    REPORTS.update({name: R.render(doc) for name, doc in DOCS.items()})


def headings(text):
    return re.findall(r"^## (.+)$", text, re.M)


def section(text, title):
    """The lines of one '## ' section, without its heading and the blank lines that end it."""
    out = None
    for line in text.splitlines():
        if line.startswith("## "):
            if out is not None:
                break
            if line == f"## {title}":
                out = []
        elif out is not None:
            out.append(line)
    if out is None:
        raise AssertionError(f"no section {title!r}")
    while out and not out[-1]:
        out.pop()
    return out


def tables_by_section(text):
    """The table lines of each numbered '## N.' section, by N."""
    out, number = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            m = re.match(r"## (\d+)\.", line)
            number = int(m.group(1)) if m else None
        elif number is not None and line.startswith("|"):
            out.setdefault(number, []).append(line)
    return out


def main_tables(text):
    """The report without what section 1 holds under its table since 2.3.0 (quarters, long record, revenue splits)."""
    growth, rest = text.split("\n## 2. ", 1)
    return growth.split("\n### ", 1)[0] + "\n## 2. " + rest


def old_tables(name):
    """The tables of sections 1-4 the report of 8c5ceed printed for a case, with its fiscal years moved to the
    synthetic data of today (fake_fmp's last fiscal year is the year before the current one; the files were
    written in 2026, the figures do not depend on the date)."""
    text = (DATA / f"old_report_{name}_sections_1-4.md").read_text(encoding="utf-8")
    text = re.sub(r"FY(\d{4})", lambda m: f"FY{int(m.group(1)) + fake_fmp.LAST_FY - 2025}", text)
    return tables_by_section(text)


def fmp_texts(doc):
    """Texts the report repeats from FMP (names, endpoint and error messages, the data route)."""
    c, dq = doc.get("company") or {}, doc.get("data_quality") or {}
    vg = (doc.get("valuation") or {}).get("vs_group") or {}
    texts = [c.get(k) for k in ("name", "sector", "industry", "exchange")]
    texts += [(vg.get(k) or {}).get("name") for k in ("industry", "sector")] + [vg.get("exchange")]
    texts += [p.get("name") for p in doc.get("peers") or []]
    texts += [x["name"] for s in (doc.get("segments") or {}).values() for x in s["lines"]]
    texts += list(dq.get("restricted") or []) + list(dq.get("errors") or []) + [dq.get("route")]
    return sorted({t for t in texts if t}, key=len, reverse=True)


def judgements(text, doc):
    """The judgement words and phrases in a report of doc, FMP's own texts excepted."""
    for t in fmp_texts(doc):
        text = text.replace(t, " ")
    low = text.lower()
    return [w for w in JUDGEMENT_WORDS + JUDGEMENT_PHRASES if re.search(rf"\b{re.escape(w)}\b", low)]


def fy(offset=0):
    """A fiscal-year label of the synthetic data: offset 0 is the last reported year."""
    return f"FY{fake_fmp.LAST_FY + offset}"


def js_string(s):
    """The text of a JavaScript string literal's body (the keys in i18n.js use JSON's escapes)."""
    try:
        return json.loads(f'"{s}"')
    except ValueError:
        return s


# The exact entries and the regex rules of zh() (ui/i18n.js), read as text: the tests need no JavaScript engine.
I18N = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
ZH_KEYS = {js_string(k) for k in re.findall(r'"((?:[^"\\]|\\.)+)":\s*"', I18N)}
ZH_RULES = [re.compile(r) for r in re.findall(r"\[/((?:[^/\\\n]|\\.)+)/[gimsuy]*,", I18N)]


def pieces(text):
    """The texts the page passes to zh() one by one (ui/index.html md()): headings without their number, list
    items, other lines and table cells. The '# TICKER - Name' line is not one of them."""
    for line in text.splitlines():
        if line.startswith("|"):
            if not re.fullmatch(r"\|[\s|:-]+\|", line):
                yield from (c.strip() for c in line.strip("|").split("|"))
        elif line.startswith("## "):
            yield re.sub(r"^\d+\.\s+", "", line[3:])
        elif line.startswith("### "):
            yield line[4:]
        elif line.startswith("- "):
            yield line[2:]
        elif line.strip() and not line.startswith("# "):
            yield line.strip()


def untranslated(text, doc):
    """The pieces of a report that ui/i18n.js has neither an exact entry nor a rule for (statically: a whole-text
    rule that matches, or fragment rules that leave no English word), FMP's own texts excepted."""
    out = []
    for p in pieces(text):
        if p in ZH_KEYS or any(r.pattern.startswith("^") and r.search(p) for r in ZH_RULES):
            continue
        rest = p
        for r in ZH_RULES:
            rest = r.sub(" ", rest)
        for t in fmp_texts(doc):
            rest = rest.replace(t, " ")
        if re.search(r"[a-z]{3}", rest):
            out.append(p)
    return out


class Report(unittest.TestCase):
    def test_standard_library_only(self):
        """The engine loads facts_report.py by path, without the skill's folders on sys.path."""
        tree = ast.parse((ROOT / "scripts" / "facts_report.py").read_text(encoding="utf-8"))
        names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        self.assertTrue(names)
        # sys.stdlib_module_names came with Python 3.10; on 3.8 and 3.9, the standard modules a report may need
        stdlib = set(getattr(sys, "stdlib_module_names", ())) or {"__future__", "datetime", "json", "math", "re",
                                                                   "statistics"}
        self.assertEqual(sorted(names - stdlib), [])
        self.assertFalse([n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level])

    def test_every_case_renders_its_sections_in_order(self):
        self.assertEqual(len(REPORTS), 24)
        for name, text in REPORTS.items():
            with self.subTest(name):
                doc, lines = DOCS[name], text.splitlines()
                self.assertEqual(lines[0], f"# {doc['ticker']} - {doc['company']['name']}")
                self.assertRegex(lines[1], r"^.+ / .+ \| .+ \| Price [\d,.]+ USD \| Market cap \S+ \| Beta \S+$")
                self.assertRegex(text, r"\nData basis: annual FY\d{4}-FY\d{4} in USD( \+ TTM to \d{4}-\d\d-\d\d| \(TTM "
                                       r"unavailable: using last fiscal year\))\. Valuation uses (FY\d{4}|TTM) figures\. "
                                       r"As of \d{4}-\d\d-\d\d\.\n")
                peers = ["11. Peer comparison"] if name == "QUAL_peers" else []
                self.assertEqual(headings(text), SECTIONS + peers + ["Data notes"])
                for title in headings(text):
                    self.assertTrue([x for x in section(text, title) if x.strip()], title)
                self.assertEqual(lines[-1], "- Source: Financial Modeling Prep. Computed figures are approximations; "
                                            "verify against filings before acting.")
                self.assertNotIn("None", text)
                self.assertNotIn("\n\n\n", text)

    def test_company_kind_note(self):
        notes = {}
        for name, text in REPORTS.items():
            c = DOCS[name]["company"]
            line = [x for x in text.splitlines() if x.startswith("**Company type:**")]
            with self.subTest(name):
                if c["kind"] == "general":
                    self.assertEqual(line, [])
                    continue
                self.assertEqual(len(line), 1)
                for k in c["not_meaningful"]:
                    self.assertIn(R.MEASURES[k], line[0].split("Not meaningful for this type of company:")[1])
                notes[c["kind"]] = line[0]
        self.assertEqual(sorted(notes), ["fee_financial", "financial", "reit", "utility"])
        self.assertEqual(notes["financial"], "**Company type:** Financial company. Not meaningful for "
                                             "this type of company: gross margin, EV/EBITDA, EV / sales, free cash "
                                             "flow, DCF, Altman Z, current ratio, quick ratio, interest coverage, net "
                                             "debt, net debt / EBITDA, debt / equity, enterprise value, ROIC, "
                                             "Piotroski F-score.")

    def test_sections_1_to_4_as_before(self):
        for name in ("QTRS", "BANK", "TRAP"):
            with self.subTest(name):
                new = {k: v for k, v in tables_by_section(main_tables(REPORTS[name])).items() if k <= 4}
                self.assertEqual(new, old_tables(name))
        self.assertIn("| TTM |", old_tables("QTRS")[1][0])
        self.assertIn(f"{fy()} | TTM | CAGR |", tables_by_section(REPORTS["QTRS"])[1][0])
        self.assertEqual(section(REPORTS["QTRS"], "1. Growth")[0],
                         f"Last column: compound annual growth (CAGR) over 4 years, {fy(-4)} to {fy()}.")

    def test_peer_table_as_before(self):
        """The peer table is the one the report of 8c5ceed printed. The prices of the synthetic data move with
        the date, so the table is compared for the document of that same run (2026-11-02, the file next to the
        table); today's report keeps the columns, the rows and the figures that do not depend on the price."""
        expected = (DATA / "old_report_QUAL_peers_peer_table.md").read_text(encoding="utf-8").splitlines()
        saved = json.loads((DATA / "old_facts_QUAL_peers.json").read_text(encoding="utf-8"))
        self.assertEqual(tables_by_section(R.render(saved))[11], expected)

        def cells(rows):
            """The cells of a table's rows, after its header and separator."""
            return [[c.strip() for c in row.strip("|").split("|")] for row in rows[2:]]

        today = tables_by_section(REPORTS["QUAL_peers"])[11]
        self.assertEqual(today[:2], expected[:2])
        # The ticker and the last five columns (growth, margins, ROIC, leverage) do not depend on the price.
        self.assertEqual([r[:1] + r[6:] for r in cells(today)], [r[:1] + r[6:] for r in cells(expected)])
        self.assertEqual(section(REPORTS["QUAL_peers"], "11. Peer comparison")[0],
                         "Each company's last fiscal year, same method for all (* = this company).")

    def test_no_judgement_words(self):
        for name, text in REPORTS.items():
            with self.subTest(name):
                self.assertEqual(judgements(text, DOCS[name]), [])
                self.assertEqual([t for t in REMOVED if t in text], [])

    def test_every_text_has_a_chinese_translation(self):
        for name, text in REPORTS.items():
            with self.subTest(name):
                self.assertEqual(untranslated(text, DOCS[name]), [])
        doc = DOCS["QUAL"]
        self.assertEqual(untranslated(REPORTS["QUAL"] + "\nA sentence nobody translated.", doc),
                         ["A sentence nobody translated."])

    def test_what_run_prints_has_a_chinese_translation(self):
        """The report as analyze.run() writes it: with the macro section (macro.render_macro, then the returns
        table of macro.render_returns), the peer table and the API-call line."""
        import analyze as A
        with mock.patch.object(A, "FMPClient", fake_fmp.FakeClient):
            for name in ("QUAL_macro", "QUAL_peers", "BANK"):
                with self.subTest(name):
                    doc, text = A.run(A.parse_args(CASES[name]))
                    self.assertIn("- API calls: ", text)
                    self.assertEqual(untranslated(text, doc), [])

    def test_the_word_check_finds_planted_words(self):
        doc = copy.deepcopy(DOCS["QUAL"])
        doc["company"]["name"] = "Strong Buy Target Corp"
        text = R.render(doc)
        self.assertIn("# QUAL - Strong Buy Target Corp", text)
        self.assertEqual(judgements(text, doc), [])
        self.assertEqual(judgements(text + "\nThe shares look cheap; lean on the base case.", doc),
                         ["cheap", "lean on"])

    def test_no_prices_from_multiples(self):
        """The forward distributions stay multiples, and the DCF is never set against the price."""
        for name, text in REPORTS.items():
            with self.subTest(name):
                fwd = "\n".join(section(text, "6. Forward multiples"))
                self.assertNotIn("USD", fwd)
                self.assertNotIn("per share", fwd)
                self.assertNotRegex(fwd, r"(?i)\bprice (of|at|level)")
                for line in section(text, "9. DCF"):
                    if "price" in line.lower():
                        self.assertTrue(line.startswith("**Reverse DCF:** today's price implies"), line)

    def test_macro_and_calls_only_when_given(self):
        macro = "### Treasury yields\n| Tenor | Now |\n|---|---|\n| 10Y | 4.20% |\n"
        for name, number in (("QUAL", 11), ("QUAL_peers", 12)):
            with self.subTest(name):
                plain = REPORTS[name]
                self.assertNotIn("Rates & macro backdrop", plain)
                self.assertNotIn("API calls", plain)
                self.assertEqual(R.render(DOCS[name], macro_md="", calls=None), plain)
                text = R.render(DOCS[name], macro_md=macro, calls=(21, 3))
                self.assertEqual(headings(text)[-2:], [f"{number}. Rates & macro backdrop", "Data notes"])
                block = f"\n## {number}. Rates & macro backdrop\n{macro.strip()}\n"
                self.assertIn(block + "\n## Data notes\n", text)
                calls = "- API calls: 21 network, 3 from cache.\n"
                self.assertIn(calls, text)
                self.assertEqual(text.replace(block, "", 1).replace(calls, "", 1), plain)
                self.assertEqual(R.render(DOCS[name], calls=(0, 9)).count("- API calls: 0 network, 9 from cache."), 1)

    def test_texts_from_fmp_stay_on_one_line(self):
        """A line break inside a name, an endpoint or an error from FMP would split a list item or a table row, and
        the page translates the report one line at a time."""
        doc = copy.deepcopy(DOCS["QUAL"])
        doc["company"]["name"] = "QUAL\u2028Test Corp"
        doc["company"]["industry"] = "Software\u2029Application"
        doc["valuation"]["vs_group"]["industry"]["name"] = "Software\rApplication"
        doc["data_quality"]["errors"] = ["HTTP 404 on quote: Not Found\rThe requested URL\nwas not found",
                                         "line\u2028separator"]
        text = R.render(doc)
        self.assertEqual(text.splitlines(), text.split("\n"))     # no other line break inside any line
        self.assertTrue(text.startswith("# QUAL - QUAL Test Corp\nTechnology / Software Application | NASDAQ | "))
        self.assertIn("\n| Industry: Software Application | ", text)
        self.assertIn("\n- Error: HTTP 404 on quote: Not Found The requested URL was not found\n"
                      "- Error: line separator\n", text)

    def test_calendar_event_names_stay_on_one_line(self):
        """The rates & macro section's tables print FMP's economic-calendar event names."""
        import datetime as dt
        import macro as M
        rows = [{"date": "2026-10-15 12:30:00", "country": "US", "event": "CPI\nYoY (Sep)", "actual": 3.0,
                 "estimate": 2.8, "previous": 2.9, "unit": "%", "impact": "High"},
                {"date": "2026-11-06 13:30:00", "country": "US", "event": "Nonfarm\r Payrolls (Oct)",
                 "estimate": 120, "previous": 100, "unit": "K", "impact": "High"}]
        macro_md = M.render_macro({"calendar": M.calendar_view(rows, dt.datetime(2026, 11, 2))})
        text = R.render(DOCS["QUAL"], macro_md=macro_md)
        self.assertEqual(text.splitlines(), text.split("\n"))
        self.assertIn("\n| CPI YoY | CPI YoY (Sep) | 2026-10-15 12:30 | 3% | 2.8% | 2.9% |\n", text)
        self.assertIn("\n| Nonfarm Payrolls (Oct) | 2026-11-06 13:30 | 120 K | 100 K |", text)

    def test_nullable_texts_render_as_na(self):
        for name in ("QUAL", "QUAL_peers", "ADJE", "QTRS"):
            doc = copy.deepcopy(DOCS[name])
            doc["statements"]["period"][0] = None
            doc["periods"]["fiscal_years"][0] = None
            doc["periods"]["valuation_basis"] = None
            doc["growth"]["from"] = doc["growth"]["to"] = None
            if doc.get("ttm"):
                doc["ttm"]["end"] = None
            doc["models"]["piotroski"].update(fy=None, score=None, out_of=None)
            doc["models"]["altman"].update(z_zone=None, z2_zone=None)
            doc["models"]["dcf"]["inputs"]["discount_rate"].update(rf_date=None, beta_source=None)
            doc["rates"]["date"] = None
            if doc["valuation"]["forward"].get("ntm"):
                doc["valuation"]["forward"]["ntm"]["fys"][1] = None
            fb = doc["valuation"]["forward_band"]
            fb["from"] = fb["to"] = None
            for k in ("pe", "ev_ebitda"):
                if fb.get(k):
                    fb[k]["n"] = None
            for g in ("industry", "sector"):
                doc["valuation"]["vs_group"][g].update(date=None, since=None)
            for e in doc["consensus"]["estimates"]:
                e["fy"] = None
            doc["consensus"]["vs_reported"]["fy"] = None
            for p in doc.get("peers") or []:
                p["symbol"] = None
            with self.subTest(name):
                text = R.render(doc)
                self.assertNotIn("None", text)                 # also inside a word, such as FYNone
                self.assertNotIn("[beta defaulted to 1.0]", text)

    def test_documents_converted_from_old_results(self):
        full = json.loads((DATA / "old_full_v1.1_QUAL.json").read_text(encoding="utf-8"))
        # without the keys added while v1.0 was being built: generation time, market data, peers, TTM, quote time
        older = copy.deepcopy(full)
        for k in ("generated_at", "market", "peers", "ttm", "price_time"):
            older.pop(k)
        older["meta"].pop("connection")
        older["price_range"].pop("trailing_problem")
        for label, r in (("v1.1", full), ("fewer keys", older)):
            with self.subTest(label):
                doc = F.build(r)
                text = R.render(doc)
                self.assertTrue(text.startswith("# QUAL - QUAL Test Corp\n"))
                self.assertNotIn("None", text)
                self.assertEqual(headings(text), SECTIONS + ["Data notes"])
                self.assertEqual(judgements(text, doc), [])
                self.assertEqual([t for t in REMOVED if t in text], [])
        self.assertIn("- Data route: official FMP API.", R.render(F.build(full)))
        no_market = R.render(F.build(older))
        self.assertIn("No industry or sector data: market data was skipped (--no-market).", no_market)
        self.assertNotIn("Data route", no_market)

    def test_contract_versions(self):
        doc = copy.deepcopy(DOCS["QUAL"])
        doc["contract"], doc["block_of_a_later_version"] = "fa-2.1", {"x": 1}
        self.assertEqual(R.render(doc), REPORTS["QUAL"])
        for contract in ("fa-1.1", None):
            with self.assertRaises(ValueError):
                R.render(dict(doc, contract=contract))

    def test_options_in_the_text(self):
        """--no-market, the user's DCF inputs, --fcf-base avg3 and a financial company's DCF."""
        for name in ("QUAL_no-market", "BANK_no-market"):
            with self.subTest(name):
                text = REPORTS[name]
                self.assertEqual(section(text, "7. Industry & sector P/E"),
                                 ["No industry or sector data: market data was skipped (--no-market)."])
                self.assertIn("- Treasury, sector and industry data skipped (--no-market).", text)
        self.assertIn("| Discount rate | 9.0% (fixed default; --no-market) |", REPORTS["QUAL_no-market"])
        self.assertIn("| Discount rate | 10.0% (user input) |", REPORTS["QUAL_user-dcf"])
        self.assertIn("| Free cash flow, average of the last 3 fiscal years | ", REPORTS["QTRS_avg3"])
        self.assertIn("Financial-sector company: an FCF-based DCF is not meaningful, so none is computed.",
                      REPORTS["BANK"])


def band(status):
    return {"status": status, "now": None, "pctile": None, "p10": None, "p25": None, "median": None, "p75": None,
            "p90": None, "n": None}


def set_bands(f, status):
    f["valuation"]["forward_band"].update(status=status, pe=band(status), ev_ebitda=band(status))


def no_estimates(f):
    f["consensus"]["estimates"] = []
    f["valuation"]["forward"] = {"fy1": None, "pe_fy1": None, "fy2": None, "pe_fy2": None, "pe_ntm": None,
                                 "ev_ebitda_ntm": None, "ntm": None}
    set_bands(f, "no_estimates")


def one_open_year(f):
    f["consensus"]["estimates"] = f["consensus"]["estimates"][:1]
    f["valuation"]["forward"].update(fy2=None, pe_fy2=None, pe_ntm=None, ev_ebitda_ntm=None, ntm=None)
    set_bands(f, "no_estimates")


def history_problem(status):
    def mutate(f):
        set_bands(f, status)
        f["valuation"]["vs_own_history"]["status"] = status
    return mutate


def now_not_positive(f):
    fb = f["valuation"]["forward_band"]
    fb["pe"].update(status="now_not_positive", now=None, pctile=None)
    fb["ev_ebitda"] = band("ebitda_not_positive")
    f["valuation"]["forward"].update(pe_ntm=None, ev_ebitda_ntm=None)
    f["valuation"]["forward"]["ntm"].update(eps=-1.0, ebitda=-5e9)


def ev_not_applicable(f):
    f["valuation"]["forward_band"]["ev_ebitda"] = band("not_applicable")
    f["valuation"]["forward"]["ev_ebitda_ntm"] = None


def extremes(f):
    fb = f["valuation"]["forward_band"]
    fb["pe"]["pctile"], fb["ev_ebitda"]["pctile"] = 0.0, 1.0


def groups(f):
    g = f["valuation"]["vs_group"]
    g["industry"].update({k: None for k in g["industry"] if k != "name"}, status="unavailable")
    g["sector"].update(status="stale", pe=None, pe_pctile=None, premium=None)
    g["exchange"] = None


def negative_group(f):
    f["valuation"]["vs_group"]["industry"].update(status="negative", pe=None, latest_value=-3.2, pe_pctile=None,
                                                  premium=None)


def rates_unavailable(f):
    f["rates"] = None
    f["models"]["dcf"]["inputs"]["discount_rate"].update(value=0.09, method="fixed_default", reason="rates_unavailable",
                                                         rf=None, rf_date=None, beta=None, beta_source=None, erp=None,
                                                         raw=None, clamped=None)


def no_erp(f):
    f["rates"]["equity_risk_premium"] = None
    f["models"]["dcf"]["inputs"]["discount_rate"].update(value=0.09, method="fixed_default", reason="rates_unavailable")


def capm_clamped(f):
    f["models"]["dcf"]["inputs"]["discount_rate"].update(beta_source="default_1", beta=1.0, raw=0.2, value=0.13,
                                                         clamped=True)


def models_missing(f):
    f["models"]["piotroski"] = None
    f["models"]["altman"] = {"status": "unavailable", "fy": None, "z": None, "z_zone": None, "z2": None,
                             "z2_zone": None}


def dcf_status(status):
    def mutate(f):
        f["models"]["dcf"] = {"status": status, "inputs": None, "cash_flow": None, "at_current_capex": None,
                              "bridge": None, "value_per_share": None, "low": None, "high": None,
                              "terminal_value_share": None, "sensitivity": None}
        f["models"]["reverse_dcf"] = {"status": "no_dcf", "implied_growth_1_5": None, "discount_rate": None}
    return mutate


def reverse_status(status):
    def mutate(f):
        f["models"]["reverse_dcf"].update(status=status, implied_growth_1_5=None)
    return mutate


def negative_dcf(f):
    f["models"]["dcf"].update(value_per_share=-12.5, low=-20.0, high=-5.0)


def default_growth(f):
    f["models"]["dcf"]["inputs"].update(growth_source="default_5pct", growth_1_5=0.05)


def before_2_4(basis):
    """The DCF of a document of method 2.0.0 to 2.3.0: it started from the reported free cash flow."""
    def mutate(f):
        for k in ("cash_flow", "at_current_capex", "bridge"):
            del f["models"]["dcf"][k]
        f["models"]["dcf"]["inputs"].update(fcf_start=46.01e9, fcf_start_basis=basis)
    return mutate


def sbc_missing(f):
    f["models"]["dcf"]["cash_flow"]["sbc"] = 0.0


def consensus_rows(f):
    f["consensus"]["vs_reported"] = {"fy": fy(), "eps": None, "ebitda": None,
                                     "revenue": {"estimate": 1.2e11, "reported": 1.0e11, "gap": 0.2}}
    e = f["consensus"]["estimates"]
    e.insert(0, dict(e[0], fy=str(fake_fmp.LAST_FY), ended=True, analysts=None, pe_on_fy_eps=None))


def notes(f):
    f["data_quality"].update(currency_mismatch={"statements": "JPY", "price": "USD"}, route="third-party proxy at x.org",
                             errors=["price history: timeout", "price history: timeout"])
    f["price"].update(source="quote", time="2026-10-30 16:00")


def profile_price(f):
    f["price"].update(source="profile", time=None)
    f["data_quality"]["route"] = None


def peers_no_data(f):
    f["peers"] = [{"symbol": "NOPE", "status": "no_data", "name": None, "fy": None,
                   **{k: None for k in ("market_cap", "pe", "ev_ebitda", "ps", "p_fcf", "revenue_yoy", "gross_margin",
                                        "operating_margin", "roe", "roic", "net_debt_to_ebitda")}}]


def one_fiscal_year(f):
    for b in ("statements", "metrics"):
        f[b] = {k: v[-1:] for k, v in f[b].items()}
    f["periods"]["fiscal_years"] = f["periods"]["fiscal_years"][-1:]
    f["growth"].update({"years": 0, "from": fy(), "cagr": {k: None for k in f["growth"]["cagr"]}})
    f["valuation"]["vs_own_history"] = {"status": "ok", "basis": "fiscal_year_end_close",
                                        **{k: None for k in ("pe", "ev_ebitda", "ps", "p_fcf", "pb")}}


def non_operating(items, pretax, pe_operating, tax=0.2):
    """The last fiscal year with `items` outside operating income in a pre-tax profit of `pretax`."""
    def mutate(f):
        f["statements"]["non_operating_income"][-1], f["statements"]["pretax_income"][-1] = items, pretax
        f["metrics"]["non_operating_share"][-1] = items / pretax if pretax > 0 else None
        f["metrics"]["effective_tax_rate"][-1] = tax
        f["valuation"]["now"].update(pe=20.0, pe_operating=pe_operating)
    return mutate


def eps_history(basis, reason=None, gap=None):
    def mutate(f):
        f["valuation"]["forward_band"]["eps_history"] = {"basis": basis, "reason": reason, "period": [fy(-1), fy()],
                                                         "eps": [41.5, 45.25]}
        f["statements"]["eps_diluted"][-1] = 40.5
        if gap:
            f["consensus"]["vs_reported"].update(fy=fy(), eps={"estimate": 45.0, "reported": 40.5, "gap": gap})
    return mutate


def other_ebitda(status):
    """The analysts' EBITDA is another measure than the company's; status: of the forward P/E's distribution."""
    def mutate(f):
        fb = f["valuation"]["forward_band"]
        fb["ev_ebitda"] = band("other_basis")
        if status != "ok":
            fb.update(status=status, pe=band(status))
        f["consensus"]["vs_reported"].update(fy=fy(), ebitda={"estimate": 3e10, "reported": 1.35e10, "gap": 11 / 9})
    return mutate


def cash_flow_awaited(day):
    def mutate(f):
        f["data_quality"]["cash_flow_awaited"] = day
    return mutate


def media_and_borrowed(f):
    f["statements"]["content_amortization"][-1] = 17.5e9
    f["data_quality"]["borrowed_depreciation"] = [{"period": "TTM", "from": fy()}]


def no_years(f):
    for b in ("statements", "metrics"):
        f[b] = {k: [] for k in f[b]}
    f["periods"]["fiscal_years"] = []
    f["company"].update(name=None, kind="something_new", not_meaningful=[], statement_currency=None)
    f["price"]["currency"] = None


# (mutation of QUAL's document, lines or line parts its report must hold)
VARIATIONS = {
    "no estimates": (no_estimates, ["Needs analyst estimates for the current and next fiscal years (not on this FMP "
                                    "plan or none published); forward multiples not available.",
                                    "No analyst estimates (not on this FMP plan, or none published)."]),
    "one open year": (one_open_year, ["No 3-year distribution: it needs analyst estimates for the current and next "
                                      "fiscal years."]),
    "share basis": (history_problem("share_basis"), [
        R.HISTORY_PROBLEMS["share_basis"] + ", so the fiscal-year-end history is not comparable.",
        R.HISTORY_PROBLEMS["share_basis"] + ", so the multiple history is not comparable and no distribution is shown."]),
    "price jump": (history_problem("price_jump"), [
        R.HISTORY_PROBLEMS["price_jump"] + ", so the fiscal-year-end history is not comparable.",
        R.HISTORY_PROBLEMS["price_jump"] + ", so the multiple history is not comparable and no distribution is shown."]),
    "short history": (history_problem("short_history"), [
        "Not enough positive-earnings price history for a distribution of the forward multiples (needs about 6 "
        "months)."]),
    "not positive today": (now_not_positive, [
        "n/a = the EPS or EBITDA used is zero or negative (or missing), so there is no multiple.",
        "Today's next-12-month EPS is not positive, so there is no forward P/E for today.",
        "No forward EV/EBITDA distribution: next-12-month EBITDA is not positive."]),
    "EV not applicable": (ev_not_applicable, [
        "No forward EV/EBITDA distribution: no net debt or share count for the enterprise value."]),
    "percentile extremes": (extremes, ["below every day of that history.", "above every day of that history."]),
    "groups unavailable or stale": (groups, ["| Industry: Software - Application | n/a | n/a | n/a | n/a | n/a |",
                                             "| Sector: Technology | n/a (last "]),
    "negative group": (negative_group, ["| Industry: Software - Application | negative ("]),
    "rates unavailable": (rates_unavailable, [
        "(fixed default; Treasury/risk-premium data unavailable) |",
        "- Treasury yields and US equity risk premium unavailable: DCF used the fixed default discount rate."]),
    "no risk premium": (no_erp, ["- US equity risk premium unavailable: DCF used the fixed default discount rate."]),
    "CAPM kept in range": (capm_clamped, ["[beta defaulted to 1.0] = 20.00%, kept within 7%-13%) |"]),
    "models missing": (models_missing, [
        "Piotroski F-score: needs at least 2 fiscal years.",
        "Altman Z: not available (needs working capital, retained earnings, EBIT, revenue, total assets and total "
        "liabilities)."]),
    "DCF inputs invalid": (dcf_status("invalid_inputs"), [R.DCF_SKIPS["invalid_inputs"]]),
    "DCF FCF not positive": (dcf_status("fcf_not_positive"), [R.DCF_SKIPS["fcf_not_positive"]]),
    "DCF unavailable": (dcf_status("unavailable"), ["DCF not available."]),
    "reverse below range": (reverse_status("below_range"), [R.REVERSE_DCF["below_range"]]),
    "reverse above range": (reverse_status("above_range"), [R.REVERSE_DCF["above_range"]]),
    "reverse not computable": (reverse_status("not_computable"), [R.REVERSE_DCF["not_computable"]]),
    "DCF value not positive": (negative_dcf, [
        "**Base-case value -12.50 per share is not positive: net debt exceeds the discounted cash flows.** Range "
        "(discount rate +/-1pt, growth +/-2pt): -20.00 - -5.00."]),
    "default growth": (default_growth, ["| Growth yrs 1-5 | 5.0% (default (no usable revenue history)) |"]),
    "DCF before 2.4.0": (before_2_4("valuation_basis"), [f"| Starting FCF | 46.01B ({fy()} FCF) |\n| Growth yrs 1-5 |",
                                                         "| Net debt deducted | -20.00B |\n| Shares |"]),
    "DCF before 2.4.0, 3-year FCF": (before_2_4("average_3y"), [
        "| Starting FCF | 46.01B (average FCF of last 3 fiscal years) |"]),
    "no stock compensation": (sbc_missing, ["| Stock-based compensation | n/a (FMP gives none) |"]),
    "consensus rows": (consensus_rows, [
        f"| {fake_fmp.LAST_FY} (ended, not yet reported) |",
        f"Analysts' figures for {fy()}, the last reported year, against the reported ones:",
        "| Revenue | 120.00B | 100.00B | 20.0% |",
        "The analysts use another revenue basis (often net instead of gross revenue), so the first year's revenue "
        "growth above is measured from their figure."]),
    "data notes": (notes, [
        "- Data route: third-party proxy at x.org. Data is not served by FMP directly; spot-check key figures against "
        "company filings.",
        "- Price from the latest quote at 2026-10-30 16:00 New York time.",
        "- Statements are in JPY and the price in USD, and FMP has no exchange rate: the multiples, yields, multiple "
        "history, DCF and Altman Z are not computed; Altman Z'' does not use the price and is.",
        "- Error: price history: timeout"]),
    "profile price": (profile_price, ["- Price from the company profile, which is cached for up to a day (no current "
                                      "quote)."]),
    "peers without data": (peers_no_data, ["## 11. Peer comparison",
                                           "| NOPE | no data (plan restriction or unknown ticker) |"]),
    "non-operating gain": (non_operating(30e9, 80e9, 31.0), [
        "\n| P/E on operating profit | 31.0x | ",
        f"**Non-operating items:** 30.00B of the {fy()} pre-tax profit of 80.00B (37.5%) came from items outside "
        f"operating income (for example gains on investments, a share in other companies' profits, interest income or a "
        f"one-time payment). Without them the P/E is 31.0x, not 20.0x."]),
    "non-operating loss": (non_operating(-20e9, 40e9, 13.0), [
        f"**Non-operating items:** items outside operating income (for example losses on investments, a write-down or "
        f"a one-time charge) took 20.00B off the {fy()} pre-tax profit, leaving 40.00B. Without them the P/E is 13.0x, "
        f"not 20.0x."]),
    "no operating profit": (non_operating(50e9, 40e9, None), [
        "\n| P/E on operating profit | n/a | ",
        "(125.0%) came from items outside operating income", "Without them there is no profit, so no P/E."]),
    "one-time tax": (non_operating(8e9, 40e9, 28.0, tax=-0.45), [
        "Without them, and with tax at 21% instead of the reported -45.0%, the P/E is 28.0x, not 20.0x."]),
    "EPS the company announced": (eps_history("analysts", gap=1 / 9), [
        f"Reported EPS here is the quarterly EPS the company announced, added up ({fy()}: 45.25, against diluted EPS "
        f"of 40.50). Analysts forecast on the same, often adjusted, basis, so today's multiple and its history compare "
        f"like with like."]),
    **{f"EPS history: {reason}": (eps_history("reported", reason, gap=1 / 9), [
        f"Reported EPS here is diluted EPS from the income statement, because {why}.",
        f"Analysts' {fy()} EPS (45.00) differs from reported diluted EPS (40.50) by 11.1%: the estimates may be on an "
        f"adjusted (non-GAAP) basis, while the P/E history uses reported EPS for reported years."])
       for reason, why in R.EPS_REASONS.items()},
    "analysts' EBITDA on another basis": (other_ebitda("ok"), [
        "\n| EV/EBITDA | next-12-month EBITDA", "-year forward P/E on next-12-month EPS: 25th percentile",
        "No forward EV/EBITDA distribution: the analysts' EBITDA is on another basis than the company's (see below).",
        f"Analysts' {fy()} EBITDA (30.00B) differs from the company's operating income plus D&A (13.50B) by 122.2%, "
        f"so they measure something else (for example before stock-based compensation, or before a media company's "
        f"content amortization): the forward EV/EBITDA above does not compare with the EV/EBITDA in section 5."]),
    "another basis and no P/E history": (other_ebitda("short_history"), [
        "Not enough positive-earnings price history for a forward P/E distribution (needs about 6 months).",
        "No forward EV/EBITDA distribution: the analysts' EBITDA is on another basis than the company's (see below).",
        f"Analysts' {fy()} EBITDA (30.00B) differs from the company's operating income plus D&A"]),
    "no cash flow statement: a quarter": (cash_flow_awaited(f"{fake_fmp.LAST_FY + 1}-03-31"), [
        f"\n**Newest cash flow statement missing:** FMP has the income statement to {fake_fmp.LAST_FY + 1}-03-31 but "
        f"not the cash flow statement yet, so the figures stop at {fake_fmp.LAST_FY}-12-31.\n"]),
    "no cash flow statement: the year": (cash_flow_awaited(f"{fake_fmp.LAST_FY}-12-31"), [
        f"\n**Newest cash flow statement missing:** FMP has the income statement to {fake_fmp.LAST_FY}-12-31 but not "
        f"the cash flow statement yet, so {fy()} has no free cash flow figures.\n"]),
    "DCF without a free cash flow": (dcf_status("fcf_missing"), [R.DCF_SKIPS["fcf_missing"]]),
    "content amortization, borrowed D&A": (media_and_borrowed, [
        f"- EBITDA leaves out content amortization ({fy()}: 17.50B)",
        f"- FMP has no full D&A for TTM: EBITDA uses that of {fy()}."]),
    "one fiscal year": (one_fiscal_year, [f"Data basis: annual {fy()} in USD",
                                          "Last column: compound annual growth (CAGR), which needs at least 2 fiscal "
                                          "years."]),
    "no fiscal years, unknown kind": (no_years, ["# QUAL\n", "Data basis: annual n/a (TTM unavailable",
                                                 "**Company type:** something_new."]),
}


def quarter(i, **values):
    """Quarter number i of SEGS (-1: the newest one) with other values."""
    def mutate(f):
        for k, v in values.items():
            f["quarters"][k][i] = v
    return mutate


def block(*path, **values):
    """A block of the document with other values."""
    def mutate(f):
        for k in path:
            f = f[k]
        f.update(values)
    return mutate


def no_growth(why, previous):
    """Revenue by business without a comparison with the year before."""
    def mutate(f):
        s = f["segments"]["business"]
        s.update(yoy_status=why, previous=previous, lines=[dict(x, previous=None, yoy=None) for x in s["lines"]])
    return mutate


def lines(n):
    """Revenue by business in n lines of n, n-1 ... 1 billion, each of them 1.25 times the year before."""
    return [{"name": f"Line {n + 1 - i}", "revenue": i * 1e9, "previous": i * 0.8e9, "yoy": 0.25,
             "share": i / (n * (n + 1) / 2)} for i in range(n, 0, -1)]


def part(text, heading):
    """What the report holds under a '### ' heading, up to the next heading."""
    return re.split(r"\n#", text.split(f"\n### {heading}", 1)[1], maxsplit=1)[0]


NOW = f"Q1 {fy(1)}"
# (mutation of SEGS's document, lines or line parts its report must hold, parts it must not hold)
RECORD = {
    "a report date with expectations": (block("next_report", date="2027-01-20"), [
        "\nNext report: 2027-01-20 (FMP's date, which can still move). Analysts' average for it: EPS 1.23, revenue "
        "12.30B.\n"], []),
    "with the EPS alone": (block("next_report", date="2027-01-20", revenue_estimate=None), [
        "(FMP's date, which can still move). Analysts' average for it: EPS 1.23.\n"], []),
    "a report date alone": (block("next_report", date="2027-01-20", eps_estimate=None, revenue_estimate=None), [
        "\nNext report: 2027-01-20 (FMP's date, which can still move).\n"], ["Analysts' average for it"]),
    "no report date": (lambda f: f.update(next_report=None), ["\nNext report: FMP has no date yet.\n"], []),
    "a document without the record": (
        lambda f: f.update(quarters=None, next_report=None, filings=None, long_history=None, segments=None), [],
        ["Next report", "SEC filings", "\n### ", "No table of", "No revenue by"]),
    "one filing": (block("filings", quarterly=None, results=None, all=None, annual={
        "form": "20-F", "date": "2026-03-28", "url": "https://www.sec.gov/x.htm"}), [
            "\nSEC filings: [20-F](https://www.sec.gov/x.htm) of 2026-03-28.\n"], []),
    "no filing": (block("filings", annual=None, quarterly=None, results=None, all=None), [], ["SEC filings"]),
    "half-years": (block("quarters", basis="half_years", withheld=["gross_margin"]), [
        "\n### Last 8 half-years\n",
        "The EPS the company announced was above the analysts' average in 6 of 8 half-years, its revenue in 6 of 8. ",
        "Gross margin is left out: it jumps from one half-year to the next while"], ["quarters\n"]),
    "an ADR's announcements": (block("data_quality", fx={
        "from": "TWD", "to": "USD", "rate": 0.031, "date": "2026-12-21", "history": True}), [
            "Announced EPS is often adjusted: compare it with the analysts' average, not with the diluted EPS. FMP "
            "gives both in USD at the exchange rates of the time.\n"], []),
    "no expected revenue": (block("quarters", revenue_estimate=[None] * 8), [
        "was above the analysts' average in 6 of 8 quarters. Announced EPS is often adjusted"], ["its revenue"]),
    "nothing announced": (block("quarters", eps_announced=[None] * 8, revenue_announced=[None] * 8), [],
                          ["The EPS the company announced"]),
    "a gain in the announced EPS": (
        quarter(-1, eps_diluted=9.11, eps_announced=9.11, eps_estimate=2.87, non_operating_share=0.707), [
            f"The announced EPS of these quarters includes items outside operating income, which analysts do not "
            f"usually forecast (their share of the pre-tax profit in brackets): {NOW} (70.7%).\n"], []),
    "a business sold": (quarter(-1, revenue_yoy=-0.512), [
        f"Revenue changed abruptly in {NOW} (-51.2%): see in the filing whether a business was bought, sold or spun "
        f"off, because FMP does not always restate the quarters before.\n"], []),
    "quarters that do not add up": (block("quarters", sum_gaps=[
        {"fy": fy(), "field": "revenue", "periods": 40.5e9, "annual": 37.4e9},
        {"fy": fy(-1), "field": "fcf", "periods": 5e9, "annual": 6e9}]), [
            f"The quarters add up to another figure than the annual statement: {fy()} revenue (40.50B against 37.40B), "
            f"{fy(-1)} free cash flow (5.00B against 6.00B). One of the two was restated, or FMP counts an item in one "
            f"of them alone, so there is no growth rate where revenue differs.\n"], []),
    "a profit that does not add up": (block("quarters", sum_gaps=[
        {"fy": fy(), "field": "operating_income", "periods": 5e9, "annual": 6e9},
        {"fy": fy(), "field": "net_income", "periods": 3e9, "annual": 4e9}]), [
            f"{fy()} operating income (5.00B against 6.00B), {fy()} net income (3.00B against 4.00B). One of the two "
            f"was restated, or FMP counts an item in one of them alone.\n"], []),
    "no interim statements": (block("quarters", status="unavailable", period=[]), [
        "\n- No table of the last quarters: FMP has no interim statements for this company.\n"], ["### Last"]),
    "irregular interim statements": (block("quarters", status="irregular", period=[]), [
        "\n- No table of the last quarters: FMP's interim statements do not follow each other at regular "
        "intervals.\n"], ["### Last"]),
    "a record without a fall": (block("long_history", revenue=[1e10 * 1.1 ** i for i in range(11)]), [
        "\nRevenue rose in every year.\n", f"| Revenue | 10.00B | 25.94B | 10.0% | 10.00B ({fy(-10)}) | 16.11B | "],
        ["Revenue fell in"]),
    "years of negative cash flow": (block("long_history", fcf=[-1e9, 2e9, 3e9, -2e9] + [4e9] * 7), [
        f"\nFree cash flow was negative in {fy(-10)}, {fy(-7)}.\n",
        f"| Free cash flow | -1.00B | 4.00B | n/a | -2.00B ({fy(-7)}) | 4.00B | 4.00B ("], []),
    "another share count": (block("long_history", per_share_from=fy(-6), withheld=["gross_margin"]), [
        f"\nEPS and shares are left out: a listing, a merger or a stock split changed the share count before "
        f"{fy(-6)}.\n",
        "\nGross margin is left out: it jumps from one year to the next while the operating margin does not, so FMP "
        "seems to sort costs differently in them.\n"], []),
    "a list that lacks lines": (block("segments", "business", covered=0.95), [
        "\n| Not in FMP's list | n/a | 2.29B | n/a | 5.0% |\n"], []),
    "nine lines": (block("segments", "business", lines=lines(9)), ["\n| Line 9 | 800.00M | 1.00B | 25.0% | 2.2% |\n"],
                   ["smaller lines"]),
    "ten lines": (block("segments", "business", lines=lines(10)), [
        "\n| Line 8 | 2.40B | 3.00B | 25.0% | 5.5% |\n| 2 smaller lines together | 2.40B | 3.00B | 25.0% | 5.5% |\n"],
        ["| Line 9 |"]),
    "a list of the year before": (block("segments", "business", period=fy(-1), previous=fy(-2)), [
        f"\n### Revenue by business, {fy(-1)}\n| Line | {fy(-2)} | {fy(-1)} | YoY | Share |\n",
        f"\nFMP does not have this split for {fy()} yet.\n"], []),
    "a new name": (lambda f: f["segments"]["business"]["lines"][1].update(name="XBOX", previous=None, yoy=None), [
        "\n| XBOX | n/a | 13.05B | n/a | 30.0% |\n",
        f"\nNot in FMP's list for {fy(-1)} under the same name: XBOX.\n"], []),
    "no list to compare with": (no_growth("no_list", None), [
        f"\n### Revenue by business, {fy()}\n| Line | {fy()} | Share |\n",
        "\nFMP has no list of the year before, so there is no growth per line.\n"], ["under the same name"]),
    "an earlier list that does not add up": (no_growth("other_total", fy(-1)), [
        f"\n### Revenue by business, {fy()}\n| Line | {fy()} | Share |\n",
        f"\nFMP's list for {fy(-1)} does not add up to that year's revenue, so there is no growth per line.\n"], []),
    "regrouped lines": (no_growth("regrouped", fy(-1)), [
        f"\nThe lines of {fy(-1)} are different ones, so there is no growth per line.\n"], ["under the same name"]),
    **{f"no split: {status}": (block("segments", "region", status=status, period=fy(-2), covered=0.623, lines=[]), [
        f"\n- No revenue by region: {why.format(period=fy(-2), covered='62.3%')}. The notes of the annual report say "
        f"how the company splits it.\n"], ["### Revenue by region", "No revenue by business"])
       for status, why in R.SPLIT_PROBLEMS.items()},
}


class StatusCodes(unittest.TestCase):
    def test_the_record_around_the_main_tables_in_words(self):
        for name, (mutate, expected, absent) in RECORD.items():
            with self.subTest(name):
                doc = copy.deepcopy(DOCS["SEGS"])
                mutate(doc)
                text = R.render(doc)
                for piece in expected:
                    self.assertIn(piece, text)
                for piece in absent:
                    self.assertNotIn(piece, text)
                self.assertEqual(judgements(text, doc), [])
                self.assertEqual(untranslated(text, doc), [])
                self.assertNotIn("None", text)
        schema = json.loads((ROOT / "contracts" / "fa-2.0.schema.json").read_text(encoding="utf-8"))
        split = schema["$defs"]["split"]["properties"]
        self.assertEqual(set(split["status"]["enum"]), {"ok", *R.SPLIT_PROBLEMS})
        self.assertEqual(set(split["yoy_status"]["enum"]), {"ok", *R.NO_SPLIT_YOY})

    def test_rows_that_are_left_out(self):
        def tables(mutate):
            doc = copy.deepcopy(DOCS["SEGS"])
            mutate(doc)
            text = R.render(doc)
            return part(text, "Last 8 quarters"), part(text, "Long record")
        rows = ("| Gross margin |", "| EPS (diluted) |", "| Diluted shares |")
        for mutate, recent, long in (
                (lambda f: None, [True, True, False], [True, True, True]),
                (block("quarters", withheld=["gross_margin"]), [False, True, False], [True, True, True]),
                (block("long_history", withheld=["gross_margin"], per_share_from=fy(-6)), [True, True, False],
                 [False, False, False]),
                (block("company", kind="financial", not_meaningful=["gross_margin", "fcf"]), [False, True, False],
                 [False, True, True])):
            got = [[row in t for row in rows] for t in tables(mutate)]
            self.assertEqual(got, [recent, long])
        # a bank's gross margin means little anyway: no sentence on why it is not there
        def bank(f):
            for b in ("quarters", "long_history"):
                f[b]["withheld"] = ["gross_margin"]
            f["company"].update(kind="financial", not_meaningful=["gross_margin", "fcf"])
            f["long_history"]["fcf"][0] = -1e9
        for t in tables(bank):
            self.assertNotIn("Gross margin", t)
            self.assertNotIn("ree cash flow", t)

    def test_when_a_quarter_is_pointed_out(self):
        def notes(mutate, words):
            doc = copy.deepcopy(DOCS["SEGS"])
            mutate(doc)
            return words in R.render(doc)
        gain = dict(eps_diluted=2.21, eps_announced=2.21, eps_estimate=2.0, non_operating_share=0.16)
        for change, shown in (({}, True), ({"eps_diluted": 2.19, "eps_announced": 2.19}, False),     # 9.5% above
                              ({"non_operating_share": 0.15}, False), ({"non_operating_share": -0.16}, True),
                              ({"eps_diluted": 2.31}, False), ({"eps_estimate": None}, False)):  # adjusted; no average
            self.assertEqual(notes(quarter(-1, **dict(gain, **change)), "The announced EPS of these"), shown, change)
        for before, now, shown in ((0.16, -0.20, False), (0.16, -0.21, True), (0.10, 0.50, False), (0.10, 0.51, True),
                                   (None, 3.0, False), (0.16, None, False)):
            def mutate(f):
                f["quarters"]["revenue_yoy"][-2:] = [before, now]
            self.assertEqual(notes(mutate, "Revenue changed abruptly in"), shown, (before, now))

    def test_variations_render_in_words(self):
        for name, (mutate, expected) in VARIATIONS.items():
            with self.subTest(name):
                doc = copy.deepcopy(DOCS["QUAL"])
                mutate(doc)
                text = R.render(doc, macro_md="### Treasury yields\nTreasury rates not available.", calls=(3, 4))
                for part in expected:
                    self.assertIn(part, text)
                self.assertEqual(judgements(text, doc), [])
                self.assertEqual(untranslated(text, doc), [])
                self.assertNotIn("None", text)
                self.assertEqual(headings(text)[-1], "Data notes")

    def test_variations_drop_what_does_not_apply(self):
        def report(mutate):
            doc = copy.deepcopy(DOCS["QUAL"])
            mutate(doc)
            return R.render(doc)
        self.assertNotIn("Reverse DCF", report(dcf_status("invalid_inputs")))
        self.assertNotIn("Value per share (rows", report(dcf_status("unavailable")))
        self.assertEqual(report(notes).count("- Error: price history: timeout"), 1)
        self.assertNotIn("Data route", report(profile_price))
        self.assertNotIn("Peer median", report(peers_no_data))
        self.assertNotIn("EV each day", report(ev_not_applicable))
        self.assertIn("Forward P/E each day", report(ev_not_applicable))
        self.assertNotIn("each day", report(other_ebitda("short_history")))    # nothing that needs explaining
        self.assertNotIn("differs from reported diluted EPS", report(eps_history("analysts", gap=0.6)))

    def test_when_the_non_operating_items_are_shown(self):
        """More than 15% of the pre-tax profit either way, with a P/E that means something for the company."""
        def shown(mutate, change=None):
            doc = copy.deepcopy(DOCS["QUAL"])
            mutate(doc)
            if change:
                change(doc)
            text = R.render(doc)
            self.assertEqual("**Non-operating items:**" in text, "| P/E on operating profit |" in text)
            return "**Non-operating items:**" in text
        self.assertEqual(R.NON_OPERATING_SHARE, 0.15)
        self.assertEqual([shown(non_operating(share * 40e9, 40e9, 25.0)) for share in (0.15, 0.16, -0.15, -0.16)],
                         [False, True, False, True])
        gain = non_operating(20e9, 40e9, 25.0)
        self.assertTrue(shown(gain))
        self.assertFalse(shown(gain, lambda f: f["valuation"]["now"].update(pe=None)))
        self.assertFalse(shown(gain, lambda f: f["company"].update(kind="reit", not_meaningful=["pe", "altman"])))
        self.assertFalse(shown(non_operating(20e9, -5e9, None)))      # a loss before tax: no share of a profit
        self.assertFalse(shown(lambda f: [f["statements"].pop(k) for k in ("non_operating_income", "pretax_income")]))

    def test_the_offline_companies_show_them(self):
        """MDIA: a one-time gain, programmes in FMP's D&A and in the analysts' EBITDA; LAGS: a quarter without its
        cash flow statement; ADJE: adjusted EPS."""
        media, lags, adjusted = (REPORTS[k] for k in ("MDIA", "LAGS", "ADJE"))
        for part in ("**Non-operating items:** ", "| P/E on operating profit | ",
                     "No forward EV/EBITDA distribution: the analysts' EBITDA is on another basis",
                     "- EBITDA leaves out content amortization (TTM: ",
                     f"because {R.EPS_REASONS['off_estimate']}."):
            self.assertIn(part, media)
        last = fake_fmp.LAST_FY + 1
        self.assertIn(f"FMP has the income statement to {last}-06-30 but not the cash flow statement yet, so the "
                      f"figures stop at {last}-03-31.", lags)
        self.assertIn("Reported EPS here is the quarterly EPS the company announced, added up", adjusted)
        for text in (REPORTS["QUAL"], REPORTS["QTRS"]):
            for part in ("Non-operating items", "content amortization", "Newest cash flow statement missing"):
                self.assertNotIn(part, text)
        self.assertTrue(all(f"\nMethod version {F.METHOD_VERSION}.\n" in t for t in REPORTS.values()))


if __name__ == "__main__":
    unittest.main()

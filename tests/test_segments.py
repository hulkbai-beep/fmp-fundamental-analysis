"""
Offline tests of scripts/segments.py: revenue by business and by region, set against the revenue of the year. No API
key needed:

    python -m unittest discover -s tests

Every case is a small list in FMP's shape with round figures, so the expected values are worked out by hand; that
analyze.py hands in FMP's own lists is checked on the synthetic companies in test_facts.py and test_cli.py.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import segments as S  # noqa: E402


def listed(year, lines, day="12-31"):
    """A row of FMP's list."""
    return {"symbol": "X", "fiscalYear": year, "period": "FY", "reportedCurrency": None, "date": f"{year}-{day}",
            "data": lines}


def income(year, revenue, interest=0.0, day="12-31"):
    return {"date": f"{year}-{day}", "fiscalYear": str(year), "revenue": revenue, "interestExpense": interest}


INCOME = [income(2024, 1000.0), income(2023, 800.0), income(2022, 700.0)]
NOTHING = {"previous": None, "yoy_status": "no_list", "lines": []}


def split(lines, before=None, statements=INCOME, **more):
    """The split of 2024 from its lines and those of 2023."""
    answer = [listed(2024, lines)] + ([listed(2023, before)] if before else [])
    return S.split(answer, statements, **more)


def names(result):
    return [line["name"] for line in result["lines"]]


class Split(unittest.TestCase):
    def test_shares_and_growth(self):
        s = split({"Other": 10, "Cloud": 600, "Ads": 390}, {"Ads": 400, "Cloud": 400})
        self.assertEqual((s["status"], s["period"], s["previous"], s["yoy_status"]), ("ok", "FY2024", "FY2023", "ok"))
        self.assertAlmostEqual(s["covered"], 1.0)
        self.assertEqual([(x["name"], x["revenue"], x["previous"]) for x in s["lines"]],
                         [("Cloud", 600.0, 400.0), ("Ads", 390.0, 400.0), ("Other", 10.0, None)])
        for line, share, yoy in zip(s["lines"], (0.60, 0.39, 0.01), (0.50, -0.025, None)):
            self.assertAlmostEqual(line["share"], share)
            if yoy is None:
                self.assertIsNone(line["yoy"])
            else:
                self.assertAlmostEqual(line["yoy"], yoy)

    def test_a_list_that_leaves_lines_out(self):
        s = split({"Cloud": 600, "Ads": 350})
        self.assertEqual((s["status"], len(s["lines"])), ("ok", 2))
        self.assertAlmostEqual(s["covered"], 0.95)
        self.assertAlmostEqual(s["lines"][0]["share"], 0.60)        # of the revenue, not of what the list has
        self.assertEqual((s["yoy_status"], s["previous"], s["lines"][0]["yoy"]), ("no_list", None, None))
        s = split({"Cloud": 600, "Ads": 250})
        self.assertEqual((s["status"], s["covered"], s["lines"]), ("partial", 0.85, []))

    def test_a_line_that_repeats_others(self):
        """GE Vernova's "Non-US" is the sum of its regions, Unilever's "Americas" that of two of them."""
        regions = {"UNITED STATES": 500, "Non-US": 500, "Germany": 300, "Japan": 185}
        s = split(regions, region=True)                                 # 1.5% of the regions are not named
        self.assertEqual((s["status"], names(s)), ("ok", ["United States", "Germany", "Japan"]))
        self.assertAlmostEqual(s["covered"], 0.985)
        americas = {"Americas": 370, "North America": 220, "Latin America": 150, "Europe": 190, "Asia": 440}
        self.assertEqual(names(split(americas, region=True)), ["Asia", "North America", "Europe", "Latin America"])
        # Deere: a region that repeats nothing is as large as that to within a tenth of a percent, by chance
        near = split({"United States": 600, "Europe": 300, "Latin America": 101, "Asia": 102}, region=True)
        self.assertEqual((near["status"], near["covered"], near["lines"]), ("overlap", 1.103, []))
        # of three lines there is no telling which one is the sum
        self.assertEqual(split({"Products": 1000, "Cloud": 600, "Ads": 400})["status"], "overlap")
        # a list that is right stays as it is
        self.assertEqual(len(split({"Cloud": 400, "Total Wine": 200, "Ads": 200, "Devices": 200})["lines"]), 4)

    def test_lists_that_are_no_split(self):
        for answer in ([], None, {"Error Message": "x"}, [listed(2024, {})], [listed(2024, {"Cloud": 0})], ["x"],
                       [dict(listed(2024, {"Cloud": 1000}), date=None)]):
            s = S.split(answer, INCOME)
            self.assertEqual(s, dict(NOTHING, status="unavailable", period=None, covered=None), answer)
        self.assertEqual(S.split([listed(2024, {"Cloud": 1000})], [])["status"], "unavailable")
        one = split({"Cloud": 1000})
        self.assertEqual(one, dict(NOTHING, status="one_line", period="FY2024", covered=1.0))

    def test_an_old_list(self):
        """The newest list may be one year behind, as it comes with the 10-K, weeks after the results."""
        lines = {"Cloud": 500, "Ads": 300}
        s = S.split([listed(2023, lines)], INCOME)
        self.assertEqual((s["status"], s["period"], len(s["lines"])), ("ok", "FY2023", 2))
        s = S.split([listed(2022, lines)], INCOME)
        self.assertEqual(s, dict(NOTHING, status="stale", period="FY2022", covered=None))
        # one of a year whose income statement is not there cannot be checked
        self.assertEqual(S.split([listed(2024, lines, day="06-30")], INCOME)["status"], "stale")

    def test_the_fiscal_year_is_the_income_statements(self):
        """Fiscal years that end on a weekday: FMP's list has the month's end, or the day itself."""
        statements = [income(2024, 1000.0, day="09-28"), income(2023, 800.0, day="09-30")]
        s = S.split([listed(2024, {"A": 600, "B": 400}, day="09-30"), listed(2023, {"A": 500, "B": 300}, "09-30")],
                    statements)
        self.assertEqual((s["status"], s["period"], s["previous"]), ("ok", "FY2024", "FY2023"))
        self.assertAlmostEqual(s["lines"][0]["yoy"], 0.20)

    def test_regions_that_are_the_businesses(self):
        lines = {"Cable": 600, "Theme Parks": 400}
        self.assertEqual(split(lines, region=True, others=lines)["status"], "same_as_business")
        self.assertEqual(split(lines, region=True, others={"Cable": 1})["status"], "ok")

    def test_a_lender(self):
        """A bank's lists add up to its revenue after interest expense, FMP's revenue is before it."""
        statements = [income(2024, 1000.0, interest=300.0), income(2023, 900.0, interest=400.0)]
        s = split({"Cards": 420, "Loans": 280}, {"Cards": 300, "Loans": 200}, statements, lender=True)
        self.assertEqual((s["status"], s["covered"]), ("ok", 1.0))
        self.assertAlmostEqual(s["lines"][0]["share"], 0.60)
        self.assertAlmostEqual(s["lines"][0]["yoy"], 0.40)
        # one whose lists hold the revenue before it
        s = split({"Cards": 600, "Loans": 400}, None, statements, lender=True)
        self.assertEqual((s["status"], s["lines"][0]["share"]), ("ok", 0.60))

    def test_interest_does_not_hide_what_a_list_leaves_out(self):
        """AbbVie's list lacks 5% of the revenue, and its interest expense is 5% of the revenue."""
        s = split({"Skyrizi": 600, "Rinvoq": 350}, None, [income(2024, 1000.0, interest=50.0)])
        self.assertEqual((s["status"], s["covered"], s["lines"][0]["share"]), ("ok", 0.95, 0.60))

    def test_a_company_that_regroups_its_lines(self):
        """More than a tenth of the revenue in lines the other year does not have: growth of the lines that happen to
        keep their name would compare different things."""
        before = {"Cloud": 400, "Ads": 320, "Devices": 80}                      # Devices: 10% of 2023
        s = split({"Cloud": 500, "Ads": 400, "Hardware": 100}, before)          # Hardware: 10% of 2024
        self.assertEqual(s["yoy_status"], "ok")
        self.assertEqual([line["previous"] for line in s["lines"]], [400.0, 320.0, None])
        s = split({"Cloud": 500, "Ads": 389, "Hardware": 111}, before)          # 11.1%, and 39% more than Devices
        self.assertEqual((s["status"], s["yoy_status"], s["previous"]), ("ok", "regrouped", "FY2023"))
        self.assertEqual([(line["previous"], line["yoy"]) for line in s["lines"]], [(None, None)] * 3)
        gone = {"Cloud": 400, "Ads": 300, "Devices": 100}                       # 12.5% of 2023 is no longer there
        self.assertEqual(split({"Cloud": 600, "Ads": 400}, gone)["yoy_status"], "regrouped")
        # another spelling of the same line is not another line
        s = split({"Asia Pacific": 600, "AMERICAS": 400}, {"Asia-Pacific": 500, "Americas": 300}, region=True)
        self.assertEqual((s["yoy_status"], [line["previous"] for line in s["lines"]]), ("ok", [500.0, 300.0]))

    def test_a_company_that_only_renames_its_lines(self):
        """Microsoft's "Gaming" and "Search and news advertising" are "XBOX" and "Search advertising" a year later, at
        about the same size: the growth of its other lines stands, the two have none."""
        before = {"Servers": 440, "Office": 200, "Gaming": 100, "Search and news advertising": 60}
        s = split({"Servers": 600, "Office": 232, "XBOX": 93, "Search advertising": 75}, before)     # -7%, +25%
        self.assertEqual(s["yoy_status"], "ok")
        self.assertEqual([line["previous"] for line in s["lines"]], [440.0, 200.0, None, None])
        self.assertAlmostEqual(s["lines"][1]["yoy"], 0.16)
        for now in ({"Servers": 600, "Office": 215, "XBOX": 110, "Search advertising": 76},          # +26.7%
                    {"Servers": 600, "Office": 230, "XBOX": 170},                                    # two lines in one
                    {"Servers": 600, "Office": 236, "XBOX": 78, "Search advertising": 86}):          # +30%
            self.assertEqual(split(now, before)["yoy_status"], "regrouped", now)

    def test_an_earlier_list_that_does_not_add_up(self):
        """Honeywell after its spin-off: the income statement of the year before was restated, the list was not. The
        business that lost a part would seem to have shrunk by half."""
        now = {"Aerospace": 600, "Materials": 400}
        s = split(now, {"Aerospace": 500, "Materials": 420})                    # 920 against 800
        self.assertEqual((s["status"], s["previous"], s["yoy_status"]), ("ok", "FY2023", "other_total"))
        self.assertEqual([(line["previous"], line["yoy"]) for line in s["lines"]], [(None, None)] * 2)
        self.assertEqual(split(now, {"Aerospace": 400, "Materials": 300})["yoy_status"], "other_total")     # 87.5%
        self.assertEqual(split(now, {"Aerospace": 400, "Materials": 320})["yoy_status"], "ok")              # 90%
        # a list of a year without an income statement cannot be checked
        s = split(now, {"Aerospace": 500, "Materials": 300}, INCOME[:1])
        self.assertEqual((s["status"], s["previous"], s["yoy_status"]), ("ok", None, "no_list"))

    def test_amounts_below_zero_have_no_growth(self):
        s = split({"Cloud": 1040, "Eliminations": -40, "Hedging": -10, "Rest": 10},
                  {"Cloud": 830, "Eliminations": -20, "Hedging": 5, "Rest": -15})
        self.assertEqual([(line["name"], line["previous"]) for line in s["lines"]],
                         [("Cloud", 830.0), ("Eliminations", -20.0), ("Hedging", 5.0), ("Rest", -15.0)])
        self.assertEqual([line["yoy"] is None for line in s["lines"]], [False, True, True, True])
        self.assertAlmostEqual(s["lines"][1]["share"], -0.04)


class Names(unittest.TestCase):
    def test_lines(self):
        for given, want in (("H U M I R A", "HUMIRA"), ("Google Cloud Segment", "Google Cloud"),
                            ("Data Center [Member]", "Data Center"), ("Cloud (Segment)", "Cloud"),
                            ("Search And Other", "Search and Other"), ("i Phone", "i Phone"),
                            ("Food | Beverage", "Food / Beverage"), ("  Ads   Business ", "Ads Business")):
            self.assertEqual(S.line_name(given, False), want)

    def test_regions(self):
        for given, want in (("UNITED STATES", "United States"), ("EMEA", "EMEA"), ("Korea, Republic of", "South Korea"),
                            ("TAIWAN, PROVINCE OF CHINA", "Taiwan"), ("Non-US", "Outside the US"),
                            ("Europe/Middle East/Africa", "EMEA"), ("Rest Of The World", "Rest of the World"),
                            ("U S", "US"), ("EUROPE EXCLUDING UK", "Europe Excluding UK"),
                            ("Asia Pacific Segment", "Asia Pacific")):
            self.assertEqual(S.line_name(given, True), want)
        self.assertEqual(S.line_name("UNITED STATES", False), "UNITED STATES")      # a business may be a brand

    def test_two_names_of_one_line_are_added(self):
        s = split({"Cloud Segment": 100, "Cloud [Member]": 500, "Ads": 400})
        self.assertEqual([(line["name"], line["revenue"]) for line in s["lines"]], [("Cloud", 600.0), ("Ads", 400.0)])
        # one that adds up to nothing is no line, in the year before as well
        nothing = {"Cloud Segment": 5, "Cloud [Member]": -5, "Ads": 700, "Search": 100}
        s = split({"Search Ads": 700, "Search": 300}, nothing)
        self.assertEqual((s["yoy_status"], names(s)), ("ok", ["Search Ads", "Search"]))


class Splits(unittest.TestCase):
    def test_both_at_the_rate_of_the_statements(self):
        business = [listed(2024, {"Wafers": 900, "Other": 100}), listed(2023, {"Wafers": 720, "Other": 80})]
        region = [listed(2024, {"NORTH AMERICA": 700, "Taiwan": 300})]
        s = S.splits(business, region, INCOME, rate=0.25)
        self.assertEqual([(x["revenue"], x["previous"]) for x in s["business"]["lines"]],
                         [(225.0, 180.0), (25.0, 20.0)])
        self.assertAlmostEqual(s["business"]["lines"][0]["yoy"], 0.25)
        self.assertAlmostEqual(s["business"]["lines"][0]["share"], 0.90)
        self.assertEqual([(x["name"], x["revenue"], x["previous"]) for x in s["region"]["lines"]],
                         [("North America", 175.0, None), ("Taiwan", 75.0, None)])

    def test_a_region_list_that_repeats_the_businesses(self):
        lists = [listed(2024, {"CABLE": 600, "Theme Parks Segment": 400})]
        s = S.splits(lists, [listed(2024, {"Cable": 600, "Theme Parks": 400})], INCOME, lender=True)
        self.assertEqual((s["business"]["status"], s["region"]["status"]), ("ok", "same_as_business"))
        self.assertEqual([S.splits(None, [], INCOME)[k]["status"] for k in ("business", "region")], ["unavailable"] * 2)


if __name__ == "__main__":
    unittest.main()

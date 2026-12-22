# Metrics reference

How `analyze.py` computes each figure of the report and of the fa-2.0 document, the conventions behind the
standard models, and when a measure misleads. Since v2.0 the skill gives facts only: no score, no thresholds for
good or bad, no price levels or price ranges (section 12 says where the fundamental score's rules went). Read every
figure against the company's own history, its peers and its industry.

## Contents
1. Growth
2. Profitability & returns
3. Balance sheet & liquidity
4. Cash flow quality & capital allocation
5. Valuation multiples and their history
6. Quality scores (Piotroski, Altman)
7. DCF and reverse DCF (rate-linked discount rate)
8. Forward multiples and their 3-year distribution
9. Industry, sector and rates context
10. Company types (measures that do not apply)
11. Known approximations in the script
12. Fundamental score (moved to the decision engine)

---

## 1. Growth

| Metric | Formula | Notes |
|---|---|---|
| YoY growth | this year / last year - 1 | Shown as n/a when the prior value is zero or negative |
| CAGR | (last / first)^(1/years) - 1 | n/a if either end is <= 0; years = the fiscal years shown - 1 |

EPS growing faster than revenue comes from a wider net margin, a falling share count, or both; the margins and the
share count rows show which. Acquisitions add revenue that is not organic growth; a jump in goodwill & intangibles
marks one.

**The last quarters** (`quarters`, `scripts/history.py`): the last 8 interim statements (half-years for a company that
reports every six months), each figure worked out as for a fiscal year; YoY is against the same quarter a year before.
- Announced EPS and revenue and the analysts' averages for them come from FMP's earnings calendar: the row dated 5 to
  95 days after the quarter's end. They are on the basis the company announces and analysts forecast, often before
  stock-based compensation and one-time items, so they compare with each other and not with the statements. For an ADR
  FMP gives them in the price currency at the rate of that day, while the statements are converted at today's.
- A quarter's announced EPS is said to include items outside operating income when it equals the diluted EPS, is more
  than 10% off the analysts' average, and those items were more than 15% of the quarter's pre-tax profit.
- Revenue "changed abruptly" when its YoY is below -20%, or more than 40 points above the quarter before.
- `sum_gaps`: fiscal years whose quarters add up to another figure than the annual statement: revenue more than 2%
  off; operating income, net income or free cash flow more than 10% off and by more than 1% of the revenue. One of the
  two was restated (after a spin-off, as at Honeywell), or FMP counts an item in one of them alone. The quarters of a
  year whose revenue differs have no YoY.
- `withheld`: gross margin is left out, here and in the long record, when it moves by more than 10 points from one
  period to the next and by more than 10 points more than the operating margin does in the same direction: FMP then
  counts some costs as cost of sales in one of them and not in the other (Oracle, Verizon, Unilever; 24 of 105 large
  companies checked in December 2026).

**The long record** (`long_history`): up to 11 fiscal years, at least 7 and at least 2 more than the main tables have.
It goes back until a year is missing, or has another length or reporting currency, or no revenue. EPS and shares go
back only to the year (`per_share_from`) from which each year's diluted shares are 0.55 to 1.8 times the next year's:
a larger step is a listing, a merger or a split FMP did not adjust for. The DCF's default growth stays the main
tables' CAGR.

**Revenue by business and by region** (`segments`, `scripts/segments.py`): FMP's `revenue-product-segmentation` and
`revenue-geographic-segmentation`, which it reads out of the tagged tables of each annual report. A list is only used
when its lines add up to the revenue of the year (a lender's: after its interest expense); `status` says what it is:
- `ok`: within 2% of the revenue, or at least 90% of it, with a row for the rest. A line that repeats others ("Non-US"
  beside the regions) is taken out when it is what the list has too much;
- `partial` (less than 90%), `overlap` (more than 102%), `one_line`, `stale` (more than a fiscal year behind),
  `same_as_business` (the regions repeat the businesses) or `unavailable`: no lines.

`yoy_status` says why the lines have no growth: `no_list` (FMP has none of the year before), `other_total` (that list
does not add up to its year's revenue, for example after a spin-off, when only the income statement was restated) or
`regrouped` (more than 10% of the revenue is in lines that have no counterpart in the other year; when only names have
changed, as many lines gone as new and of about the same size, the other lines keep their growth). The names are the
filing's as FMP gives them. A quarter's split, and the profit of each segment, are in the notes of the 10-Q
(`scripts/filings.py`).

**The next report and the filings** (`next_report`, `filings`): the next report is the first date from today on in
FMP's calendar, which can move until the company confirms it. The analysts' revenue is left out when the revenue the
company announced for past quarters is not near its statements' (another basis or unit). The filings are the newest
10-K, 20-F or 40-F and the newest 10-Q after it in FMP's list of the last 400 days, and the 8-K or 6-K made from one
day before to three days after the latest report (its index page, where the press release is exhibit 99); there is no
such link when a 10-Q or annual report more than 80 days later shows that FMP's calendar has missed a report.

## 2. Profitability & returns

| Metric | Formula |
|---|---|
| EBIT | operating income |
| EBITDA | operating income + depreciation & amortization (D&A) |
| Items outside operating income | pre-tax income + interest expense - operating income |
| Gross / operating / net / EBITDA / FCF margin | item / revenue |
| R&D % revenue | R&D expense / revenue |
| ROE | net income / average shareholders' equity (n/a if equity <= 0) |
| ROA | net income / average total assets |
| ROIC | operating income x (1 - effective tax rate) / average invested capital |
| Invested capital | total debt + shareholders' equity - cash & short-term investments |

Effective tax rate = tax / pre-tax income (`metrics.effective_tax_rate`). 21% is used instead when the rate is outside
0-50% (a one-time tax item) or there is no pre-tax profit. The averages use this year's and last year's balance (the
first year shown, and the TTM, use one balance).

**EBITDA is worked out from operating income, not taken from FMP.** FMP's own `ebit` and `ebitda` fields start from
pre-tax income, so they also hold gains and losses on investments, interest income and one-time payments, and so do
FMP's ready-made ratios (Alphabet's twelve months to September 2026: 318.7B in FMP's field, 185.0B from operations).
- D&A is the income statement's figure, or the cash flow statement's where that one is 0 or missing; the TTM adds each
  quarter's own.
- Media companies (FMP's Entertainment and Broadcasting industries): FMP's D&A also holds the amortization of films,
  series and programmes, which is their running cost (98% of Netflix's). The company's own cash flow statement
  (`cash-flow-statement-as-reported`) gives the two lines apart; when they add up to FMP's figure, EBITDA takes only
  the first and `content_amortization` holds the second. A period whose own statement lacks the line is split like the
  latest one that has it. Nothing is taken out for a company that gives no such line, or that FMP files under another
  industry (Amazon, Sony, Bilibili).
- D&A that FMP does not have for the last fiscal year or for a quarter of the TTM is taken from the fiscal year before
  (`data_quality.borrowed_depreciation`); not for a media company.
- A financial company keeps FMP's EBIT and EBITDA: its operating income is after interest expense, which is its cost
  of sales.

- ROE rises with leverage and with buybacks that shrink equity; ROIC counts debt and equity together, so leverage
  moves it less.
- A net-cash company can show an extreme ROIC because its invested capital is tiny; that is real but sensitive to
  small changes in that capital.
- Margins differ widely by industry (software runs far higher gross margins than retail or distribution), so set
  them against the peers and the company's own history.

## 3. Balance sheet & liquidity

| Metric | Formula | Notes |
|---|---|---|
| Net debt | total debt - cash & ST investments | negative = net cash; the debt holds all leases (the DCF leaves the operating ones out: section 7) |
| Net debt / EBITDA | | n/a when EBITDA <= 0; utilities and REITs typically carry more |
| Debt / equity | total debt / equity | n/a when equity <= 0 |
| Current ratio | current assets / current liabilities | below 1 is common where customers pay before suppliers are paid (fast inventory turns) |
| Quick ratio | (current assets - inventory) / current liabilities | |
| Interest coverage | EBIT (operating income) / interest expense | n/a without interest expense |

Negative equity comes either from buybacks (which reduce equity) or from accumulated losses; retained earnings and
the buyback history show which.

## 4. Cash flow quality & capital allocation

| Metric | Formula | Notes |
|---|---|---|
| FCF | operating cash flow - capex | |
| FCF / net income | | above 1: cash earnings exceed reported ones; below 1: part of the profit did not turn into cash |
| Capex % revenue | | low for asset-light businesses, high for manufacturing and telecom |
| Stock comp % revenue | | a non-cash cost that dilutes shareholders; FCF does not deduct it, the DCF does (section 7) |
| Share count YoY | diluted weighted shares | falling = net buybacks; rising = net issuance |
| Shareholder yield | (dividends + buybacks - stock issued) / market cap | n/a without a cash flow statement |

Reported and cash earnings drift apart when receivables or inventory grow faster than revenue, when capex runs
above depreciation, or when charges called one-off recur; the FCF / net income row shows the gap year by year.

## 5. Valuation multiples and their history

| Multiple | Formula |
|---|---|
| P/E | market cap / net income (only when NI > 0) |
| P/E on operating profit | market cap / ((operating income - interest expense) x (1 - tax rate) - minority interests' part of the profit) |
| P/S | market cap / revenue |
| P/B | market cap / shareholders' equity |
| EV | market cap + total debt - cash & ST investments + minority interest |
| EV/EBITDA, EV/Sales | EV / item |
| P/FCF, FCF yield | market cap / FCF, FCF / market cap |
| Earnings yield, dividend yield | net income / market cap, dividends paid / market cap |

- **Items outside operating income and the P/E.** Net income also holds gains and losses on investments, a share in
  other companies' profits, interest income and one-time payments, so a P/E on it can look low (or high) for a reason
  that has nothing to do with the business or will not repeat. When these items are more than 15% of the pre-tax profit
  of the period the valuation uses, either way (`metrics.non_operating_share`), the report shows the P/E on operating
  profit beside the P/E and says how large they were; fa-2.0 always has it (`pe_operating`: now, history and against
  the own history). The tax rate is the one of section 2. The minority interests' part is pre-tax income - tax + the
  result of discontinued operations - net income.
  - The note does not tell a gain that comes back every year (interest on a large cash balance, Coca-Cola's share in
    its bottlers' profits) from a one-time one, and it does not see a one-time item booked inside operating income (a
    restructuring charge, an impairment) or a one-time tax item on its own.
  - The items stay in net income, EPS and ROE, and a cash one stays in FCF and the DCF's starting cash flow.
- "Now" uses TTM fundamentals when quarterly data is available, otherwise the last fiscal year (the Data basis line
  says which), with today's price and market cap.
- "History" values use the closing price on each fiscal-year-end date with that year's numbers (market cap = that
  price x that year's diluted shares). Median and range use the positive values; "Now vs median" = now / median - 1.
  With 5 years of data this is a coarse range, not a precise percentile.
- The history is marked not comparable when the share counts do not match today's basis or the price history has a
  one-day jump: the checks of section 8, run over every fiscal year shown.
- Statements in another currency than the price (most ADRs: TSM in TWD, NVO in DKK, BTI in GBP): every amount, the
  TTM, the analysts' figures and the peers' statements are converted to the price currency at today's rate (FMP's
  forex quote, e.g. `TWDUSD`, or the inverse pair), so growth rates stay growth in the reporting currency. The
  analysts' figures are converted when they are in the reporting currency, judged by how they compare with the
  reported years, the amounts and the EPS apart (FMP gives most companies' in the reporting currency, but Alibaba's
  EPS in dollars per ADR beside revenue in yuan). For the
  history each close is restated by today's rate / that day's rate, so each fiscal-year-end multiple uses that day's
  rate; the history's `price` stays the quoted close (`data_quality.fx`; `history` is false when FMP has no daily
  rates and today's rate is used throughout). The reporting currency is the latest fiscal year's: older years a
  company reported in another currency are not converted. Without a rate nothing that mixes the two currencies is
  computed: the multiples, yields, history, forward multiples, DCF and Altman Z (Z'' does not use the price) are null
  and `data_quality.currency_mismatch` says why (status `no_fx_rate`).
- Earnings multiples above ~60x often come from depressed earnings; P/S and EV/Sales do not depend on earnings.

## 6. Quality scores

**Piotroski F-score** (latest fiscal year vs prior; 1 point each):
1. ROA > 0  2. Operating cash flow > 0  3. ROA improved  4. Cash flow > net income
5. Long-term debt / assets fell  6. Current ratio improved  7. No net share dilution (diluted shares up 0.5% at most)
8. Gross margin improved  9. Asset turnover improved.
ROA and asset turnover use the total assets at the start of the year. The score counts the tests that pass out of
the tests that have data (the report prints both). It measures *change* on the year before, so a company whose
levels hold steady fails the "improved" tests.

**Altman Z (original, manufacturers):** 1.2 WC/TA + 1.4 RE/TA + 3.3 EBIT/TA + 0.6 MVE/TL + 1.0 Sales/TA.
Zones: >2.99 safe, 1.81-2.99 grey, <1.81 distress.
**Z'' (non-manufacturers / services):** 6.56 WC/TA + 3.26 RE/TA + 6.72 EBIT/TA + 1.05 BookEquity/TL.
Zones: >2.6 safe, 1.1-2.6 grey, <1.1 distress.
The zones are Altman's published cut-offs. MVE is today's market cap; the other items are the latest fiscal
year's. Z'' is Altman's version for non-manufacturers and services: it drops sales / assets and uses book equity
instead of market value; the report shows both. Neither was built for banks or insurers, and fa-2.0 marks Altman
not meaningful for every company type except general, and for an industrial company with a captive finance arm
(section 10). Large buybacks can push retained earnings
negative, which lowers both scores while the cash flows stay the same.

## 7. DCF and reverse DCF

Model: a starting cash flow grows at `g` for years 1-5, fades linearly to terminal growth over years 6-10, then a
Gordon-growth terminal value. Net debt, the minority interests and the preferred stock come off that sum, and the rest
is divided by the shares. All of it is of the valuation basis period (TTM or the latest fiscal year).

**The starting cash flow** is the period's free cash flow with three changes. The report prints each of them, and
fa-2.0 has them in `models.dcf.cash_flow`:
- **Capex at its average share of revenue**: + (the period's capex % revenue - its average over the fiscal years
  shown) x revenue. The model takes its first year as the normal level, so it would carry a peak in capex on for ever
  (Alphabet: 33.9% of revenue in the twelve months to September 2026, 13.8% on average in FY2021-FY2025). It works both
  ways: TSMC now spends less of its revenue than on average, which lowers its start. The figures cannot tell whether a
  new level will last, so the report also gives the value and the implied growth at the period's own capex
  (`models.dcf.at_current_capex`).
- **Stock-based compensation** comes off: a cost that free cash flow leaves out. FMP gives none for about a fifth of
  large companies (AT&T, Walmart, Novo Nordisk): the report then says so and nothing comes off.
- **Net interest goes back in**: + (interest expense - interest income) x (1 - the tax rate of section 2). Free cash
  flow is after interest, and net debt, which stands for it, comes off the value, so it would count twice. Interest
  income counts up to the 10-year Treasury yield + 1 point on cash and long-term investments (4% + 1 point without
  Treasury data): FMP also puts paper gains, one-time fees and other finance income there (Alibaba, Netflix, Novo
  Nordisk).

`--fcf-base latest` leaves out the first change; `--fcf-base avg3` does too, and averages the rest over the last 3
fiscal years.

**From the business to its shares** (`models.dcf.bridge`):
- Net debt is taken **without the operating leases**, whose rent is in the cash flow already. FMP's total debt holds
  operating and finance leases in one figure; the company's own balance sheet (`balance-sheet-statement-as-reported`:
  the newest one up to the period's end, at most 400 days before it) tells them apart. Where that gives no liability
  the right-of-use asset stands in (Amazon); without such a balance sheet all leases stay in. They also do under IFRS,
  which many foreign companies use: it knows no operating leases for a tenant, and free cash flow is before the
  payments.
- Minority interests and preferred stock come off at book value.
- The shares are the larger of market cap / price and the period's diluted average, so that options and convertible
  bonds count. A diluted average more than 1.5 times today's count is on another basis and is not used.
- Long-term investments are listed, with their amount per share, but not counted: bonds that could be sold like cash
  (Apple) and stakes in other companies (Alphabet) are one figure in FMP.

Defaults: terminal growth 2.5%, `g` = historical revenue CAGR clamped to 0-15% (5% without a usable revenue history),
and a rate-linked discount rate (CAPM):

    discount = 10Y Treasury yield + beta x US equity risk premium, kept within 7-13%,
               rounded to 0.1%

- 10Y yield: latest `treasury-rates` row (its date is printed). Beta: the FMP profile (1.0 if
  missing or not positive). Risk premium: FMP `market-risk-premium`, United States
  `totalEquityRiskPremium` (recently around 4-5%).
- Example: 10Y 5.19% + 1.2 x 4.46% = 10.54%, used as 10.5%. When the 10-year moves 1 point, the
  default discount rate moves 1 point too, unless it sits at the 7% floor or the 13% cap (at a 10Y
  of 5.19% and an ERP of 4.46%, roughly beta below 0.4 or above 1.75), where it moves partly or not
  at all; the DCF table says when the rate was capped. Long-duration (high-growth, low current
  FCF) valuations move most.
- If either input is unavailable the script falls back to a fixed 9% and says so; `--no-market`
  also uses 9%.
- CAPM is a convention, not a fact. Beta is noisy (measured on past prices) and ignores
  leverage changes and business shifts. Override with `--discount` when it misstates risk.
- CAPM gives a cost of equity, while the DCF discounts free cash flow to the whole firm. For
  companies with little debt the two are close; for heavily indebted ones the blended cost of
  capital (WACC) is lower, so consider a lower `--discount` and say so.

Choosing a discount rate by hand (rough guide): very stable mega-cap 7.5-8.5%; typical large cap
8.5-10%; cyclical, levered or small cap 10-12%+; add roughly the change in the 10-year yield
when rates have moved a lot. Terminal growth should not exceed long-run nominal GDP (about 2-3%)
and must stay below the discount rate.

The output:
- Value per share for the base case, and the range: the lowest and highest values of the grid cells within 1
  point of the base discount rate and 2 points of the base growth. The value at the period's own capex stands beside
  them: when the two are far apart, the capex assumption matters more than the discount rate or the growth.
- Sensitivity grid: discount rates from 2 points below to 2 points above the base in 1-point steps (leaving out any
  rate not more than 0.5 point above the terminal growth) against growth for years 1-5 from 4 points below to 4
  points above the base in 2-point steps.
- If terminal value is >75% of the total, the result is dominated by far-future assumptions; the grid shows how
  much the value moves with its two main inputs, so report the range with the base case.
- Reverse DCF: the growth `g` for years 1-5 at which the model's value per share equals today's price, with the same
  starting cash flow, discount rate, fade and terminal growth. It is searched between -50% and +100% a year; outside
  that range the report says so. It states what the price assumes; set it beside the historical revenue / FCF growth
  and the analysts' revenue growth as facts.
- No DCF when the starting cash flow is not positive (the report still prints its steps) or FMP has no free cash flow
  for the period, for a financial company or an industrial company with a captive finance arm (section 10), or when the
  statements are in another currency and FMP has no exchange rate (section 5);
  a value per share that is not positive means net debt exceeds the discounted cash flows. fa-2.0 status codes:
  `fcf_not_positive`, `fcf_missing`, `skipped_financial`, `skipped_captive_finance`, `no_fx_rate`, `invalid_inputs`
  (the discount rate must exceed the terminal growth), `value_not_positive`; for the reverse DCF `below_range`,
  `above_range`,
  `not_computable` and `no_dcf`.
- The value is the model's output for these inputs, not a fair value or a target; the report never sets it against
  the price.

## 8. Forward multiples and their 3-year distribution

The report's "Forward multiples" section and fa-2.0's `valuation.forward` and `valuation.forward_band`. They are
statistics of the multiples: the skill never turns them into prices.

**Forward multiples now** (FMP `analyst-estimates`):
- Forward P/E on each of the next two fiscal years' consensus EPS: price / that year's average EPS estimate (years
  that have not ended; a year that has ended but is not reported yet is listed in the consensus, not used here).
- Forward P/E on next-12-month (NTM) EPS: price / NTM EPS. NTM EPS = w x EPS of the fiscal year in progress +
  (1 - w) x EPS of the following year, w = days left in the year in progress / 365.25 (the report prints the
  weights).
- Forward EV/EBITDA on NTM EBITDA, blended the same way from the analysts' `ebitdaAvg` (not for financial
  companies): EV = today's market cap + net debt + minority interest of the valuation basis period.

**The 3-year distribution:**
- Forward P/E is computed for every trading day of the last 3 years: close / NTM EPS of that day. Years
  already reported use the EPS the company delivered, so the history shows what the market paid for those earnings;
  other years use the analysts' average. Days where either year's EPS is <= 0 are left out; at least 120 usable
  trading days (about 6 months) are needed.
- Which delivered EPS (`forward_band.eps_history`): analysts forecast an adjusted EPS for most companies (Broadcom's
  FY2026: 11.72 adjusted, 9.31 diluted), so today's multiple, on their figures, only compares with a history on the
  same basis.
  - Basis `analysts`: the quarterly EPS the company announced (`earnings`, FMP's earnings calendar), the four quarters
    (or two half-years) of each fiscal year added up. It is used when every fiscal year in the window has its quarters
    and the last one's sum is within 10% of the analysts' figure for that year.
  - Otherwise basis `reported`, diluted EPS from the income statement, and `reason` says why: `other_currency` (the
    company reports in another currency than its price; FMP does not say which one the list is in), `no_announcements`,
    `quarters_missing`, `no_estimate` (no analysts' figure for the last reported year) or `off_estimate` (more than 10%
    off).
- Forward EV/EBITDA is computed the same way, with EV = close x diluted shares + net debt + minority interest of the
  latest fiscal year that had ended by that day, and NTM EBITDA (operating income + D&A once reported, else FMP
  `ebitdaAvg`). When the analysts' EBITDA for the last reported year is more than 25% off the company's, it measures
  something else (before stock-based compensation, or before content amortization) and there is no distribution
  (status `other_basis`; 33 of 105 large companies checked in December 2026). Today's forward EV/EBITDA is still shown,
  on the analysts' EBITDA, so it does not compare with the EV/EBITDA of section 5 either.
- Percentiles: the 10th, 25th, 50th (median), 75th and 90th of the daily values, by linear interpolation between
  the sorted values (Python `statistics.quantiles(values, n=20, method="inclusive")`, the same as Excel's
  PERCENTILE.INC). Today's percentile = the share of the days whose value is at or below today's; the report says
  "below every day" at 0 and "above every day" at 1. The trading days counted and the first and last date are
  printed.
- Why NTM and not one fiscal year: with a single year's EPS the multiple jumps down at every fiscal
  year end and drifts up through the year (the price looks a year ahead, the denominator does not).
  For a company growing EPS 70% a year that sawtooth spans ~1.7x, so the percentiles would mix early-year
  and late-year multiples. NTM blending is how published forward P/E histories (FactSet, Bloomberg "BF") are built.
- Why forward and not trailing P/E: for a fast grower the trailing P/E is inflated by earnings
  that lag the price (in 2023 NVDA often traded above 100x trailing earnings but below 45x the
  earnings it delivered that fiscal year).
- Why 3 years: it reflects the current rate and growth regime and keeps one old earnings trough
  from dominating the percentiles.
- Caveats: the distribution is the company's own recent history, not a forecast; a business whose growth or risk
  has changed trades on another multiple (forward P/E rises with expected growth and falls with risk, leverage and
  rates). When the history uses diluted EPS, the report notes a gap above 5% between FMP's estimate row for the last
  reported year and the diluted EPS (the estimates may be adjusted, non-GAAP); for EBITDA it notes a gap above 10%.
  An EPS the company announced is still the company's own choice of what to leave out. For REITs net income is after
  property depreciation (P/E is marked not meaningful, section 10); for cyclicals, earnings at a peak or trough move
  the multiple the opposite way to the price.
- Checks: no distribution when the share counts do not match today's basis, that is when the diluted share count
  moves outside 0.55x-1.8x between two fiscal years in the window (a split the statements do not reflect) or
  between the latest fiscal year and today's market cap / price (an ADR ratio, several share classes), or when the
  price history has a one-day fall of more than 50% or rise of more than 100% (possibly an unadjusted split).
  Steady issuance or buybacks do not count, since each year's multiple uses its own share count. The same checks
  over every fiscal year shown decide whether the fiscal-year-end history of section 5 is comparable.
- fa-2.0 status codes (`forward_band.status`): `ok`, `no_estimates` (it needs the estimates of the current and the
  next fiscal year), `share_basis`, `price_jump`, `no_fx_rate` (statements in another currency and no exchange
  rate), `short_history`; for each multiple also `now_not_positive` (the distribution exists but today's NTM figure
  is not positive), `not_applicable` (EV multiples for a financial company or one with a captive finance arm, or no
  net debt or share count), `ebitda_not_positive` and `other_basis` (EV/EBITDA only, see above).

## 9. Industry, sector and rates context

**Industry / sector P/E** (FMP `historical-industry-pe`, `historical-sector-pe`):
- An aggregate P/E of the companies in that group listed on one exchange (the company's own
  exchange, e.g. NASDAQ; the report names it), daily. It is not a market-cap-weighted index:
  small or loss-making members can push it around, so it often differs from S&P 500 sector P/Es
  quoted elsewhere (FactSet, for example, uses forward earnings).
- "Percentile in hist." = share of daily readings in the available history (up to 5 years) at or
  below today's.
- "Now" shows "negative" when the group is loss-making in aggregate (its P/E is below zero), and
  "n/a (last DATE)" when FMP has no reading in the last 10 days; history uses positive readings only. "1y ago" is
  the reading on or just before the same day a year earlier.
- Company vs industry premium = company P/E / group P/E - 1, on the company's current P/E (TTM where available).
  Company history in the same table uses fiscal-year-end P/Es, so it has far fewer points.

**Industry / sector returns** (only with `--macro`, and in `macro.py --sectors`; FMP `historical-*-performance`):
FMP gives the equal-weighted average daily % change of the group; the script compounds it into 1M / 3M / YTD / 1Y
returns (30 and 91 days back, from the last year end, 365 days back). Equal weighting means a group can lag SPY
simply because its mega-caps outperformed.

**Treasury curve** (`treasury-rates`, yields in % converted to fractions):
- 10Y-2Y and 10Y-3M spreads below zero = an inverted curve. Inversions have preceded most US
  recessions, with long and variable lags; the re-steepening after an inversion has often come
  closer to the downturn. Treat it as background, not a signal.
- Rate sensitivity by business: long-duration growth stocks (high P/E, low FCF yield) to the 10Y;
  banks' net interest margin to the curve's slope; REITs, homebuilders and utilities to long
  yields and mortgage rates; companies with floating-rate or near-term maturing debt to
  short-term rates (check interest coverage and net debt/EBITDA).

**Inflation and Fed data** (economic calendar): actual vs consensus vs previous for CPI, PPI and
PCE (headline and core), payrolls, GDP and Fed rate decisions. When PPI runs above CPI, input costs are rising
faster than consumer prices; the gross-margin trend shows whether a company passed them on.
`economic-indicators` CPI is the index level (1982-84 = 100), so it only gives month-on-month.

**S&P 500 earnings and valuation** (FactSet Earnings Insight tables, `scripts/factset.py`):
- FactSet's figures as published: blended (mid-season: actuals plus estimates) or estimated EPS and revenue growth
  of the headline quarter, net margin, next quarter's and both calendar years' EPS growth, forward 12-month P/E
  with its 5- and 10-year averages, trailing 12-month P/E, the share of reported companies beating EPS and revenue
  estimates, and the count of negative and positive EPS guidance. Each issue uses an S&P 500 close from shortly
  before it: usually the trading day before, sometimes earlier in the week. The script finds that day among FMP's
  daily closes of `^GSPC` in the 7 days up to the issue (the closes agree to the cent), and says when none matches.
- Change = this issue minus the previous one, in points for percentages and P/E; the close's change is in %.
- Estimates worked out by the script (not FactSet's):
  - Next-12-month EPS = FactSet's close / forward 12-month P/E.
  - The next 12 months from FactSet's close date d are a time-weighted blend of the current calendar year (CY1)
    and the next (CY2): weight w = days left in CY1 after d / days in CY1. With g = CY2 EPS growth,
    EPS(CY1) = NTM EPS / (w + (1 - w) x (1 + g)) and EPS(CY2) = EPS(CY1) x (1 + g).
  - P/E at FactSet's close and P/E now = the close, or the current level, / each EPS. P/E now assumes the
    estimates have not moved since d.
  - FactSet rounds the P/E and growth to one decimal; the script reports how far that rounding, and a weighting by
    whole months instead of days, move the calendar-year EPS (about 1%). It gives no calendar-year estimate when
    the issue lacks next year's growth or when d falls in a year other than the issue's first calendar year (an
    early-January issue still giving growth for the year just ended); the next-12-month figures need only the close
    and the forward P/E.
  - When FMP's closes cover the week before the issue and none equals FactSet's close, the script says so: the
    table's close is then probably an extraction slip, and every estimate rests on it.
- S&P 500 levels at FactSet's P/Es (the local page's home view only, `ui/price_range.py` `sp500_levels()`; never
  in the report): level = a calendar year's estimated EPS x a forward 12-month P/E from FactSet (the latest
  issue's, its 5- and 10-year averages, and the lowest and highest of the tables' issues; equal ones at one decimal
  share a row), and the reader can add a P/E of their own. A forward P/E is a multiple of the next 12 months'
  earnings, which at the end of CY1 are CY2's, so CY2 EPS x P/E is roughly the level at the end of CY1 at that
  P/E, and CY1 EPS x P/E roughly the level at the start of CY1. Arithmetic, not forecasts; the EPS estimates'
  spread carries over to the levels.
- Sector figures are only those the issue's text names (the highest and lowest growth and P/E, or big revisions),
  so the sector list changes from week to week.

## 10. Company types (measures that do not apply)

`analyze.py` sorts each company by its FMP sector and industry (`company.kind` in fa-2.0). For a type other than
general, the report's "Company type" note names the measures that are not meaningful for it
(`company.not_meaningful`); their values are still computed and shown.

| Type (`company.kind`) | Which companies | Not meaningful | Why |
|---|---|---|---|
| `financial` | the Financial Services sector (except the fee-based companies below), bank, insurance and capital-markets industries, mortgage REITs, and the lenders among credit-services and asset-management companies | gross margin, EV/EBITDA, EV / sales, free cash flow, DCF, Altman Z, current ratio, quick ratio, interest coverage, net debt, net debt / EBITDA, debt / equity, enterprise value, ROIC, Piotroski F-score (for an insurer, interest coverage and debt / equity stay meaningful) | a balance sheet of loans or policies, where debt and cash are the business itself (a lender's interest expense is a cost of sales, deposits are not debt to repay; an insurer's interest expense is on its own notes); no DCF and no forward EV/EBITDA are computed |
| `fee_financial` | exchanges, financial data providers, insurance brokers, and credit-services and asset-management companies that earn fees: interest income at most 15% of revenue (when FMP gives no interest income, receivables under half of total assets) and total liabilities under 90% of total assets (Visa, Mastercard, PayPal, BlackRock, Blackstone; American Express, Capital One, Enova, Apollo and KKR stay `financial`) | Altman Z, current ratio | clearing margin and client money swell current assets and liabilities alike; otherwise analysed like other companies |
| `reit` | REIT industries except mortgage REITs | P/E, Altman Z | net income is after property depreciation, so it understates cash earnings |
| `utility` | the Utilities sector except independent power producers | Altman Z | capex above operating cash flow, funded with debt and new shares, is how the business runs; net debt of 5-6x EBITDA is typical |
| `general` | every other company, including real-estate developers and services firms and independent power producers | - | |

Altman Z is marked not meaningful (`models.altman.status`) for every type except general, and for a captive finance
arm.

Revenue of a financial company (`company.revenue_basis`): FMP gives a bank's revenue gross, interest income plus other
revenue (JPMorgan FY2025: 279.7B), while banks report and analysts forecast revenue net of interest expense
(181.8B). When every fiscal year's revenue is FMP's gross figure (interest income at least 15% of revenue, revenue
at least its interest income, and interest expense), revenue is net of interest expense
(`net_of_interest_expense`), year by year and, for the TTM, quarter by quarter (a quarter FMP gives already net
stays as it is, and one whose interest income FMP gives as 0 is netted like the others); a TTM that cannot be put on
that basis is not used. A company with any year below its interest income (net already, or gross with negative
other revenue: card lenders' payments to retailers, mortgage REITs) keeps FMP's revenue in every year, so the years
stay on one basis. Margins, growth and P/S use the netted revenue. It comes close to what banks report, not exactly
(Morgan Stanley's is about 6% below its reported net revenues).

Captive finance arm (`company.captive_finance`): industrial companies that lend to their customers and dealers (Ford,
GM, Toyota, Honda, Deere, Caterpillar, CNH, PACCAR, Harley-Davidson; `analyze.CAPTIVE_FINANCE`) keep the general
type, but the finance arm's borrowing is in the consolidated debt: net debt, net debt / EBITDA, debt / equity,
interest coverage, enterprise value, the EV multiples, the DCF and Altman Z are listed as not meaningful, and no DCF
and no forward EV/EBITDA are computed. FMP's fields cannot tell these companies apart, so they are listed by ticker.

## 11. Known approximations in the script

- Historical market cap = fiscal-year-end price x that year's weighted diluted shares.
- TTM = sum of the last four quarters (EPS summed; a 16-week quarter, as at Kroger or Costco, included), or of the
  last two half-years for companies that report every six months (FMP lists their half-years as quarters: Rio Tinto,
  BAT, Unilever, Diageo; `periods.ttm_basis`); balance sheet = latest interim period. Interim periods that do not
  add up to twelve consecutive months (a missing quarter), or whose cash-flow statements FMP dates more than 10 days
  away from the income statements, give no TTM. It is used only when the latest interim period ends after the last
  fiscal year. The length of the earliest of the four quarters is not checked.
- FMP can add a quarter's cash flow statement days after its income statement. Until then the TTM is the last twelve
  months that have all three statements, with the balance sheet at their end, and the report says up to when FMP has
  the income statement (`data_quality.cash_flow_awaited`). A fiscal year without its cash flow statement stays the
  last fiscal year: its P/E is there; its free cash flow, the yields on cash flows and the DCF are missing, and its D&A
  is the year before's.
- For about a fifth of large companies FMP counts some costs as cost of sales in one quarter and not in the next
  (section 1). The table of the last quarters leaves gross margin out for them; the TTM's gross profit and gross
  margin in the main tables are still the sum of those quarters.
- Statements are cached for 7 days, but once the company has reported (FMP's earnings calendar) an answer that lacks
  the period reported is asked for again after 6 hours: a quarter counts as lacking when its newest period ended more
  than 95 days before the report, a fiscal year 370.
- FMP fills a field it could not read with 0. Dividends are `commonDividendsPaid`; when FMP gives 0 there, they are
  `netDividendsPaid` less `preferredDividendsPaid` (Realty Income's are only in the second; Boeing's are preferred
  only, so it pays none). A line item that is exactly 0 while
  it is not 0 in the other periods (revenue, net income, EPS, shares, operating cash flow, total assets and
  liabilities, equity, current assets and liabilities, retained earnings) is treated as missing and listed in
  `data_quality.suspect_zeros` and the data notes.
- Currency conversion uses today's exchange rate for every period (section 5), so a statement converted at today's
  rate differs from the dollar figures a company may publish at each period's own rates. It follows the latest
  fiscal year's reporting currency; older years in another one are not converted.
- The forward-multiple distribution uses the EPS / EBITDA delivered for years already reported (hindsight, not what
  analysts expected at the time) and today's analyst averages for the rest; EV uses each year-end's share count and
  net debt.
- Altman Z uses today's market cap with the latest fiscal year's balance sheet.
- Peer table always uses the last fiscal year for every company, this company's own row included, so the rows are
  comparable; it can differ from the "Now" of the valuation section, which uses TTM figures when there are some.
- Automatic peers are FMP's `stock-peers` in its order, without foreign listings (no data on this plan) and the
  company's own other share classes. When fewer than `--max-peers` are left, US-listed companies of the same FMP
  industry worth 0.2 to 5 times as much make up the number, the nearest in market value first (`company-screener`).
  Both lists go by industry label and size, not by business model: name the peers with `--peers` when they do not fit.
- Industry/sector returns compound FMP's equal-weighted average daily change; they ignore dividends
  (so does the company and SPY comparison, which uses closing prices).
- FMP standardizes statements; unusual items (e.g. lease liabilities inside debt, a one-time charge inside
  operating income) can differ from company-reported non-GAAP figures. Verify key numbers against the 10-K when a
  decision depends on them.

## 12. Fundamental score (moved to the decision engine)

Before v2.0 this section held the rules of the skill's own fundamental score. v2.0 computes no score: the score and
its rules moved to the decision engine `investment-final-plan`, which computes it from the fa-2.0 document with a
frozen copy of the skill's last scoring code (`ifp/fundamental_view.py`, rules 1.3). The rules are documented in
[docs/fundamental-score-1.3.md](https://github.com/hulkbai-beep/investment-final-plan/blob/main/docs/fundamental-score-1.3.md),
which holds this section as it was at commit `8c5ceed`; the section numbers in it refer to this file at that commit.

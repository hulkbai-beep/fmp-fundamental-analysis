# FMP Fundamental Analysis (fmp-fundamental-analysis)

[中文](README.md) | **English**

Fundamental analysis of US stocks using Financial Modeling Prep (FMP) data: the facts and the standard models. It works as a Claude skill, and it can also be run directly from the command line or as a local web page.

What it covers:
- Growth: yearly revenue, profit, EPS and FCF, with CAGR
- Recent quarters and the long record: the last 8 quarters, with the EPS and revenue the company announced against what analysts expected; ten years of history; the date of the next report
- Revenue by business and by region, when FMP's list adds up to the company's revenue
- The source: links to the latest 10-K, 10-Q and results release, and on demand the tables in the notes of the 10-K and 10-Q (each segment's profit, backlog, debt by maturity: `scripts/filings.py`)
- Profitability and returns: gross margin, operating margin, ROE, ROIC
- Balance sheet and liquidity: net debt, leverage, current ratio, interest coverage
- Cash flow quality and capital allocation: FCF / net income, stock-based compensation, buybacks, dividends
- Valuation: current multiples against the company's own fiscal-year-end history (5 years by default) and against peers; when gains on investments or one-time items are a large part of the profit, also the P/E on operating profit
- Forward multiples: forward P/E on each of the next two fiscal years' EPS and on next-12-month EPS, forward EV/EBITDA, and the 3-year distribution of the daily forward P/E and EV/EBITDA (10th / 25th / median / 75th / 90th percentile and where today sits in it); statistics only, never turned into prices
- Industry and sector P/E: the company's P/E against its industry's and sector's P/E, and where those sit in their own history
- Quality scores: Piotroski F-score, Altman Z (with the published cut-offs)
- DCF and reverse DCF: capex at its average share of revenue over the fiscal years shown (the result at the latest period's own capex beside it), stock-based compensation deducted, interest and rent counted once; the discount rate is tied to the 10-year Treasury yield by default (CAPM), with a discount rate × growth sensitivity table
- Analyst consensus: EPS, revenue and EBITDA estimates as published
- Rates and macro backdrop (optional): Treasury yield curve, Fed funds rate, the latest readings of CPI / PPI / PCE / payrolls / Fed decisions, the next three weeks' schedule, and the 1-month / 3-month / year-to-date / 1-year returns of the company, its industry and sector against the S&P 500
- S&P 500 earnings and valuation (FactSet Earnings Insight, weekly): forward P/E against its 5- and 10-year averages, earnings growth, beat rates and guidance, the change from the previous issue, and the sectors the issue's text names; every calendar-year P/E at the current S&P 500 level is labelled as an estimate (`scripts/factset.py`, also in the macro dashboard and on the web page's home view)
- One output for other tools: the fa-2.0 document (`--json` / `--facts`), every field described in `contracts/fa-2.0.schema.json`

All calculations are done by the scripts; Claude presents the results. The skill does not say whether to buy or sell, and neither the report nor fa-2.0 gives a score, price target or price range: the decision is yours, or the decision engine's ([investment-final-plan](https://github.com/hulkbai-beep/investment-final-plan), which computes its own fundamental score from fa-2.0). The local web page also draws the share price and the price range each method gives, on the page only (see Option 3).

> This is an analysis tool, not investment advice. Data may contain errors; verify important figures against the company's filings.

---

## What changed in v2.0

v2.0 gives facts and standard models only. Removed, and what replaces it where something does:
- The fundamental score (pillars, label, confidence, caps) and the fa-1.1 contract, with `scripts/score.py`, `scripts/contract.py`, `contracts/fa-1.1.schema.json`, `scripts/score_batch.py` and `references/validation-set.txt`. The score now lives in the decision engine: investment-final-plan, `ifp/fundamental_view.py`, rules 1.3, documented in [docs/fundamental-score-1.3.md](https://github.com/hulkbai-beep/investment-final-plan/blob/main/docs/fundamental-score-1.3.md).
- Price ranges and price levels in the report and fa-2.0 (forward-multiple ranges in prices, the fiscal-year-end price cards, the 52-week range), the volatility ranges (`--iv`), analyst price targets and the margin of safety. The forward multiples and their 3-year distribution remain as statistics (percentiles and today's percentile); the DCF and the reverse DCF remain, with every input, never set against the price in the report. The local web page works out its own price range by method with `ui/price_range.py` (without analyst targets or `--iv`), shown on the page only.
- Insider trades (`scripts/insider.py`, `--no-insider`) and the automated flags, and on the web page the cards of the score and the flags. The page shows the same facts as the report, and on the page only the share price (K-line) chart and the price range.
- Outputs: `--json`, `--facts` and the deprecated `--contract` all write fa-2.0. `python scripts/facts.py SAVED.json [-o OUT.json]` converts a result saved by `--json` of v1.x (it replaces `contract.py SAVED.json --facts`).
- Insider trades and price targets are no longer fetched, and the returns against the industry, sector and S&P 500 and the Treasury curve 3M / 1Y ago come only with `--macro`.

## Folder layout

```
fmp-fundamental-analysis/
├── SKILL.md            # Skill instructions for Claude (workflow, how to present the facts, answer template)
├── README.md           # Usage guide for people (Chinese)
├── README.en.md        # This file: usage guide for people (English)
├── references/
│   └── metrics.md      # How each figure is computed, the standard models, where a measure misleads
├── scripts/
│   ├── fmp_client.py   # FMP API client: connection, cache, rate limiting, plus the check / get commands
│   ├── analyze.py      # Main analysis script: the report on screen, the fa-2.0 document with --json / --facts
│   ├── facts.py        # The fa-2.0 document: statements, ratios, multiples and standard models; converts results saved by v1.x
│   ├── facts_report.py # The report: one fa-2.0 document as markdown (also used by the web page and the decision engine)
│   ├── history.py      # The last quarters against what analysts expected, the long record, the next report's date
│   ├── segments.py     # Revenue by business and by region, checked against the company's revenue
│   ├── filings.py      # Links to the SEC filings, and the tables in the notes of a 10-K, 10-Q or 20-F
│   ├── symbols.py      # Ticker normalisation: BRK.B -> BRK-B, foreign listings refused
│   ├── factset.py      # FactSet Earnings Insight weekly tables: S&P 500 earnings and valuation, the change from the previous issue, P/E estimated at the current level
│   └── macro.py        # Rates, macro and sector data: a standalone macro dashboard, also used by analyze.py
├── contracts/
│   └── fa-2.0.schema.json  # Every field of fa-2.0 (JSON Schema)
├── ui/
│   ├── server.py       # Local web server
│   ├── price_range.py  # The page's price range: worked out from fa-2.0 and the past year's daily closes, shown on the page only
│   ├── index.html      # Web page
│   └── i18n.js         # Chinese/English toggle and translation tables for the web page
└── tests/              # Offline tests, no API key needed: python -m unittest discover -s tests
    ├── fake_fmp.py     # Offline fake FMP data (fourteen made-up companies, listed at its top) for tests and trying the page
    ├── test_cli.py     # Tests of the command line, the converter, the API calls and the web page's answer
    ├── test_facts.py   # Tests of fa-2.0: the schema, no judgement words, results saved by earlier versions convert as before
    ├── test_measures.py  # Tests of the measures and the standard models against figures worked out by hand
    ├── test_history.py # Tests of the last quarters, the long record and the next report
    ├── test_segments.py  # Tests of revenue by business and by region: lists that overlap, lack lines or were renamed
    ├── test_filings.py # Tests of the links to the filings and of the notes reader
    ├── test_corrections.py  # Tests of the cases once computed wrong: currencies, half-yearly reports, lenders, captive finance arms
    ├── test_facts_report.py  # Tests of the report: its sections, the tables as before, no judgement words, a Chinese translation for every text
    ├── test_docs.py    # Tests of these docs against the code: options, file paths, report sections, the two READMEs
    ├── test_page.py    # Static tests of the web page: what the decision engine relies on, its labels, no removed parts
    ├── test_price_range.py  # Tests of the page's price range: the ranges v1.x showed, no price that is not positive
    ├── test_symbols.py # Tests of the ticker normalisation
    ├── test_factset.py # Tests of the FactSet tables (made-up tables): reading, estimates, the previous issue, the note when none are found
    └── data/           # Results and report tables saved by earlier versions, for the tests
```

## Requirements

- Python 3.8 or later, standard library only: **no pip install needed**.
- On Windows the command is usually `python` (use `py` if it is not found); on macOS / Linux use `python3`.

---

## 1. First-time setup

Steps 1-3 below are mostly about Windows; **on a MacBook, go straight to step 4** and follow it step by step.

### 1. Set the API key

The API key is read from the environment variable `FMP_API_KEY`. Do not write it into a file that goes to GitHub.

Windows (PowerShell or CMD):

```bash
setx FMP_API_KEY "your-key"
```

macOS / Linux: add `export FMP_API_KEY="your-key"` to `~/.zshrc` or `~/.bashrc` (detailed Mac steps in step 4).

> `setx` only applies to terminals opened **afterwards**. After setting it, open a new terminal and restart Claude so they can see the new variable.

**In a chat on claude.ai** there are no environment variables to set. The copy you use yourself can bring the key along in a file `fmp_api_key.txt` (next to `SKILL.md`, holding only the key) before you zip and upload it. The scripts read it only when the environment variable is not set.
- The file is in `.gitignore`, so it does not go to GitHub. Do not share a folder, ZIP or skill that holds it: whoever gets it can read the key. If it leaks, get a new key on FMP's website.
- The chat must also be able to reach FMP: on claude.ai, under [Settings > Capabilities](https://claude.ai/settings/capabilities), turn on "Code execution and file creation" and "Allow network egress", add `financialmodelingprep.com` to the allowed domains, then start a new chat.

The scripts connect only to FMP's official API at `https://financialmodelingprep.com`, always with HTTPS certificate verification on; third-party proxies are not supported. `FMP_BASE_URL`, `FMP_TLS_VERIFY`, `FMP_PATH_PREFIX` and `FMP_AUTH_STYLE`, once set for a proxy, are no longer read, so leftovers do no harm.

### 2. Other optional environment variables

| Environment variable | Default | Notes |
|---|---|---|
| `FMP_MAX_PER_MIN` | `280` | Maximum requests per minute |
| `FMP_MAX_WORKERS` | `6` | How many requests run at once. Lower it when FMP often returns 429 or connections fail; `1` sends them one at a time |
| `FMP_TIMEOUT` | `30` | Seconds to wait for each request. Raise to `60` if the network is slow and requests often time out |
| `FMP_CACHE_DIR` | `~/.cache/fmp-fundamentals` | Cache folder |
| `FACTSET_DIR` | not set | The folder holding the two FactSet weekly tables (see below) |

**FactSet weekly tables:** `scripts/factset.py`, the macro dashboard and the web page's home view read the two weekly tables of FactSet Earnings Insight, `index_history.csv` and `sector_history.csv`. The tables are not in this repository: a weekly scheduled task you set up yourself in your Claude project extracts them from the Earnings Insight PDF, and that task is not part of this repository. The columns of `index_history.csv` are the `HEADER` of `tests/test_factset.py`; `sector_history.csv` has one row per issue × sector × metric, with the columns `report_date, quarter, sector, metric, value, extraction`, and `metric` is `eps_growth` (the quarter's EPS growth, in %) or `fwd_pe`. With `FACTSET_DIR` set, that folder is the only one read; without it they read whichever of the Claude project's shared folder `/mnt/project-files/factset` and this folder's `data/factset` has the newer latest issue. The weekly task copies both tables into `data\factset` of the code folder; Claude reads the copy in `~/.claude/skills`, which changes only when you sync the code, so on Windows point it at the code folder's tables:

```powershell
setx FACTSET_DIR "C:\Users\<username>\Documents\claude\fmp-fundamental-analysis\data\factset"
```

`data/` is in `.gitignore`: FactSet's data stays on your own computer and out of the public repository.

### 3. Check the connection

```bash
python scripts/fmp_client.py check
```

It shows the address it connects to (FMP's official API, certificate verified), tests about fifteen single-stock endpoints with AAPL, then tests the sector/industry and macro endpoints (sector performance and P/E, Treasury yields, economic indicators, the economic calendar and so on). Each endpoint shows OK, EMPTY (no data), RESTRICTED (not in your plan) or ERROR. If all single-stock endpoints are OK, setup is done; the sector and macro results tell you which later features your plan supports. With `--peek` (`python scripts/fmp_client.py check --peek`) it also prints the field names and the first and last rows the sector and macro endpoints return, to help diagnose data-format problems.

### 4. Setting up on a MacBook (macOS)

Steps 1-3 above are mostly about Windows. To set everything up from scratch on a Mac, follow these steps. Run the commands in Terminal: press ⌘ + Space and search for "Terminal". macOS uses zsh by default, and its settings file is `~/.zshrc`.

**① Check Python and git**

```bash
python3 --version
git --version
```

Python 3.8 or later is fine. If a window asks to install the "command line developer tools", click Install: it installs both python3 and git. Homebrew works too: `brew install python git`.

**② Download the code**

```bash
mkdir -p ~/Documents/claude
cd ~/Documents/claude
git clone https://github.com/hulkbai-beep/fmp-fundamental-analysis.git
cd fmp-fundamental-analysis
```

If the repository is private, git will ask you to sign in to GitHub. The easiest way is the GitHub CLI: `brew install gh`, then `gh auth login`, then download with `gh repo clone hulkbai-beep/fmp-fundamental-analysis`.

**③ Set the API key**

Open `~/.zshrc` in the nano editor in Terminal, so the key does not end up in your command history. Avoid TextEdit: it can turn the quotes into curly quotes, which breaks the settings:

```bash
nano ~/.zshrc
```

Move to the end of the file with the arrow keys and paste this line, with your real key. Press Ctrl + O and Enter to save, then Ctrl + X to exit:

```bash
export FMP_API_KEY="your-key"
```

Back in Terminal, run `source ~/.zshrc` (or close Terminal and open a new window). Check that it worked (this prints "set", never the key):

```bash
[ -n "$FMP_API_KEY" ] && echo "set" || echo "not set"
```

**④ Check the connection**

```bash
python3 scripts/fmp_client.py check
```

**⑤ Install it as a Claude skill**

```bash
mkdir -p ~/.claude/skills
rsync -a --exclude .git ~/Documents/claude/fmp-fundamental-analysis/ ~/.claude/skills/fmp-fundamental-analysis/
```

When the code changes, run `git pull` in the code folder, then the same `rsync` again. It is the Mac equivalent of robocopy on Windows.

**⑥ Let Claude see the key**

- **Claude Code in Terminal (you type `claude`):** it reads `~/.zshrc`, so step ③ plus a new Terminal window is enough.
- **The Claude desktop app:** an app opened from the Dock or Launchpad may not read `~/.zshrc`. If Claude says `FMP_API_KEY is not set`, also put the values in `~/.claude/settings.json`, then quit the app completely (⌘ + Q) and reopen it:

```json
{
  "env": {
    "FMP_API_KEY": "your-key"
  }
}
```

Open it with `nano ~/.claude/settings.json` (nano creates the file if it does not exist) and save and exit the same way. If the file already has content, merge in just the `"env"` block rather than replacing what is there.

**Other commands on a Mac:** use `python3` wherever this guide says `python`.

---

## 2. Three ways to use it

### Option 1: just ask Claude (recommended)

Once the skill is installed, ask Claude in Chinese or English; there is no need to mention FMP. For example:
- "Analyze AAPL's fundamentals"
- "Is NVDA expensive right now?"
- "Compare the profitability and valuation of MSFT, GOOGL and AMZN"
- "How strong is COST's moat? Is its cash flow quality good?"
- "What are rates and inflation doing right now, and what does that mean for a growth stock like NVDA?"
- "Which sectors have been strong lately? Is tech expensive right now?"
- "How far is the S&P 500's forward P/E above its averages? How fast are earnings growing this quarter?"

Claude runs `analyze.py` and presents the facts following SKILL.md: a summary of the facts, the business, growth, profitability, balance sheet and cash flow, the valuation facts (multiples against their history and the group, forward multiples, DCF and reverse DCF), quality scores, limits of the data and data notes. It does not say whether to buy or sell: asked "is it expensive?", it shows these facts and leaves the decision to you.

**Note: Claude reads the copy of the skill in `~/.claude/skills/fmp-fundamental-analysis/`.** After changing this folder, sync the changes there for them to take effect. On Windows:

```powershell
robocopy C:\Users\<you>\Documents\claude\fmp-fundamental-analysis C:\Users\<you>\.claude\skills\fmp-fundamental-analysis /E /XD .git
```

On a Mac:

```bash
rsync -a --exclude .git ~/Documents/claude/fmp-fundamental-analysis/ ~/.claude/skills/fmp-fundamental-analysis/
```

### Option 2: command line

From this folder:

```bash
python scripts/analyze.py AAPL
```

On a Mac, use `python3 scripts/analyze.py AAPL`.

The report goes to the screen (stdout, markdown) and notes go to stderr. Its parts, in order:
- `# TICKER - Name`, a line with sector / industry, exchange, price, market cap and beta, a "Data basis" line (fiscal years, statement currency, TTM or not, the period the valuation uses, the as-of date; for an ADR reporting in another currency, the currency it was converted from at the exchange rate, and "two half-years" for a company that reports every six months), a "Method version" line (which version of the calculations made the figures), the date of the next report with the analysts' averages for it, links to the SEC filings, a note when FMP does not have the newest cash flow statement yet and, for a financial company, fee-based financial, REIT or utility, a "Company type" note naming the measures that do not apply to it; an industrial company with a captive finance arm (Ford, GM, Toyota, Deere, Caterpillar and others) gets a "Captive finance arm" note
- `## 1. Growth` (with the last 8 quarters, the long record, and revenue by business and by region), `## 2. Profitability & returns`, `## 3. Balance sheet & liquidity`, `## 4. Cash flow quality & capital allocation`
- `## 5. Valuation` (multiples now against their fiscal-year-end history, EV and yields; the P/E on operating profit when items outside operating income are more than 15% of the pre-tax profit), `## 6. Forward multiples` (and their 3-year distribution), `## 7. Industry & sector P/E`, `## 8. Quality scores` (Piotroski, Altman), `## 9. DCF` (with the sensitivity grid and the reverse DCF), `## 10. Analyst consensus`
- `## 11. Peer comparison` (only with peers), `Rates & macro backdrop` (only with `--macro`, numbered after the last section) and `## Data notes`

Common options:

| Option | What it does | When to use it |
|---|---|---|
| `--peers MSFT,GOOGL` | Comparison companies, comma-separated (5 API calls each) | You want specific companies, or the automatic peers are a poor fit |
| `--peers none` | No peer comparison | Saves time and API calls |
| `--max-peers 5` | Maximum number of automatic peers (default 5): FMP's list without foreign listings, topped up with US-listed companies of the same industry and a similar size | |
| `--years 5` | Fiscal years in the main tables (default 5); the long record goes back ten years on its own | |
| `--discount 0.10` | DCF discount rate. Default = 10-year Treasury yield + beta × US equity risk premium, kept within 7%-13%, rounded to 0.1%; 9% when rates data is unavailable | Beta clearly misstates the risk (recent IPO, heavy debt, business in transition) |
| `--growth 0.06` | DCF growth for years 1-5 (default: historical revenue CAGR, clamped to 0-15%) | Past growth is a poor guide (acquisitions, slowdown, company guidance) |
| `--terminal 0.025` | DCF terminal growth (default 0.025) | |
| `--fcf-base latest` | Start the DCF from the latest period's own capex. The default is `usual`: the latest period with capex at its average share of revenue over the fiscal years shown | You take today's level of spending to be the lasting one |
| `--fcf-base avg3` | Start the DCF from the average of the last 3 fiscal years | Cyclical businesses, or a volatile latest year |
| `--no-ttm` | Skip trailing-twelve-month (TTM) data and the table of the last quarters; saves 3 API calls | |
| `--macro` | Add a "Rates & macro backdrop" section to the report (11 more API calls) | You want to see the rates, inflation and Fed backdrop and the returns against the industry, sector and S&P 500 |
| `--no-market` | Skip Treasury, sector and industry data (fixed 9% discount rate, no industry & sector P/E); saves 4 API calls; cannot be combined with `--macro` | Those endpoints fail, or you want the fixed discount rate |
| `--json out.json` | Also save the fa-2.0 document to a file (see below) | You need the numbers, or another tool will read them |
| `--facts out.json` | The same as `--json` (kept because the decision engine passes it) | |
| `--contract out.json` | Deprecated, for one version: writes the fa-2.0 document too, with a note (the fa-1.1 contract was removed) | Only old scripts still pass it |
| `--refresh` | Ignore the cache and fetch again | Data looks stale, or the company reported within the last few hours |

Without peers (`--peers none`) an analysis makes 19 API calls: 16 with `--no-ttm`, 15 with `--no-market`, 30 with `--macro`. Peers add 5 calls each, and finding the automatic peers 1 more, or 2 when FMP's list has too few US-listed companies. A media company (films, series, broadcasting) takes 2 more for its own cash flow statements, and each media peer 1. `--iv` and `--no-insider` are still accepted for one version and ignored (v2.0 has no volatility range and fetches no insider trades); they print a note and are hidden from `--help`.

Example:

```bash
python scripts/analyze.py MSFT --peers GOOGL,AMZN,ORCL --discount 0.085 --fcf-base avg3
```

Rates and macro on their own (not tied to a stock):

```bash
python scripts/macro.py              # Treasury curve, Fed funds, unemployment, CPI, plus the latest key releases and the next three weeks' schedule
python scripts/macro.py --sectors    # Adds sector P/E (vs its own history) and returns (vs the S&P 500)
python scripts/macro.py --events     # Lists every medium- and high-impact US economic event in the window
```

All times are UTC. Sector and industry P/E and returns are FMP's aggregates of one exchange's listed companies (NASDAQ by default), and the returns are equal-weighted averages of daily changes: good for direction and relative position, not the same as S&P 500 sector indexes.

S&P 500 earnings and valuation (from the FactSet Earnings Insight weekly tables; see "Other optional environment variables"):

```bash
python scripts/factset.py              # latest issue vs the previous one, P/E at the current S&P 500 level, the last 8 issues, the sectors the text names
python scripts/factset.py --weeks 12   # more issues in the trend table
python scripts/factset.py --no-price   # no API call: FactSet's own close only
python scripts/factset.py --json fs.json  # also write a JSON file
```

The S&P 500 level takes 2 API calls (the quote of `^GSPC` and its daily closes, which date the close FactSet used). `--price 7297.49 --price-date 2026-11-27` uses a level you give, `--dir D` reads another folder and `--refresh` skips the cache. The next-12-month and calendar-year EPS, the calendar-year P/Es (at FactSet's close and now) and every P/E at the current level are estimates the script works out; FactSet does not publish them, the output labels each one, and `references/metrics.md` section 9 gives the method. Only the forward 12-month P/E at FactSet's close is FactSet's own. The tables also hold FactSet's bottom-up target and the buy / hold / sell split, which are not shown (v2.0 gives no price targets or ratings). The `macro.py` dashboard has the same section before its data notes: `--no-factset` leaves it out, `--factset-dir D` reads another folder.

The tables in the notes of a company's 10-K, 10-Q or 20-F, for what the three statements leave out (each segment's profit, the backlog, debt by maturity, large customers, leases):

```bash
python scripts/filings.py GOOG                     # the filings FMP has the notes of, and the tables of the newest one
python scripts/filings.py GOOG --find backlog      # only the tables with these words, and the rows they are in
python scripts/filings.py GOOG --page 43,66        # these tables in full
python scripts/filings.py GOOG --period 2025-FY    # another filing: 2026-Q3, or 2025-FY for the annual report
```

A filing takes 2 API calls and is then cached for a month; `--refresh` fetches it again. FMP adds the notes some days after the filing, and a company that files a 20-F has one filing a year. Management's discussion and the company's guidance are not in the notes: use the report's links for those. Exit codes: 0 ok; 1 FMP error or nothing found; 2 API-key problem or a usage error.

The fa-2.0 document for other tools:

```bash
python scripts/analyze.py NVDA --json nvda_facts.json      # write it during the analysis (--facts does the same)
python scripts/facts.py nvda_full.json -o nvda_facts.json  # convert a full result saved by --json of v1.x
```

fa-2.0 holds facts only: the statements and standard ratios per fiscal year (and TTM), the last eight quarters with the announced and expected EPS and revenue, the long record, revenue by business and by region, the next report's date, links to the SEC filings, the multiples now, at each fiscal year end and against their own history, the forward multiples and the 3-year distribution of the next-twelve-month multiples, the industry and sector P/E, the analysts' consensus as published, and Piotroski, Altman, a DCF (every input is a field) and the reverse DCF. It has no score, label, flag, price level, price target or margin of safety; those belong to the tool that makes the decision. Per-period data are column arrays lined up with their `period` array; a value that is missing or does not apply is null, and the block's `status` code says why. `contracts/fa-2.0.schema.json` describes every field; 2.x versions only add fields, and `method_version` moves when a formula changes (the list is at the top of `scripts/facts.py`). Each file written prints `(fa-2.0 written to PATH)` on stderr. Exit codes: 0 ok; 1 FMP error, a ticker that cannot be analysed (not a US listing, not covered by the plan, or no data), a `--peers` entry that is not a US ticker (a peer with no data only gets a "no data" row), or an output file that could not be written; 2 API-key problem or a usage error (an unknown option or value, `--macro` with `--no-market`). `facts.py` writes a file that is already fa-2.x back as it is, prints the document to the screen without `-o`, and refuses anything else (such as an fa-1.x contract) with exit code 1.

Tickers: share classes may be typed `BRK.B`, `BRK/B` or `brk b`; they become FMP's `BRK-B` (`scripts/symbols.py`). A foreign exchange suffix (such as `SHOP.TO` or `0700.HK`) is refused with a hint to use the US ticker or ADR.

Raw data from any FMP endpoint the analysis does not cover:

```bash
python scripts/fmp_client.py get key-metrics symbol=AAPL period=annual limit=5
```

### Option 3: local web UI

Start it:

```bash
python ui/server.py
```

On a Mac, use `python3 ui/server.py`, started from a Terminal window where `~/.zshrc` is already set up. Then open **http://127.0.0.1:8765** in a browser; press Ctrl+C to stop. If the port is taken, pick another: `python ui/server.py --port 9000`. After the code is updated, stop it with Ctrl+C and start it again so the page uses the new code.

- **Reads the `FMP_*` variables and `FACTSET_DIR` saved with `setx` at start-up:** even if the terminal was opened before `setx`.
- **The S&P 500 panel on the home view:** before a ticker is entered, the home view shows "S&P 500 earnings & valuation (FactSet Earnings Insight)": the forward P/E with its 5- and 10-year averages, the forward P/E and both calendar years' P/E at the current level (labelled as estimates), the quarter's earnings growth, beat rates and guidance, a chart of the forward P/E, the S&P 500 level at FactSet's forward P/Es, the change from the previous issue, the sectors the text names and the last few issues. The levels take both calendar years' EPS estimates times FactSet's forward P/Es (the latest issue's, the 5- and 10-year averages, and the lowest and highest of the tables' issues), and you can type a P/E of your own; each level is labelled as an estimate, is arithmetic rather than a forecast, and like the share price ranges is shown on the page only, never in `factset.py`'s report (method in `references/metrics.md` section 9). Analyzing a stock folds the panel; click its title to open it again. When no tables are found, the panel lists where it looked.
- **Settings on the page:** ticker, comparison companies, discount rate % (blank = automatic, tied to Treasuries), growth years 1-5 %, terminal growth %, starting cash flow (capex at its average share, capex of the latest period, or the 3-year average), macro backdrop, ignore cache.
- **What the page shows:** the same facts as the report, from the same fa-2.0 document: a header with the company, its price, the day's change and market cap, tiles of key figures, and the report's sections. Data fetched earlier through a third-party proxy gets a notice at the top naming its source.
- **What only the page shows:** the share price over the past year (daily candles with volume, weekly candles when the chart is too narrow, over 3M, 6M, YTD or 1Y; hovering shows a day's open, high, low and close), and the page's "Price range" tab with the "Forward P/E range" tiles in the header. The page's price range goes by method: forward P/E and forward EV/EBITDA (the 25th percentile, median and 75th percentile of the 3-year distribution times the next-12-month estimates now and at each fiscal year end), the DCF, the lowest and highest close of the past 52 weeks, and the range the past year's volatility gives to each fiscal year end. `ui/price_range.py` works them out from fa-2.0 and the daily closes; none is a forecast, and none is written to fa-2.0 or the report. A measure that is not meaningful for the type of company, a forward multiple with no comparable history (the report's section 6 says why), or a price that is not positive, is left out.
- **Chinese / English toggle:** the "EN / 中文" button at the top right switches the page between Chinese and English; Chinese by default, and the browser remembers your last choice. Translation happens only in the web page, so the numbers do not change; industry names and the names of business lines from FMP, and a few economic release names without a translation, stay in English.
- **Links open directly:** for example `http://127.0.0.1:8765/?symbol=NVDA` analyzes NVDA straight away.
- **Local only:** the page listens on 127.0.0.1, so other devices on your network cannot open it.

The page runs the same analysis as `analyze.py` (the same fa-2.0 document and report), and both share the same cache. For the candles the page makes 1 more API call (the past year's daily open, high, low and close); without them it draws the daily closes. Each page load (also a `?symbol=` link) makes up to 2 more API calls for the S&P 500 level (as `factset.py` does).

---

## 3. Cache

- **Location:** `~/.cache/fmp-fundamentals` (on Windows `C:\Users\<username>\.cache\fmp-fundamentals`)
- **Lifetime:** latest quote 1 minute, financial statements 7 days, a filing's notes 30 days, analyst estimates 1 day, price history and sector data 12 hours, Treasury yields and the list of filings 6 hours, economic calendar 3 hours
- **After a report:** once the company has reported, cached statements that lack the new period are asked for again after 6 hours, without `--refresh`
- **Skip the cache:** add `--refresh` on the command line, or tick "Ignore cache" on the web page
- **Clear the cache:**

```bash
python scripts/fmp_client.py clear-cache
```

---

## 4. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `FMP_API_KEY is not set` | The key is not set, or the terminal / Claude was not restarted afterwards. See "Set the API key" |
| `Tunnel connection failed: 403` in a chat on claude.ai | The chat cannot reach FMP: network egress is off, or `financialmodelingprep.com` is not among the allowed domains. See "Set the API key"; after a change, start a new chat |
| `API key problem` / `key rejected` | Wrong or expired key. Set the right key, then open a new terminal / restart Claude. See "Set the API key" |
| `does not cover TICKER` | The plan covers US stocks only. For Hong Kong or mainland China listings, try the US ADR |
| `No profile found for XXX` | Wrong ticker |
| The report shows "Skipped (not in your FMP plan)" | Your plan lacks some endpoints (peers, analyst estimates, quarterly data and so on). The rest of the analysis still works from annual statements |
| The report says "Newest cash flow statement missing" | FMP can add a quarter's cash flow statement days after its income statement. Until then the figures are those of the last complete twelve months; run it again in some days |
| The report has no revenue by business or by region | FMP has no list for the company, or one that is old or does not add up to its revenue: the data notes say which. The notes of the annual report have it, for example `python scripts/filings.py TICKER --find segment --period 2025-FY` |
| The figures Claude gives differ from this folder's | Look at the "Method version" line of the two reports: the lower one, or the one without the line (older than 2.2.0), is an old copy of the skill. Sync `~/.claude/skills` again (see "Option 1"); for a skill uploaded to your Claude account, delete the old one and upload this folder as a ZIP ([how skills are managed](https://support.claude.com/en/articles/12512180-use-skills-in-claude)) |
| Price or market cap looks old | Check where the report's data notes say the price came from: if it says the company profile, the data source gave no latest quote, so add `--refresh` or tick "Ignore cache" on the web page. While the US market is closed the price does not change |
| Windows says `python` is not found | Use `py`, e.g. `py scripts/analyze.py AAPL` |
| A Mac says `command not found: python` | Use `python3` on a Mac |
| On a Mac, Claude says `FMP_API_KEY is not set` although Terminal has it | The Claude desktop app did not read `~/.zshrc`. Also put the key in the `env` block of `~/.claude/settings.json` (step 4 ⑥), then quit the app with ⌘ + Q and reopen it |
| On a Mac, `CERTIFICATE_VERIFY_FAILED` when connecting to FMP's official servers | Python installed from python.org ships without certificates. Open Applications → Python 3.x and double-click `Install Certificates.command` once |
| The home view says "No FactSet tables found", or `factset.py` prints `No FactSet tables found` | The two tables are not where the scripts look. With `FACTSET_DIR` set, that folder is the only one tried: point it at the tables' folder, or remove it. Without it, copy the tables into `data/factset` of the copy you run the script or the page from (see "Other optional environment variables"). After changing the variable, open a new terminal and restart the page |
| The web page does not open / the port is taken | Check that `server.py` is still running, or use another port: `--port 9000` |
| Some metrics show n/a or are meaningless for a financial company or REIT | Expected: gross margin, EV multiples, net debt, interest coverage and DCF do not apply to banks and insurers, and a bank's revenue is net of interest expense. The report's "Company type" note names the measures that do not apply |
| The DCF discount rate says `fixed default` | The Treasury or equity risk premium endpoint returned no data, so the fixed 9% was used this time. Run `fmp_client.py check` to see which endpoint failed |
| The industry row in the industry comparison is n/a | FMP has no aggregate for that industry on that exchange; the sector row and the peer comparison still give a comparison |
| Industry P/E shows `negative` | The industry is loss-making as a whole (aggregate P/E below 0), so there is no industry P/E to compare with |
| A note says `--iv is ignored`, `--no-insider is ignored` or `--contract is deprecated` | v2.0 accepts these options for one version and ignores them (`--contract` writes fa-2.0, like `--json`); remove them from your scripts |
| `Cannot convert ... to fa-2.0` | `facts.py` takes a full result saved by `analyze.py --json` of v1.x, or an fa-2.x file; an fa-1.x contract is not a saved result and cannot be converted |

Metric definitions and formulas: [references/metrics.md](references/metrics.md).

# FMP 基本面分析（fmp-fundamental-analysis）

**中文** | [English](README.en.md)

用 Financial Modeling Prep（FMP）的数据，对美股做基本面分析：只给事实和标准模型。它可以作为 Claude 的技能使用，也可以在命令行或本地网页里直接运行。

分析内容包括：
- 增长：营收、利润、EPS、FCF 的历年数据和 CAGR
- 最近几个季度和长期记录：最近 8 个季度，以及公司公布的 EPS、营收和分析师预期的对比；十年历史；下次财报日
- 分业务、分地区的营收（FMP 的列表能和公司总营收对上时才给）
- 原始出处：最新的 10-K、10-Q 和业绩公告的链接；需要时可以读 10-K、10-Q 附注里的表格（各分部的利润、未完成订单、债务到期时间等：`scripts/filings.py`）
- 盈利能力和回报率：毛利率、营业利润率、ROE、ROIC
- 资产负债和流动性：净负债、负债率、流动比率、利息覆盖
- 现金流质量和资本配置：FCF/净利润、股权激励、回购、分红
- 估值：当前倍数与自身历年财年末的倍数对比（默认 5 年），以及与同行对比；投资收益或一次性项目在利润里占比大时，另外给出按经营利润算的 P/E
- 前瞻倍数：按未来两个财年各自的 EPS、按未来 12 个月 EPS 算的前瞻 P/E，前瞻 EV/EBITDA，以及每日前瞻 P/E 和 EV/EBITDA 过去 3 年的分布（10 / 25 / 50 / 75 / 90 分位和今天所处的分位）；只是统计，不换算成股价
- 行业和板块 P/E：公司 P/E 与所在行业、板块的 P/E 对比，以及行业、板块 P/E 在自身历史中的位置
- 质量评分：Piotroski F-score、Altman Z（附公开的分界值）
- DCF 和反向 DCF：资本开支按近几年占营收的平均比例算（旁边列出按最新一期算的结果），扣掉股权激励，利息和租金只算一次；折现率默认跟 10 年期国债挂钩（CAPM），含折现率 × 增速敏感性表
- 分析师一致预期：EPS、营收、EBITDA 预期，原样列出
- 利率和宏观背景（可选）：国债收益率曲线、联邦基金利率、CPI / PPI / PCE / 非农 / 美联储议息的最新公布值、未来三周日程，以及公司、所在行业和板块与标普 500 近 1 月 / 3 月 / 年初至今 / 1 年的涨跌对比
- 标普 500 盈利与估值（FactSet Earnings Insight 周报）：前瞻 P/E 和它的 5 年、10 年均值，盈利增速、超预期比例和业绩指引，与上一期的对比，以及正文提到的板块；按标普 500 现价推算的各年度 P/E 都标明是估算（`scripts/factset.py`，宏观仪表盘和网页首页也显示）
- 给其他工具用的唯一输出：fa-2.0 文档（`--json` / `--facts`），每个字段的含义见 `contracts/fa-2.0.schema.json`

所有计算都由脚本完成，Claude 负责把结果讲清楚。本 skill 不判断买还是卖，报告和 fa-2.0 也不给打分、目标价和价格区间：决定由你做，或者交给决策引擎（[investment-final-plan](https://github.com/hulkbai-beep/investment-final-plan)，它用 fa-2.0 自己计算基本面打分）。本地网页另外画出股价走势和各方法的股价区间，只在网页上显示（见「用法 3」）。

> 这是分析工具，不构成投资建议。数据可能有误，重要数字请对照公司财报核实。

---

## v2.0 的变化

v2.0 只给事实和标准模型。删掉的内容，以及有替代时由什么替代：
- 基本面打分（四大项、标签、置信度、封顶规则）和 fa-1.1 契约，连同 `scripts/score.py`、`scripts/contract.py`、`contracts/fa-1.1.schema.json`、`scripts/score_batch.py`、`references/validation-set.txt`。打分现在由决策引擎计算：investment-final-plan 的 `ifp/fundamental_view.py`，规则 1.3，说明见 [docs/fundamental-score-1.3.md](https://github.com/hulkbai-beep/investment-final-plan/blob/main/docs/fundamental-score-1.3.md)。
- 报告和 fa-2.0 里的价格区间和价位（换算成股价的前瞻倍数区间、财年末价位卡片、52 周区间）、波动区间（`--iv`）、分析师目标价和安全边际。前瞻倍数及其 3 年分布作为统计保留（各分位和今天的分位）；DCF 和反向 DCF 保留，每个假设都列出，但报告里不和股价对比。本地网页由 `ui/price_range.py` 另外算出各方法的股价区间（不含分析师目标价和 `--iv`），只在网页上显示。
- 内部人交易（`scripts/insider.py`、`--no-insider`）和自动提示，以及网页上打分和自动提示的卡片。网页显示的事实和报告相同，另外只在网页上画股价走势（K 线）和股价区间。
- 输出：`--json`、`--facts` 和已弃用的 `--contract` 都写 fa-2.0。`python scripts/facts.py SAVED.json [-o OUT.json]` 转换 v1.x 用 `--json` 保存的结果（取代 `contract.py SAVED.json --facts`）。
- 不再拉内部人交易和目标价，公司、行业、板块与标普 500 的涨跌对比以及 3 个月前、1 年前的国债曲线只在加 `--macro` 时才拉取。

## 目录结构

```
fmp-fundamental-analysis/
├── SKILL.md            # 给 Claude 看的技能说明（工作流程、怎样呈现事实、回答模板）
├── README.md           # 本文件：给人看的使用说明（中文）
├── README.en.md        # 英文版使用说明
├── references/
│   └── metrics.md      # 每个数字怎么算、标准模型、指标在什么情况下会误导
├── scripts/
│   ├── fmp_client.py   # FMP API 客户端：连接、缓存、限速，以及 check / get 命令
│   ├── analyze.py      # 主分析脚本：屏幕上输出报告，加 --json / --facts 写 fa-2.0 文档
│   ├── facts.py        # fa-2.0 文档：报表、比率、估值倍数和标准模型；转换 v1.x 保存的结果
│   ├── facts_report.py # 报告：把一份 fa-2.0 文档写成 markdown（网页和决策引擎也用它）
│   ├── history.py      # 最近几个季度和分析师预期的对比、长期记录、下次财报日
│   ├── segments.py     # 分业务、分地区的营收，并和公司总营收核对
│   ├── filings.py      # SEC 公告的链接，以及 10-K、10-Q、20-F 附注里的表格
│   ├── symbols.py      # 股票代码规范化：BRK.B → BRK-B，拒绝外国交易所代码
│   ├── factset.py      # FactSet Earnings Insight 周度表：标普 500 盈利与估值、和上一期对比、按现价推算的 P/E
│   └── macro.py        # 利率、宏观和板块数据：独立的宏观仪表盘，也供 analyze.py 调用
├── contracts/
│   └── fa-2.0.schema.json  # fa-2.0 每个字段的定义（JSON Schema）
├── ui/
│   ├── server.py       # 本地网页服务器
│   ├── price_range.py  # 网页上的股价区间：根据 fa-2.0 和近一年日线算出，只在网页上显示
│   ├── index.html      # 网页界面
│   └── i18n.js         # 网页的中英文切换和翻译表
└── tests/              # 离线测试，不需要 API key：python -m unittest discover -s tests
    ├── fake_fmp.py     # 离线的假 FMP 数据（十四家虚构公司，名单见文件开头），测试和试网页用
    ├── test_cli.py     # 命令行、转换脚本、API 调用次数和网页接口的测试
    ├── test_facts.py   # fa-2.0 的测试：符合 schema、不含判断用词、旧版本保存的结果转换后和以前一致
    ├── test_measures.py  # 各项指标和标准模型的测试：和手算的数字核对
    ├── test_history.py # 最近几个季度、长期记录和下次财报日的测试
    ├── test_segments.py  # 分业务、分地区营收的测试：列表有重叠、缺项或改过名称的情况
    ├── test_filings.py # 公告链接和附注阅读工具的测试
    ├── test_corrections.py  # 以前算错的情况的测试：外币报表、半年报、放贷公司、自有金融子公司
    ├── test_facts_report.py  # 报告的测试：各节顺序、表格和以前一致、不含判断用词、每句都有中文翻译
    ├── test_docs.py    # 文档和代码一致的测试：参数、文件路径、报告各节、两份 README
    ├── test_page.py    # 网页的静态测试：决策引擎依赖的部分、每个标签都有中英文、已删除的部分不再出现
    ├── test_price_range.py  # 网页股价区间的测试：和 v1.x 显示的区间一致、不为正的价格不显示
    ├── test_symbols.py # 股票代码规范化的测试
    ├── test_factset.py # FactSet 周度表的测试（用虚构的表）：读表、推算、对比上一期、找不到表时的说明
    └── data/           # 旧版本保存的结果和报告表格，测试用
```

## 环境要求

- Python 3.8 及以上，只用标准库，**不需要 pip install**。
- Windows 上的命令一般是 `python`（找不到时用 `py`）；macOS / Linux 上用 `python3`。

---

## 一、首次设置

下面 1-3 步以 Windows 为主；**在 MacBook 上请直接看第 4 步**，一步步照做。

### 1. 设置 API key

API key 从环境变量 `FMP_API_KEY` 读取，不要写进会提交到 GitHub 的文件。

Windows（PowerShell 或 CMD）：

```bash
setx FMP_API_KEY "你的key"
```

macOS / Linux：把 `export FMP_API_KEY="你的key"` 加到 `~/.zshrc` 或 `~/.bashrc`（Mac 的详细步骤见第 4 步）。

> `setx` 只对**新打开**的终端生效。设置完要重新打开终端，并重启 Claude，它才能读到新变量。

**在 claude.ai 的聊天里用：** 那里不能设置环境变量。可以在自己用的那一份里放一个 `fmp_api_key.txt`（和 `SKILL.md` 放在一起，里面只写 key），再打包上传。没有设置环境变量时，脚本才会读它。
- 这个文件已经写进 `.gitignore`，不会提交到 GitHub。带着它的文件夹、ZIP 和 skill 不要分享给别人，拿到的人都能看到 key；万一泄露，到 FMP 网站换一个新 key。
- 还要让聊天能连上 FMP：在 claude.ai 的 [Settings > Capabilities](https://claude.ai/settings/capabilities) 里打开「Code execution and file creation」和「Allow network egress」，把 `financialmodelingprep.com` 加进允许的域名，然后开一个新聊天。

脚本只连 FMP 官方接口 `https://financialmodelingprep.com`，并且始终验证 HTTPS 证书，不支持第三方代理。以前为代理设置过的 `FMP_BASE_URL`、`FMP_TLS_VERIFY`、`FMP_PATH_PREFIX`、`FMP_AUTH_STYLE` 已经不再读取，留着也没有影响。

### 2. 其他可选环境变量

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `FMP_MAX_PER_MIN` | `280` | 每分钟最多发多少个请求 |
| `FMP_MAX_WORKERS` | `6` | 同时并发几个请求。经常报 429 或连接出错时调小；设为 `1` 就是逐个请求 |
| `FMP_TIMEOUT` | `30` | 每个请求最多等几秒。网络慢、经常超时可以调到 `60` |
| `FMP_CACHE_DIR` | `~/.cache/fmp-fundamentals` | 缓存目录 |
| `FACTSET_DIR` | 不设置 | FactSet 两张周度表所在的文件夹（见下面的说明） |

**FactSet 周度表：** `scripts/factset.py`、宏观仪表盘和网页首页读 FactSet Earnings Insight 的两张周度表 `index_history.csv` 和 `sector_history.csv`。这两张表不在本仓库里：由你自己在 Claude 项目里设的每周定时任务从 Earnings Insight 的 PDF 提取，这个任务不属于本仓库。`index_history.csv` 的列名见 `tests/test_factset.py` 的 `HEADER`；`sector_history.csv` 每行是一期 × 一个板块 × 一个指标，列为 `report_date, quarter, sector, metric, value, extraction`，`metric` 只认 `eps_growth`（该季度 EPS 增长，%）和 `fwd_pe`。设了 `FACTSET_DIR` 时只读那个文件夹；没设时，在 Claude 项目的共享文件夹 `/mnt/project-files/factset` 和本目录的 `data/factset` 中，读最新一期较新的那份。每周任务会把两张表拷到代码目录的 `data\factset`；Claude 读的是 `~/.claude/skills` 里的副本，只在你同步代码时才更新，所以 Windows 上建议让它直接读代码目录里的表：

```powershell
setx FACTSET_DIR "C:\Users\<用户名>\Documents\claude\fmp-fundamental-analysis\data\factset"
```

`data/` 已写进 `.gitignore`：FactSet 的数据只留在你自己的电脑上，不进公开仓库。

### 3. 检查连接

```bash
python scripts/fmp_client.py check
```

它会显示连接的地址（FMP 官方接口，证书已验证），然后用 AAPL 测试十五个左右的个股接口，再测试板块/行业和宏观接口（板块表现与 P/E、国债收益率、经济指标、经济日历等）。每个接口显示 OK、EMPTY（没有数据）、RESTRICTED（套餐不含）或 ERROR。个股接口全部 OK 就说明设置成功；板块和宏观接口的结果用来确认你的套餐支持哪些后续功能。加上 `--peek`（`python scripts/fmp_client.py check --peek`）还会打印板块和宏观接口返回的字段名和首尾两行，方便排查数据格式。

### 4. 在 MacBook（macOS）上设置

上面 1-3 步以 Windows 为主。在 Mac 上从头装一遍，照下面做就行。命令都在「终端」里运行：按 ⌘ + 空格，搜索「终端」或 Terminal 打开。macOS 默认的 shell 是 zsh，配置文件是 `~/.zshrc`。

**① 确认 Python 和 git**

```bash
python3 --version
git --version
```

Python 显示 3.8 或以上就行。如果弹窗提示安装「命令行开发者工具」，点「安装」，它会同时装好 python3 和 git。也可以用 Homebrew 安装：`brew install python git`。

**② 下载代码**

```bash
mkdir -p ~/Documents/claude
cd ~/Documents/claude
git clone https://github.com/hulkbai-beep/fmp-fundamental-analysis.git
cd fmp-fundamental-analysis
```

如果仓库是私有的，git 会要求登录 GitHub。最省事的是先装 GitHub CLI 登录：`brew install gh`，再 `gh auth login`，然后用 `gh repo clone hulkbai-beep/fmp-fundamental-analysis` 下载。

**③ 设置 API key**

用终端里的 nano 编辑器打开 `~/.zshrc`。这样 key 不会留在命令历史里；也不要用「文本编辑」，它可能把引号自动改成中文弯引号，导致设置失效：

```bash
nano ~/.zshrc
```

用方向键移到文件末尾，粘贴下面这行，把「你的key」换成真实的 key。然后按 Ctrl + O、回车保存，再按 Ctrl + X 退出：

```bash
export FMP_API_KEY="你的key"
```

回到终端，运行 `source ~/.zshrc`（或者关掉终端再开一个）让它生效。检查有没有设置成功（只显示「已设置」，不会打印 key）：

```bash
[ -n "$FMP_API_KEY" ] && echo "已设置" || echo "没设置"
```

**④ 检查连接**

```bash
python3 scripts/fmp_client.py check
```

**⑤ 安装成 Claude 技能**

```bash
mkdir -p ~/.claude/skills
rsync -a --exclude .git ~/Documents/claude/fmp-fundamental-analysis/ ~/.claude/skills/fmp-fundamental-analysis/
```

以后代码有更新，先在代码目录里 `git pull`，再跑一次同一条 `rsync`。它相当于 Windows 上的 robocopy。

**⑥ 让 Claude 读到 key**

- **在终端里运行 Claude Code（输入 `claude`）：** 它会读 `~/.zshrc`，第 ③ 步设置好、重开终端就行。
- **用 Claude 桌面 App：** 从程序坞或启动台打开的 App 可能读不到 `~/.zshrc`。如果 Claude 提示 `FMP_API_KEY is not set`，就在 `~/.claude/settings.json` 里也写一份，然后完全退出 App（⌘ + Q）再打开：

```json
{
  "env": {
    "FMP_API_KEY": "你的key"
  }
}
```

用 `nano ~/.claude/settings.json` 打开（文件不存在会自动新建），保存和退出的按键同上。如果文件里已经有内容，只把 `"env"` 这一段合并进去，不要覆盖原有内容。

**Mac 上其他命令的写法：** 本文里的 `python` 都换成 `python3`。

---

## 二、三种用法

### 用法 1：直接问 Claude（推荐）

技能装好后，在 Claude 里直接用中文或英文问就行，不用提到 FMP，例如：
- 「分析一下 AAPL 的基本面」
- 「NVDA 现在贵不贵？」
- 「比较 MSFT、GOOGL、AMZN 的盈利能力和估值」
- 「COST 的护城河怎么样？现金流质量好吗？」
- 「现在利率和通胀是什么情况？对 NVDA 这种成长股有什么影响？」
- 「最近哪些板块强？科技板块现在估值贵吗？」
- 「标普 500 的前瞻 P/E 比历史均值高多少？这一季盈利增长多少？」

Claude 会运行 `analyze.py`，然后按 SKILL.md 把事实讲清楚：事实摘要、业务概况、增长、盈利能力、资产负债和现金流、估值事实（倍数与自身历史和行业板块的对比、前瞻倍数、DCF 和反向 DCF）、质量评分、数据的局限和数据说明。它不说该买还是该卖：问「贵不贵」时，它列出这些事实，决定留给你。

**注意：Claude 实际读取的是 `~/.claude/skills/fmp-fundamental-analysis/` 里的那一份技能。**修改本目录后，要把改动同步到那里才会生效。Windows 上可以用：

```powershell
robocopy C:\Users\<用户名>\Documents\claude\fmp-fundamental-analysis C:\Users\<用户名>\.claude\skills\fmp-fundamental-analysis /E /XD .git
```

Mac 上用：

```bash
rsync -a --exclude .git ~/Documents/claude/fmp-fundamental-analysis/ ~/.claude/skills/fmp-fundamental-analysis/
```

### 用法 2：命令行

在本目录下运行：

```bash
python scripts/analyze.py AAPL
```

Mac 上用 `python3 scripts/analyze.py AAPL`。

报告输出到屏幕（stdout，markdown 格式），提示信息输出到 stderr。报告按顺序包括（标题是英文，网页上会翻译）：
- `# TICKER - Name`，一行板块 / 行业、交易所、股价、市值、Beta，一行「Data basis」（哪几个财年、报表币种、有没有 TTM、估值用哪一期、数据日期；财报是外币的 ADR 会注明由哪种币种按汇率换算，半年报公司的 TTM 注明是两个半年），一行「Method version」（这些数字是哪个版本的算法算的），下次财报日和分析师对它的平均预期，SEC 公告的链接，FMP 还没有最新一期现金流量表时有一条说明，金融公司、收费型金融公司、REIT 和公用事业还有一条「Company type」说明，列出对这类公司没有意义的指标；有自有金融子公司的工业企业（福特、通用、丰田、迪尔、卡特彼勒等）有一条「Captive finance arm」说明
- `## 1. Growth`（增长，含最近 8 个季度、长期记录、分业务和分地区的营收）、`## 2. Profitability & returns`（盈利能力和回报率）、`## 3. Balance sheet & liquidity`（资产负债和流动性）、`## 4. Cash flow quality & capital allocation`（现金流质量和资本配置）
- `## 5. Valuation`（估值：当前倍数与历年财年末对比、EV 和各种收益率；经营以外的项目超过税前利润的 15% 时，另外给出按经营利润算的 P/E）、`## 6. Forward multiples`（前瞻倍数及其 3 年分布）、`## 7. Industry & sector P/E`（行业和板块 P/E）、`## 8. Quality scores`（质量评分：Piotroski、Altman）、`## 9. DCF`（含敏感性表和反向 DCF）、`## 10. Analyst consensus`（分析师一致预期）
- `## 11. Peer comparison`（同行对比，只在有同行时出现）、`Rates & macro backdrop`（利率和宏观背景，只在加 `--macro` 时出现，编号接在最后一节之后）和 `## Data notes`（数据说明）

常用参数：

| 参数 | 说明 | 什么时候用 |
|---|---|---|
| `--peers MSFT,GOOGL` | 指定对比公司，逗号分隔（每家 5 次 API 调用） | 想和特定公司比较，或自动找到的同行不合适 |
| `--peers none` | 不做同行对比 | 节省时间和 API 调用 |
| `--max-peers 5` | 自动同行的最多数量（默认 5）：取 FMP 的名单，去掉在外国上市的代码，不够时用同行业、规模相近的美国上市公司补足 | |
| `--years 5` | 主表显示几个财年（默认 5）；长期记录自己会往前追溯十年 | |
| `--discount 0.10` | DCF 折现率。默认 = 10 年期国债收益率 + Beta × 美国股权风险溢价，限制在 7%-13%，取到 0.1%；拿不到利率数据时用 9% | Beta 明显不能代表风险时（新上市、高负债、业务转型）手动指定 |
| `--growth 0.06` | DCF 第 1-5 年增速（默认：历史营收 CAGR，限制在 0-15%） | 历史增速不能代表未来（并购、放缓、公司指引） |
| `--terminal 0.025` | DCF 永续增速（默认 0.025） | |
| `--fcf-base latest` | DCF 从最新一期实际的资本开支出发。默认是 `usual`：最新一期，但资本开支按主表各财年占营收的平均比例算 | 认为现在的开支水平会一直持续 |
| `--fcf-base avg3` | DCF 从最近 3 个财年的平均出发 | 周期性行业，或最近一年波动大 |
| `--no-ttm` | 不用最近 12 个月（TTM）数据，也没有最近几个季度的表，可以省 3 次 API 调用 | |
| `--macro` | 在报告里加「利率和宏观背景」一节（多 11 次 API 调用） | 想看利率、通胀、美联储的背景，以及与行业、板块和标普 500 的涨跌对比 |
| `--no-market` | 不拉国债、板块、行业数据（折现率回到固定 9%，没有行业和板块 P/E），省 4 次 API 调用；不能和 `--macro` 一起用 | 这些接口出错，或想用固定折现率 |
| `--json out.json` | 把 fa-2.0 文档另存为文件（见下文） | 需要原始数字，或交给其他工具读取 |
| `--facts out.json` | 和 `--json` 相同（保留它是因为决策引擎会传这个参数） | |
| `--contract out.json` | 已弃用，只保留一个版本：同样写 fa-2.0 文档，并提示 fa-1.1 契约已删除 | 只有旧脚本还在传它 |
| `--refresh` | 忽略缓存，重新拉取数据 | 数据看起来过时，或公司几小时内刚发布财报 |

不做同行对比（`--peers none`）时，一次分析调用 19 次 API：加 `--no-ttm` 是 16 次，加 `--no-market` 是 15 次，加 `--macro` 是 30 次。每家同行多 5 次，自动查找同行再多 1 次，FMP 名单里美国上市公司不够时多 2 次。影视、流媒体和广播公司多 2 次（取公司自己的现金流量表），这类同行每家再多 1 次。`--iv` 和 `--no-insider` 在这一个版本里仍然接受，但不起作用（v2.0 没有波动区间，也不再拉内部人交易），会打印一条提示，`--help` 里也不再列出。

示例：

```bash
python scripts/analyze.py MSFT --peers GOOGL,AMZN,ORCL --discount 0.085 --fcf-base avg3
```

单独看利率和宏观（不针对某只股票）：

```bash
python scripts/macro.py              # 国债曲线、联邦基金利率、失业率、CPI，以及关键数据的最新公布值和未来三周日程
python scripts/macro.py --sectors    # 再加上各板块 P/E（对比自身历史）和涨跌幅（对比标普 500）
python scripts/macro.py --events     # 列出窗口内所有中高影响的美国经济事件
```

时间都是 UTC。各板块和行业的 P/E、涨跌幅是 FMP 按交易所（默认纳斯达克）汇总的数据，涨跌幅是成分公司每日涨跌的等权平均：适合看方向和相对位置，不等同于标普 500 的板块指数。

标普 500 的盈利和估值（读 FactSet Earnings Insight 的周度表，见「其他可选环境变量」）：

```bash
python scripts/factset.py              # 最新一期对比上一期、按标普 500 现价推算的 P/E、最近 8 期走势、正文提到的板块
python scripts/factset.py --weeks 12   # 走势表多看几期
python scripts/factset.py --no-price   # 不调用 API，只用 FactSet 自己的收盘价
python scripts/factset.py --json fs.json  # 另存一份 JSON
```

取标普 500 现价要调用 2 次 API（`^GSPC` 的报价和日线，日线用来核对 FactSet 用的是哪天的收盘价）。`--price 7297.49 --price-date 2026-11-27` 用你给的点位，`--dir D` 读别的文件夹，`--refresh` 忽略缓存。未来 12 个月和各年度的 EPS、各年度的 P/E（按 FactSet 收盘价和按现价）以及所有「按现价的 P/E」都是脚本推算的估算值，FactSet 没有公布这些数字，输出里都有标明，算法见 `references/metrics.md` 第 9 节；只有按 FactSet 收盘价的前瞻 12 个月 P/E 是 FactSet 自己的数字。FactSet 表里还有自下而上的目标价和买入 / 持有 / 卖出占比，这里不给（v2.0 不给目标价和评级）。`macro.py` 的仪表盘在数据说明前面也有这一节：加 `--no-factset` 不显示，`--factset-dir D` 读别的文件夹。

公司 10-K、10-Q 或 20-F 附注里的表格，用来查三张报表里没有的内容（各分部的利润、未完成订单、债务到期时间、大客户、租赁）：

```bash
python scripts/filings.py GOOG                     # FMP 有附注的各期财报，以及最新一期的全部表格
python scripts/filings.py GOOG --find backlog      # 只列出含这些词的表格，以及词所在的行
python scripts/filings.py GOOG --page 43,66        # 完整显示这几张表
python scripts/filings.py GOOG --period 2025-FY    # 看另一期：2026-Q3，年报写 2025-FY
```

一期财报调用 2 次 API，之后缓存一个月；`--refresh` 重新拉取。FMP 在公告发布几天后才有附注；报 20-F 的公司一年只有一期。管理层讨论和公司指引不在附注里，请用报告里的链接看原文。退出码：0 正常；1 FMP 出错或什么都没找到；2 API key 有问题或用法错误。

给其他工具用的 fa-2.0 文档：

```bash
python scripts/analyze.py NVDA --json nvda_facts.json      # 分析时直接导出（--facts 效果相同）
python scripts/facts.py nvda_full.json -o nvda_facts.json  # 把 v1.x 用 --json 保存的完整结果转换成 fa-2.0
```

fa-2.0 只放事实：每个财年（和 TTM）的报表科目与标准比率，最近八个季度（含公布的和预期的 EPS、营收），长期记录，分业务和分地区的营收，下次财报日，SEC 公告的链接，当前、历年末和对比自身历史的估值倍数，前瞻倍数和未来 12 个月倍数过去 3 年的分布，行业和板块 P/E，原样的分析师一致预期，以及 Piotroski、Altman、DCF（每个假设都是字段）和反向 DCF。没有打分、标签、提示、价位、目标价和安全边际，这些归做决策的工具。按期间的数据是列数组，和 `period` 对齐；缺失或不适用的值是 null，同一块里的 `status` 代码说明原因。每个字段的含义见 `contracts/fa-2.0.schema.json`；2.x 版本只增加字段，算法有改动时 `method_version` 会变（各版本改了什么写在 `scripts/facts.py` 开头）。每写一个文件，stderr 上会打印 `(fa-2.0 written to PATH)`。退出码：0 正常；1 FMP 出错、股票没法分析（不是美股代码、套餐不覆盖或没有数据）、`--peers` 里有不是美股代码的写法（查不到数据的同行只在同行表里标 no data），或输出文件写不进去；2 API key 有问题或命令行用法错误（未知参数或取值、`--macro` 和 `--no-market` 同时用）。`facts.py` 遇到已经是 fa-2.x 的文件会原样写回，不加 `-o` 时把文档打印到屏幕，其他文件（例如 fa-1.x 契约）一律拒绝，退出码 1。

股票代码：`BRK.B`、`BRK/B`、`brk b` 这些写法都会自动转成 FMP 用的 `BRK-B`（`scripts/symbols.py`），带外国交易所后缀的（如 `SHOP.TO`、`0700.HK`）会直接提示改用美股代码或 ADR。

调用分析没覆盖到的任意 FMP 接口，拿原始数据：

```bash
python scripts/fmp_client.py get key-metrics symbol=AAPL period=annual limit=5
```

### 用法 3：本地网页 UI

启动：

```bash
python ui/server.py
```

Mac 上用 `python3 ui/server.py`，要在已经设置好 `~/.zshrc` 的终端里启动。然后在浏览器打开 **http://127.0.0.1:8765**，按 Ctrl+C 停止。端口被占用时可以换一个：`python ui/server.py --port 9000`。代码更新后要按 Ctrl+C 停掉再重新启动，网页才会用上新代码。

- **启动时自动读取 `setx` 保存的 `FMP_*` 变量和 `FACTSET_DIR`：** 即使终端是在 `setx` 之前打开的也能读到。
- **首页的标普 500 面板：** 还没输入股票代码时，首页显示「标普 500 盈利与估值（FactSet Earnings Insight）」：前瞻 P/E 和 5 年、10 年均值，按现价推算的前瞻 P/E 和两个日历年度的 P/E（标明估算），季度盈利增速、超预期比例和指引，前瞻 P/E 走势图，按 FactSet 的前瞻 P/E 推算的标普 500 点位，和上一期的对比，正文提到的板块，以及最近几期的走势。点位一节用两个日历年度的 EPS 估算值，分别乘 FactSet 的几个前瞻 P/E（最新一期、5 年和 10 年均值、表中各期的最低和最高），也可以自己填一个 P/E；每个点位都标明是估算，是乘法结果，不是预测，和个股的价格区间一样只在网页上显示，`factset.py` 的报告里没有（算法见 `references/metrics.md` 第 9 节）。分析股票时面板会收起，点标题可以再展开。找不到表时，面板会列出找过的位置。
- **页面上可以设置：** 股票代码、对比公司、折现率 %（留空 = 跟国债挂钩自动计算）、1-5 年增速 %、永续增速 %、起始现金流（资本开支按平均占比、按最新一期，或 3 年平均）、宏观背景、忽略缓存。
- **页面显示的内容：** 和报告相同的事实，来自同一份 fa-2.0 文档：顶部是公司、股价、当天涨跌和市值，然后是关键数字的小卡片，再是报告的各节。如果显示的是以前经第三方代理取得的数据，顶部会有提示，标明数据来源。
- **只在网页上显示的内容：** 近一年的股价走势图（日 K 线和成交量，图太窄时换成周 K 线；可选 3 个月、6 个月、年初至今、1 年，鼠标移上去看当天的开、高、低、收），以及「股价区间」页签和顶部的「前瞻 P/E 区间」小卡片。股价区间按方法列出：前瞻 P/E 和前瞻 EV/EBITDA（3 年分布的 25 分位、中位数、75 分位乘以现在和各财年末的未来 12 个月预期）、DCF、过去 52 周的最低和最高收盘价、按过去一年波动率算到各财年末的区间。它们由 `ui/price_range.py` 根据 fa-2.0 和日线算出，都不是预测，也不写进 fa-2.0 和报告；对这类公司没有意义的指标、历史没法比的前瞻倍数（报告第 6 节说明原因）和不为正的价格不显示。
- **中英文切换：** 右上角的「EN / 中文」按钮切换页面的语言，默认中文，浏览器会记住上次的选择。翻译只在网页里做，数字不变；FMP 返回的行业名和业务名称、少数没收录的经济数据名称会保留英文。
- **链接可以直接打开：** 例如 `http://127.0.0.1:8765/?symbol=NVDA` 会自动分析 NVDA。
- **只能在本机访问：** 网页只监听 127.0.0.1，局域网里的其他设备打不开。

网页运行的是和 `analyze.py` 相同的分析（同一份 fa-2.0 文档和报告），两者也共用同一个缓存。为了画 K 线，网页另外多调用 1 次 API（近一年的日线开、高、低、收）；取不到时只画收盘价。每次打开网页（包括 `?symbol=` 链接）还会为了取标普 500 现价最多再调用 2 次 API（和 `factset.py` 一样）。

---

## 三、缓存

- **位置：** `~/.cache/fmp-fundamentals`（Windows 上是 `C:\Users\<用户名>\.cache\fmp-fundamentals`）
- **有效期：** 最新报价 1 分钟，财务数据 7 天，财报附注 30 天，分析师预期 1 天，历史股价和板块数据 12 小时，国债收益率和公告列表 6 小时，经济日历 3 小时
- **发布财报之后：** 公司发布财报后，缓存里缺少新一期的报表过 6 小时会自动重新拉取，不用加 `--refresh`
- **跳过缓存：** 命令行加 `--refresh`，或在网页上勾选「忽略缓存」
- **清空缓存：**

```bash
python scripts/fmp_client.py clear-cache
```

---

## 四、常见问题

| 现象 | 原因 / 解决 |
|---|---|
| `FMP_API_KEY is not set` | 没设置 key，或设置后没重开终端/重启 Claude。见「设置 API key」 |
| 在 claude.ai 的聊天里报 `Tunnel connection failed: 403` | 聊天连不上 FMP：没有打开联网，或允许的域名里没有 `financialmodelingprep.com`。见「设置 API key」，改完要开一个新聊天 |
| `API key problem` / `key rejected` | key 错误或已过期。换成正确的 key 后重开终端/重启 Claude，见「设置 API key」 |
| `does not cover TICKER` | 套餐只覆盖美股。港股、A 股可以试试对应的美股 ADR |
| `No profile found for XXX` | 股票代码不对 |
| 报告里有「Skipped (not in your FMP plan)」 | 套餐不包含某些接口（同行、分析师预期、季度数据等）。其他分析仍然可以基于年报完成 |
| 报告里有「Newest cash flow statement missing」 | FMP 的现金流量表有时比利润表晚几天。在那之前，数字用的是上一个完整的最近 12 个月；过几天再运行一次 |
| 报告里没有分业务或分地区的营收 | FMP 没有这家公司的列表，或者列表太旧、和总营收对不上：数据说明里会写明是哪一种。年报附注里有，例如 `python scripts/filings.py TICKER --find segment --period 2025-FY` |
| Claude 给的数字和本目录算出来的不一样 | 对比两份报告的「Method version」一行：版本号低的那份，或者没有这一行的那份（早于 2.2.0），是旧的技能。重新同步 `~/.claude/skills`（见「用法 1」）；如果技能是上传到 Claude 账号里的，先删掉旧的，再把本目录打包成 ZIP 上传（[技能的管理方法](https://support.claude.com/en/articles/12512180-use-skills-in-claude)） |
| 股价或市值看起来是旧的 | 看报告「数据说明」里股价来自哪里：写的是公司资料，说明数据源没给最新报价，可以加 `--refresh` 或在网页上勾选「忽略缓存」；美股休市时股价本来就不变 |
| Windows 上提示找不到 `python` | 改用 `py`，例如 `py scripts/analyze.py AAPL` |
| Mac 上提示 `command not found: python` | Mac 上用 `python3` |
| Mac 上的 Claude 提示 `FMP_API_KEY is not set`，但终端里设置好了 | Claude 桌面 App 没读到 `~/.zshrc`。在 `~/.claude/settings.json` 的 `env` 里也写一份（见第 4 步 ⑥），然后用 ⌘ + Q 退出 App 再打开 |
| Mac 上连 FMP 官方服务器报 `CERTIFICATE_VERIFY_FAILED` | 从 python.org 下载安装的 Python 默认不带证书。打开「应用程序 → Python 3.x」，双击 `Install Certificates.command` 运行一次 |
| 网页首页显示「没有找到 FactSet 数据表」，或 `factset.py` 打印 `No FactSet tables found` | 两张表不在脚本查找的位置。设了 `FACTSET_DIR` 时只找那个文件夹：改成放表的文件夹，或者删掉它；没设时，把表拷进运行脚本或网页的那份目录的 `data/factset`（见「其他可选环境变量」）。改了环境变量要重开终端、重启网页 |
| 网页打不开 / 端口被占用 | 确认 `server.py` 还在运行，或换个端口：`--port 9000` |
| 金融或 REIT 公司的某些指标显示 n/a 或没有意义 | 这是正常的：银行、保险不适用毛利率、EV 倍数、净债务、利息保障倍数和 DCF，银行的营收按扣除利息支出后的净额计。报告里的「Company type」说明会列出不适用的指标 |
| DCF 折现率显示 `fixed default` | 国债或股权风险溢价接口没拿到数据，这次用了固定 9%。运行 `fmp_client.py check` 看是哪个接口有问题 |
| 行业对比里行业那一行是 n/a | FMP 在该交易所没有这个行业的汇总数据；板块那一行和同行对比仍然可以对照 |
| 行业 P/E 显示 `negative` | 这个行业整体是亏损的（汇总 P/E 小于 0），没有行业 P/E 可以对比 |
| 提示 `--iv is ignored`、`--no-insider is ignored` 或 `--contract is deprecated` | v2.0 在这一个版本里还接受这些参数，但不起作用（`--contract` 和 `--json` 一样写 fa-2.0）；请从自己的脚本里去掉 |
| `Cannot convert ... to fa-2.0` | `facts.py` 只接受 v1.x 用 `analyze.py --json` 保存的完整结果，或 fa-2.x 文件；fa-1.x 契约不是保存的结果，不能转换 |

指标的定义和公式见 [references/metrics.md](references/metrics.md)。

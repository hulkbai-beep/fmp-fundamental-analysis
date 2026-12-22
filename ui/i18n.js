// Chinese / English text for the local UI (ui/index.html).
//
// UI: labels of the page itself, by key, in both languages.
// zh(): translates the English report (scripts/facts_report.py, printed by analyze.py) into Chinese for display.
// It only changes how the page reads; the numbers, the CLI report and the "full text report"
// view stay as facts_report.py wrote them. Text it does not recognise (FMP event names, company
// names, error details) is shown unchanged.

const UI = {
  zh: {
    title: "FMP 基本面分析",
    lang_button: "EN", lang_hint: "Switch to English",
    f_symbol: "股票代码", f_peers: "对比公司（可选）", ph_peers: "MSFT,GOOGL 或 none",
    f_discount: "折现率 %", ph_auto: "自动", discount_tip: "留空 = 10 年期国债 + Beta × 股权风险溢价（7%-13%）",
    f_growth: "1-5年增速 %", f_terminal: "永续增速 %", f_fcf: "起始现金流",
    opt_usual: "资本开支按平均占比", opt_latest: "资本开支按最新一期", opt_avg3: "3年平均",
    c_macro: "宏观背景", c_refresh: "忽略缓存", go: "分析",
    loading: sym => `正在分析 ${sym}…（首次约 10-30 秒，之后有缓存会更快）`,
    err_contract: c => `这个页面只显示 fa-2 格式的基本面数据（基本面 skill v2.0），收到的数据${c ? `是 ${c}` : "没有 contract 字段"}。`,
    notice_proxy: host => `数据来自 <b>FMP 第三方代理接口</b>（${host}），不是 FMP 官方服务器。重要数字请对照公司财报核实。`,
    notice_no_route: "这份数据没有记录是从 FMP 官方接口还是第三方代理取得的。重要数字请对照公司财报核实。",
    as_of: "截至", mcap: "市值", px_time: s => `报价 ${s} 美东`,
    s_pe: "P/E", s_pe_op: v => `按经营利润 ${v}`, s_ev: "EV/EBITDA", s_fcfy: "FCF 收益率", s_roic: "ROIC", s_cagr: "营收 CAGR", s_pio: "Piotroski",
    s_fpe: "前瞻 P/E（未来 12 个月）", s_dcf: "DCF 每股价值",
    // why a tile shows n/a (or a value that is not positive)
    na_kind: "对这类公司没有意义", na_loss: "盈利不为正", na_short: "至少需要 2 个财年",
    na_no_est: "需要本财年和下一财年的分析师预期", na_ntm_eps: "未来 12 个月 EPS 不为正或缺失",
    na_dcf_negative: "不为正：净债务超过现金流折现值", na_dcf_financial: "金融类公司不计算",
    na_dcf_fcf: "起始现金流不为正", na_dcf_nofcf: "没有这一期的自由现金流", na_dcf_inputs: "折现率必须高于永续增速",
    na_captive: "有自有金融子公司，没有意义", na_no_fx: "财报和股价币种不同，又没有汇率",
    no_report: "没有文字报告。", full_report: "完整文字报告（英文原文）",
    // the price chart and the price ranges: only the page shows them (not part of fa-2.0 or the report)
    chart_title: "股价走势", chart_daily: "日 K 线", chart_weekly: "周 K 线", chart_close: "每日收盘价", chart_aria: "股价 K 线图",
    p_3m: "3 个月", p_6m: "6 个月", p_ytd: "年初至今", p_1y: "1 年",
    k_open: "开", k_high: "高", k_low: "低", k_close: "收", k_vol: "量",
    no_ohlc: "数据源没有返回开盘、最高、最低价，这里只画收盘价。", no_prices: "没有价格数据。",
    month: (y, m) => m === 1 ? `${y}` : `${m}月`,
    s_range: "前瞻 P/E 区间",
    s_range_eps: ys => "EPS：" + ys.map(([fy, w]) => `FY${fy}` + (w != null ? ` ${w}%` : "")).join(" + "),
    rc_tab: "股价区间", rc_title: "各方法的股价区间",
    rc_intro: "每一行是一种方法给出的股价区间，都不是预测。只在这个网页上根据 fa-2.0 文档和过去一年的日线计算，不属于 fa-2.0 和报告。",
    rc_note: "圆点 = 中值（基准或现价）；波动率行：深色 = 68% 区间，浅色 = 95% 区间；竖线 = 当前股价。鼠标移到某一行可看具体数字。",
    rc_week52: "交易区间", rc_fwd_pe: "前瞻 P/E", rc_fwd_ev: "前瞻 EV/EBITDA", rc_dcf: "DCF", rc_volatility: "波动率",
    rc_past: "过去 52 周", rc_now: "现在", rc_12m: "12 个月后", rc_fy_end: fy => `FY${fy} 末`,
    rc_price: "现价", rc_low: "低", rc_mid: "中值", rc_high: "高", rc_vs: "中值 vs 现价",
    rc_method: "方法", rc_when: "时间", rc_basis: "依据",
    rb_ntm: "未来 12 个月", rb_fy_est: fy => `FY${fy} 预期`,
    rb_fwd_pe: (eps, src, m) => `EPS ${eps}（${src}）× P/E ${m}`,
    rb_fwd_ev: (e, src, m) => `EBITDA ${e}（${src}）× EV/EBITDA ${m}，减去净债务和少数股东权益`,
    rb_dcf: (r, g) => `折现率 ${r} ±1 个百分点，增速 ${g} ±2 个百分点`,
    rb_volatility: (sd, lo, hi) => `现价 ±1 个标准差，过去一年的年化波动率 ${sd}；95%：${lo} – ${hi}`,
    rb_week52: (a, b) => `${a} 至 ${b} 每日收盘价的最低 / 最高`,
    // the S&P 500 panel on the home view: FactSet Earnings Insight tables (scripts/factset.py, /api/factset)
    fs_title: "标普 500 盈利与估值（FactSet Earnings Insight）",
    fs_none_short: "没有找到 FactSet 数据表",
    fs_none_env: dir => `环境变量 FACTSET_DIR 指向的文件夹 ${dir} 里没有 index_history.csv。请把它改成放表的文件夹，或者删掉这个变量改用默认位置，然后重启网页服务器。`,
    fs_bad_short: "FactSet 数据表读不了",
    fs_bad: (dir, why) => `${dir} 里的 FactSet 表用不了：${why}。`, fs_bad_empty: "表里没有带日期的一期",
    fs_none: "没有找到 FactSet 的两张周度数据表（index_history.csv 和 sector_history.csv）。把它们放进 skill 文件夹的 data/factset，或用环境变量 FACTSET_DIR 指向它们所在的文件夹。",
    fs_looked: (list, err) => `查找过：${list || "无"}（${err}）。`,
    fs_stale: days => `最新一期已是 ${days} 天前：FactSet 之后没有发布（比如节假日那一周），或者每周任务还没把新一期加进表里。`,
    fs_issue: (latest, prev) => `表中最新一期：${latest}（上一期：${prev}）。`,
    fs_close_on: (close, date) => `FactSet 的数字用的是 ${date} 的标普 500 收盘价 ${close}。`,
    fs_gt_blended: "混合", fs_gt_estimated: "预期",
    fs_r_fwd_pe: "前瞻 12 个月 P/E", fs_r_fwd_pe_5y: "5 年平均前瞻 P/E", fs_r_fwd_pe_10y: "10 年平均前瞻 P/E",
    fs_r_ttm_pe: "过去 12 个月 P/E", fs_r_close: "FactSet 采用的标普 500 收盘价",
    fs_r_eps_growth: (p, gt) => `${p} EPS 增速${gt ? `（${gt}）` : ""}`, fs_r_rev_growth: p => `${p} 营收增速`,
    fs_r_net_margin: p => `${p} 净利润率`, fs_r_q_next: p => `${p} EPS 增速（预期）`, fs_r_cy: p => `${p} EPS 增速`,
    fs_r_reported: p => `已公布 ${p} 财报`, fs_r_beat_eps: "EPS 超预期的比例", fs_r_beat_rev: "营收超预期的比例",
    fs_r_guidance: p => `${p} EPS 指引：负面 / 正面（家）`,
    fs_cos: n => `${n} 家`, fs_share: p => `${p} 的成分股`, fs_pt: "pct",
    fs_ln_nokey: "没有设置 FMP key，没有取现价", fs_ln_err: d => `没有取到：${d}`,
    fs_ln_unavail: d => `FMP 没有返回${d ? `（${d}）` : ""}`,
    fs_lv_quote: time => time ? `FMP 报价，美东 ${time}` : "FMP 报价", fs_lv_close: date => `FMP ${date} 收盘价`,
    fs_lv_given: date => `手动输入${date ? `，${date}` : ""}`,
    fs_est_missing: "这一期缺少收盘价或前瞻 P/E", fs_est_invalid: "这一期的收盘价或前瞻 P/E 不为正",
    fs_cy_missing: "这一期没有下一年的盈利增速", fs_cy_nolabel: "这一期没有标明增速对应的年度", fs_cy_invalid: "这一期下一年的盈利增速不可用",
    fs_cy_window: (y, c) => `未来 12 个月落在 ${y} 和 ${y + 1} 年，而这一期给的是 ${c} 和 ${c + 1} 年的增速`,
    fs_prev: s => `上一期 ${s}`, fs_no_level: "没有取到标普 500 现价",
    fs_t_fwd: "前瞻 12 个月 P/E", fs_t_fwd_n: (a5, a10) => `5 年均值 ${a5} · 10 年均值 ${a10}`,
    fs_t_now: "按现价的前瞻 P/E（估算）", fs_t_cy: label => `${label} P/E（按现价，估算）`,
    fs_t_cy_n: (eps, growth) => `EPS ${eps}（估算）${growth ? ` · 增速 ${growth}` : ""}`,
    fs_t_q: (q, gt) => `${q} EPS 增速${gt ? `（${gt}）` : ""}`, fs_t_ttm: "过去 12 个月 P/E",
    fs_t_beat: q => `${q} 超预期比例：EPS / 营收`, fs_t_reported: s => `已公布：${s}`, fs_t_guide: q => `${q} 指引：负面 / 正面`,
    fs_c_title: "与上一期对比", fs_c_title_one: "本期数字", fs_c_item: "项目", fs_c_change: "变化",
    fs_small: (s, q) => `${q} 已公布财报的只有 ${s}，超预期比例的样本还很小。`,
    fs_g_valuation: "估值", fs_g_earnings: "盈利", fs_g_season: p => `财报季（${p}）`,
    fs_l_title: "按 FactSet 的 P/E 推算标普 500 点位（估算）",
    fs_l_intro: "每个点位 = 一年的 EPS 估算值 × FactSet 的一个前瞻 12 个月 P/E。这是乘法结果，不是预测；只在这个网页上显示。",
    fs_l_pe: "FactSet 前瞻 P/E", fs_l_pe_col: "P/E",
    fs_l_eps: eps => `EPS ${eps}（估算）`,
    fs_l_fwd: "最新一期", fs_l_10y: "10 年均值", fs_l_5y: "5 年均值",
    fs_l_low: (n, d) => `表中 ${n} 期最低（${d}）`, fs_l_high: (n, d) => `表中 ${n} 期最高（${d}）`,
    fs_l_own: "自己填 P/E", fs_l_chip: level => `现价 ${level}`,
    fs_l_now: (level, pes) => `现价 ${level} 相当于 ${pes}（估算）；点位后面的百分比是相对现价的变化。`,
    fs_l_pe_now: (label, pe) => `${label} P/E ${pe}`, fs_l_and: "、",
    fs_l_nolevel: "没有标普 500 现价，所以没有相对现价的变化。",
    fs_l_method: (cy1, cy2, end, spread) => `前瞻 P/E 是对未来 12 个月盈利的倍数：到 ${end} 年底，未来 12 个月就是 ${cy2}，` +
      `所以 ${cy2} 一列大致是 ${end} 年底在这个 P/E 下的点位；${cy1} 一列大致是 ${end} 年初（那时未来 12 个月就是 ${cy1}）在这个 P/E 下的点位。` +
      `EPS 是估算值（算法见下面的「按标普 500 现价推算」）：FactSet 的 P/E 和增速只保留一位小数，改用整月而不是天数加权，会让 EPS 和点位最多相差 ${spread}。`,
    fs_l_none: why => `算不出点位：${why}。`,
    fs_e_title: "按标普 500 现价推算",
    fs_e_level: (level, when, chg, close) => `标普 500 现价：${level}（${when}），相对 FactSet 采用的收盘价 ${close} 变化 ${chg}。`,
    fs_e_level_only: (level, when) => `标普 500 现价：${level}（${when}）。`,
    fs_e_nolevel: note => `没有标普 500 现价${note ? `（${note}）` : ""}，下表的 P/E 只按 FactSet 的收盘价计算。`,
    fs_e_nolevel_only: note => `没有标普 500 现价${note ? `（${note}）` : ""}。`,
    fs_e_none: why => `推算不了估算值（未来 12 个月和各年度）：${why}。`,
    fs_e_ntm: "未来 12 个月", fs_e_published: pe => `${pe}（FactSet）`,
    fs_e_basis: "盈利期间", fs_e_eps: "EPS（估算）", fs_e_growth: "增速（FactSet）",
    fs_e_pe_close: "P/E（FactSet 收盘价）", fs_e_pe_now: "P/E（现价）",
    fs_e_method_ntm: (close, pe) => `表中的 EPS，以及除 FactSet 自己的前瞻 P/E 以外的每个 P/E，都是根据 FactSet 的数字推算的估算值，` +
      `不是 FactSet 公布的：未来 12 个月 EPS = ${close} / ${pe}。`,
    fs_e_method_cy: (asof, w, cy1, days, ydays, w2, cy2, ntm, g, spread) =>
      `从 ${asof} 起的未来 12 个月有 ${w} 落在 ${cy1}（全年 ${ydays} 天中的 ${days} 天），${w2} 落在 ${cy2}，` +
      `所以 ${cy1} EPS = ${ntm} / (${w} + ${w2} × ${g})，${cy2} EPS = ${cy1} EPS × ${g}。` +
      `FactSet 的 P/E 和增速只保留一位小数，改用整月而不是天数加权，这两点会让年度 EPS 最多相差 ${spread}%。`,
    fs_e_nocy: why => `推算不了各年度的数字：${why}。`,
    fs_e_assume: asof => `“按现价的 P/E”假设 ${asof} 之后盈利预期没有变化。`,
    fs_e_asof: asof => `FactSet 收盘价的日期按发布前一个工作日 ${asof} 计算，没能用 FMP 的收盘价核对。`,
    fs_e_nomatch: (close, asof) => `表里 FactSet 的收盘价 ${close} 和 FMP 在发布前一周的标普 500 收盘价都对不上（可能是提取时出了错，请核对表格）；日期按发布前一个工作日 ${asof} 计算。`,
    fs_s_title: date => `${date} 一期提到的板块`, fs_s_sector: "板块（GICS）", fs_s_growth: q => `${q} EPS 增速`,
    fs_s_pe: "前瞻 P/E", fs_s_growth_q: "EPS 增速（季度）",
    fs_s_note: "FactSet 每周的正文只点名部分板块（增速和 P/E 最高、最低的几个）：这里没有的板块是那一期没有提到；变化为空，表示上一期没有提到这个板块，或者给的是另一个季度的增速。板块名称用的是 FactSet 的分类（GICS），不是 FMP 的。",
    fs_s_note_one: "FactSet 每周的正文只点名部分板块（增速和 P/E 最高、最低的几个）：这里没有的板块是那一期没有提到。板块名称用的是 FactSet 的分类（GICS），不是 FMP 的。",
    fs_tr_title: n => `最近 ${n} 期走势（新的在前）`, fs_tr_issue: "发布日期", fs_tr_close: "标普 500 收盘价",
    fs_tr_q: "季度 EPS 增速", fs_tr_cy: "年度 EPS 增速", fs_tr_cyn: "下一年 EPS 增速", fs_tr_guide: "指引：负面 / 正面",
    fs_tr_beat: "超预期比例：EPS / 营收",
    fs_n_gap: (a, b, n) => `${a} 和 ${b} 之间缺 ${n} 期。`, fs_n_warn: w => `提示：${w}`,
    fs_n_tables: (dir, n, first, last) => n === 1 ? `数据表：${dir}，只有 ${first} 这 1 期。` : `数据表：${dir}，共 ${n} 期，${first} 至 ${last}。`,
    fs_n_extract: (date, ext) => `${date} 一期的提取方式：${ext}。`, fs_n_more: "提取备注",
    fs_x_verbatim: "原文照录", fs_x_partly: "部分句子经过转述，数字的确定性稍低",
    fs_n_source: "来源：每周任务从 FactSet Earnings Insight 提取的周度数字，仅供个人分析，不要转发。原文：",
    fs_refresh: "重新读取", fs_reload_failed: "重新读取失败，显示的还是上次的数据。",
    fs_sum: (date, fwd, a5) => `${date} 一期 · 前瞻 P/E ${fwd}（5 年均值 ${a5}）`, fs_sum_now: now => `按现价估算 ${now}`,
    fs_sum_cy: s => `年度 P/E 估算：${s}`,
    fs_ch_title: "前瞻 12 个月 P/E 走势", fs_no_chart: "少于两期，画不出走势。",
    fs_ch_5y: "5 年均值", fs_ch_10y: "10 年均值", fs_ch_last: "最新一期", fs_ch_now: "按现价估算",
  },
  en: {
    title: "FMP Fundamental Analysis",
    lang_button: "中文", lang_hint: "切换到中文",
    f_symbol: "Ticker", f_peers: "Peers (optional)", ph_peers: "MSFT,GOOGL or none",
    f_discount: "Discount rate %", ph_auto: "Auto", discount_tip: "Blank = 10Y Treasury + beta × equity risk premium (7%-13%)",
    f_growth: "Growth yrs 1-5 %", f_terminal: "Terminal growth %", f_fcf: "Starting cash flow",
    opt_usual: "Capex at its average share", opt_latest: "Capex of the latest period", opt_avg3: "3-yr average",
    c_macro: "Macro backdrop", c_refresh: "Ignore cache", go: "Analyze",
    loading: sym => `Analyzing ${sym}… (first run takes about 10-30 s; faster once cached)`,
    err_contract: c => `This page shows fa-2 documents only (fundamental skill v2.0); the data it received ${c ? `is ${c}` : "has no contract field"}.`,
    notice_proxy: host => `Data comes from a <b>third-party FMP proxy</b> (${host}), not FMP's official server. Verify key figures against company filings.`,
    notice_no_route: "This data does not say whether it came from FMP's official API or a third-party proxy. Verify key figures against company filings.",
    as_of: "as of", mcap: "Mkt cap", px_time: s => `Quote ${s} ET`,
    s_pe: "P/E", s_pe_op: v => `${v} on operating profit`, s_ev: "EV/EBITDA", s_fcfy: "FCF yield", s_roic: "ROIC", s_cagr: "Revenue CAGR", s_pio: "Piotroski",
    s_fpe: "Forward P/E (next 12 months)", s_dcf: "DCF value / share",
    na_kind: "not meaningful for this type of company", na_loss: "earnings not positive", na_short: "needs at least 2 fiscal years",
    na_no_est: "needs analyst estimates for the current and next fiscal years", na_ntm_eps: "next-12-month EPS not positive or missing",
    na_dcf_negative: "not positive: net debt exceeds the discounted cash flows", na_dcf_financial: "not computed for a financial company",
    na_dcf_fcf: "starting cash flow not positive", na_dcf_nofcf: "no free cash flow for the period",
    na_dcf_inputs: "discount rate must exceed terminal growth",
    na_captive: "not meaningful with a captive finance arm", na_no_fx: "statements in another currency, no exchange rate",
    no_report: "No report text.", full_report: "Full text report",
    chart_title: "Share price", chart_daily: "Daily candles", chart_weekly: "Weekly candles", chart_close: "Daily closes", chart_aria: "Share price candlestick chart",
    p_3m: "3M", p_6m: "6M", p_ytd: "YTD", p_1y: "1Y",
    k_open: "O", k_high: "H", k_low: "L", k_close: "C", k_vol: "Vol",
    no_ohlc: "The data source returned no open, high or low prices, so this shows closing prices only.", no_prices: "No price data.",
    month: (y, m) => m === 1 ? `${y}` : ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1],
    s_range: "Forward P/E range",
    s_range_eps: ys => "EPS: " + ys.map(([fy, w]) => (w != null ? `${w}% ` : "") + `FY${fy}`).join(" + "),
    rc_tab: "Price range", rc_title: "Price range by method",
    rc_intro: "Each row is the range one method gives for the share price; none of them is a forecast. Worked out on this page only, from the fa-2.0 document and the past year's daily closes: not part of fa-2.0 or the report.",
    rc_note: "Dot = mid value (base case or current price); volatility rows: dark = 68% range, light = 95% range; vertical line = current price. Hover a row for its numbers.",
    rc_week52: "Trading range", rc_fwd_pe: "Forward P/E", rc_fwd_ev: "Forward EV/EBITDA", rc_dcf: "DCF", rc_volatility: "Volatility",
    rc_past: "Past 52 weeks", rc_now: "Now", rc_12m: "In 12 months", rc_fy_end: fy => `FY${fy} end`,
    rc_price: "Price", rc_low: "Low", rc_mid: "Mid", rc_high: "High", rc_vs: "Mid vs price",
    rc_method: "Method", rc_when: "When", rc_basis: "Basis",
    rb_ntm: "next 12 months", rb_fy_est: fy => `FY${fy} est.`,
    rb_fwd_pe: (eps, src, m) => `EPS ${eps} (${src}) x P/E ${m}`,
    rb_fwd_ev: (e, src, m) => `EBITDA ${e} (${src}) x EV/EBITDA ${m}, less net debt and minority interest`,
    rb_dcf: (r, g) => `discount rate ${r} +/-1pt, growth ${g} +/-2pt`,
    rb_volatility: (sd, lo, hi) => `price +/-1 sd at the past year's ${sd} a year; 95%: ${lo} – ${hi}`,
    rb_week52: (a, b) => `lowest / highest daily close, ${a} to ${b}`,
    fs_title: "S&P 500 earnings & valuation (FactSet Earnings Insight)",
    fs_none_short: "No FactSet tables found",
    fs_none_env: dir => `The folder ${dir} that the FACTSET_DIR environment variable points at holds no index_history.csv. Point it at the folder with the tables, or remove it to use the default folders, then restart the web server.`,
    fs_bad_short: "FactSet tables unreadable",
    fs_bad: (dir, why) => `The FactSet tables in ${dir} could not be used: ${why}.`, fs_bad_empty: "no dated issue in the table",
    fs_none: "The two weekly FactSet tables (index_history.csv and sector_history.csv) were not found. Put them in data/factset in the skill's folder, or point the FACTSET_DIR environment variable at the folder that holds them.",
    fs_looked: (list, err) => `Looked in: ${list || "none"} (${err}).`,
    fs_stale: days => `The latest issue is ${days} days old: FactSet has not published since (a holiday week, for example), or the weekly update has not added the new issue yet.`,
    fs_issue: (latest, prev) => `Latest issue in the tables: ${latest} (previous: ${prev}).`,
    fs_close_on: (close, date) => `FactSet's figures use the S&P 500 close of ${close} on ${date}.`,
    fs_gt_blended: "blended", fs_gt_estimated: "estimate",
    fs_r_fwd_pe: "Forward 12-month P/E", fs_r_fwd_pe_5y: "5-year average forward P/E", fs_r_fwd_pe_10y: "10-year average forward P/E",
    fs_r_ttm_pe: "Trailing 12-month P/E", fs_r_close: "S&P 500 close FactSet used",
    fs_r_eps_growth: (p, gt) => `${p} EPS growth${gt ? ` (${gt})` : ""}`, fs_r_rev_growth: p => `${p} revenue growth`,
    fs_r_net_margin: p => `${p} net margin`, fs_r_q_next: p => `${p} EPS growth (estimate)`, fs_r_cy: p => `${p} EPS growth`,
    fs_r_reported: p => `Reported ${p}`, fs_r_beat_eps: "Beat EPS estimates", fs_r_beat_rev: "Beat revenue estimates",
    fs_r_guidance: p => `${p} EPS guidance: negative / positive`,
    fs_cos: n => n === 1 ? "1 company" : `${n} companies`, fs_share: p => `${p} of the S&P 500`, fs_pt: "pt",
    fs_ln_nokey: "not fetched (no FMP key)", fs_ln_err: d => `not fetched: ${d}`,
    fs_ln_unavail: d => `unavailable from FMP${d ? ` (${d})` : ""}`,
    fs_lv_quote: time => time ? `FMP quote, ${time} New York time` : "FMP quote", fs_lv_close: date => `FMP close of ${date}`,
    fs_lv_given: date => `given by hand${date ? `, ${date}` : ""}`,
    fs_est_missing: "the issue lacks its close or forward P/E", fs_est_invalid: "the issue's close or forward P/E is not positive",
    fs_cy_missing: "the issue lacks next year's EPS growth", fs_cy_nolabel: "the issue does not name the calendar year of its growth", fs_cy_invalid: "the issue's growth for next year is not usable",
    fs_cy_window: (y, c) => `the next 12 months fall in ${y} and ${y + 1}, and the issue gives growth for ${c} and ${c + 1}`,
    fs_prev: s => `previous ${s}`, fs_no_level: "no current S&P 500 level",
    fs_t_fwd: "Forward 12-month P/E", fs_t_fwd_n: (a5, a10) => `5-yr avg ${a5} · 10-yr avg ${a10}`,
    fs_t_now: "Forward P/E at current level (est.)", fs_t_cy: label => `${label} P/E at current level (est.)`,
    fs_t_cy_n: (eps, growth) => `EPS ${eps} (est.)${growth ? ` · growth ${growth}` : ""}`,
    fs_t_q: (q, gt) => `${q} EPS growth${gt ? ` (${gt})` : ""}`, fs_t_ttm: "Trailing 12-month P/E",
    fs_t_beat: q => `${q} beat rate: EPS / revenue`, fs_t_reported: s => `reported: ${s}`, fs_t_guide: q => `${q} guidance: neg / pos`,
    fs_c_title: "Against the previous issue", fs_c_title_one: "This issue", fs_c_item: "Item", fs_c_change: "Change",
    fs_small: (s, q) => `Only ${s} had reported for ${q}: the beat rates rest on a small sample.`,
    fs_g_valuation: "Valuation", fs_g_earnings: "Earnings", fs_g_season: p => `Earnings season (${p})`,
    fs_l_title: "S&P 500 level at FactSet's P/Es (estimates)",
    fs_l_intro: "Each level = one calendar year's EPS estimate × one of FactSet's forward 12-month P/Es: arithmetic, not a forecast, and shown on this page only.",
    fs_l_pe: "FactSet forward P/E", fs_l_pe_col: "P/E",
    fs_l_eps: eps => `EPS ${eps} (est.)`,
    fs_l_fwd: "Latest issue", fs_l_10y: "10-year average", fs_l_5y: "5-year average",
    fs_l_low: (n, d) => `Lowest of the tables' ${n} issues (${d})`, fs_l_high: (n, d) => `Highest of the tables' ${n} issues (${d})`,
    fs_l_own: "Your P/E", fs_l_chip: level => `now ${level}`,
    fs_l_now: (level, pes) => `The current level, ${level}, is ${pes} (estimates); the percentage after each level is its change from the current one.`,
    fs_l_pe_now: (label, pe) => `a ${label} P/E of ${pe}`, fs_l_and: " and ",
    fs_l_nolevel: "No current S&P 500 level, so no change from it.",
    fs_l_method: (cy1, cy2, end, spread) => `A forward P/E is a multiple of the next 12 months' earnings: at the end of ${end} those are ${cy2}'s, ` +
      `so the ${cy2} column is roughly the level at the end of ${end} at that P/E, and the ${cy1} column roughly the level at the start of ${end} (when the next 12 months were ${cy1}). ` +
      `The EPS are estimates (method under "Estimates at the current S&P 500 level" below): the one-decimal rounding of FactSet's P/E and growth, and a weighting by whole months instead of days, move them, and the levels, by up to ${spread}.`,
    fs_l_none: why => `No levels: ${why}.`,
    fs_e_title: "Estimates at the current S&P 500 level",
    fs_e_level: (level, when, chg, close) => `S&P 500 now: ${level} (${when}), ${chg} from FactSet's close of ${close}.`,
    fs_e_level_only: (level, when) => `S&P 500 now: ${level} (${when}).`,
    fs_e_nolevel: note => `No current S&P 500 level${note ? ` (${note})` : ""}; the P/E below is at FactSet's close only.`,
    fs_e_nolevel_only: note => `No current S&P 500 level${note ? ` (${note})` : ""}.`,
    fs_e_none: why => `No estimates: ${why}.`,
    fs_e_ntm: "Next 12 months", fs_e_published: pe => `${pe} (FactSet)`,
    fs_e_basis: "Earnings", fs_e_eps: "EPS (est., USD)", fs_e_growth: "Growth (FactSet)",
    fs_e_pe_close: "P/E at FactSet's close", fs_e_pe_now: "P/E now",
    fs_e_method_ntm: (close, pe) => `The EPS, and every P/E but FactSet's own forward P/E, are estimates worked out from ` +
      `FactSet's figures, not published by FactSet: next-12-month EPS = ${close} / ${pe}.`,
    fs_e_method_cy: (asof, w, cy1, days, ydays, w2, cy2, ntm, g, spread) =>
      `The next 12 months from ${asof} count ${w} of ${cy1} (${days} of ${ydays} days) and ${w2} of ${cy2}, ` +
      `so ${cy1} EPS = ${ntm} / (${w} + ${w2} x ${g}) and ${cy2} EPS = ${cy1} EPS x ${g}. ` +
      `The one-decimal rounding of FactSet's P/E and growth, and a weighting by whole months instead of days, move the calendar-year EPS by up to ${spread}%.`,
    fs_e_nocy: why => `No calendar-year estimates: ${why}.`,
    fs_e_assume: asof => `P/E now assumes the estimates have not changed since ${asof}.`,
    fs_e_asof: asof => `FactSet's close date is taken as ${asof}, the weekday before the issue; it could not be checked against FMP's closes.`,
    fs_e_nomatch: (close, asof) => `FactSet's close of ${close} matches none of FMP's S&P 500 closes in the week before the issue (check the table for an extraction slip); its date is taken as ${asof}, the weekday before the issue.`,
    fs_s_title: date => `Sectors in the ${date} issue`, fs_s_sector: "Sector (GICS)", fs_s_growth: q => `${q} EPS growth`,
    fs_s_pe: "Forward P/E", fs_s_growth_q: "EPS growth (quarter)",
    fs_s_note: "FactSet's text names only some sectors each week (the highest and lowest growth and P/E): a sector missing here was not in the text, and a blank change means the previous issue did not name it, or gave its growth for another quarter. Sector names are FactSet's (GICS), not FMP's.",
    fs_s_note_one: "FactSet's text names only some sectors each week (the highest and lowest growth and P/E): a sector missing here was not in the text. Sector names are FactSet's (GICS), not FMP's.",
    fs_tr_title: n => n === 1 ? "Trend (1 issue)" : `Trend (last ${n} issues, newest first)`, fs_tr_issue: "Issue", fs_tr_close: "S&P 500 close",
    fs_tr_q: "Quarter EPS growth", fs_tr_cy: "CY EPS growth", fs_tr_cyn: "Next CY EPS growth", fs_tr_guide: "Guidance neg / pos",
    fs_tr_beat: "Beat rate: EPS / revenue",
    fs_n_gap: (a, b, n) => `No issue between ${a} and ${b} (${n} missing).`, fs_n_warn: w => `Warning: ${w}`,
    fs_n_tables: (dir, n, first, last) => n === 1 ? `Tables: ${dir}, 1 issue, of ${first}.` : `Tables: ${dir}, ${n} issues from ${first} to ${last}.`,
    fs_n_extract: (date, ext) => `Extraction of the ${date} issue: ${ext}.`, fs_n_more: "extraction notes",
    fs_x_verbatim: "verbatim", fs_x_partly: "partly paraphrased (some sentences restated; figures a little less certain)",
    fs_n_source: "Source: weekly figures the weekly task extracted from FactSet Earnings Insight; for personal analysis, not for redistribution. Original:",
    fs_refresh: "Reload", fs_reload_failed: "Reload failed: this is still the earlier data.",
    fs_sum: (date, fwd, a5) => `${date} issue · forward P/E ${fwd} (5-yr avg ${a5})`, fs_sum_now: now => `est. at current level ${now}`,
    fs_sum_cy: s => `est. calendar-year P/E: ${s}`,
    fs_ch_title: "Forward 12-month P/E", fs_no_chart: "Fewer than two issues: no trend to draw.",
    fs_ch_5y: "5-yr avg", fs_ch_10y: "10-yr avg", fs_ch_last: "latest issue", fs_ch_now: "now (est.)",
  },
};

// Whole cells, labels and headings (matched after trimming).
const ZH_EXACT = new Map(Object.entries({
  // section headings (the "N. " prefix is handled separately)
  "Growth": "增长",
  "Profitability & returns": "盈利能力与回报",
  "Balance sheet & liquidity": "资产负债与流动性",
  "Cash flow quality & capital allocation": "现金流质量与资本配置",
  "Valuation": "估值",
  "Forward multiples": "前瞻倍数",
  "Industry & sector P/E": "行业与板块 P/E",
  "Quality scores": "质量评分",
  "Analyst consensus": "分析师预期",
  "Peer comparison": "同行对比",
  "Rates & macro backdrop": "利率与宏观背景",
  "Data notes": "数据说明",
  "Treasury yields": "国债收益率",
  "Policy rate, jobs and prices (economic-indicators, latest two readings)": "政策利率、就业与物价（经济指标，最近两期）",
  "Latest key US releases (economic calendar, last 60 days)": "美国关键数据最新公布值（经济日历，近 60 天）",
  "Next key US events (next 3 weeks)": "接下来的美国关键数据（未来 3 周）",
  "Price performance": "股价表现",
  // table headers
  "Metric": "指标", "CAGR": "复合增速", "Multiple": "倍数", "Now": "当前", "Hist. median": "历史中位数",
  "Hist. range": "历史区间", "Now vs median": "当前 vs 中位数", "Measure": "项目", "Value": "数值",
  "Test": "检验项", "Result": "结果", "Assumption": "假设", "FY": "财年", "EPS est. (low-high)": "EPS 预期（低-高）",
  "Fwd P/E": "前瞻 P/E", "Revenue est.": "营收预期", "Rev. growth": "营收增速", "# analysts": "分析师人数",
  "Ticker": "代码", "Mkt cap": "市值", "Rev YoY": "营收同比", "Gross m.": "毛利率", "Op m.": "营业利润率",
  "ND/EBITDA": "净负债/EBITDA", "Percentile in hist.": "历史分位", "1y ago": "1 年前", "Return": "涨跌幅",
  "YTD": "年初至今", "Yield": "期限", "Indicator": "指标", "Latest": "最新", "Period": "期间", "Previous": "前值",
  "Change": "变化", "Release": "数据", "Event": "事件", "Released (UTC)": "公布时间（UTC）", "Actual": "实际值",
  "Consensus": "预期值", "When (UTC)": "时间（UTC）", "Impact": "影响",
  "Based on": "依据", "Figure used": "所用数值", "EBITDA est.": "EBITDA 预期", "r \\ g": "折现率 \\ 增速",
  "Item": "项目", "Analysts": "分析师", "Reported": "公布值", "Gap": "差距",
  // growth / profitability / balance sheet / cash flow rows
  "Last column: compound annual growth (CAGR), which needs at least 2 fiscal years.":
    "最后一列是复合增速（CAGR），至少需要 2 个财年的数据。",
  "Revenue": "营收", "Revenue YoY": "营收同比", "Gross profit": "毛利", "Operating income": "营业利润",
  "Net income": "净利润", "EPS (diluted)": "EPS（稀释）", "EPS YoY": "EPS 同比", "Free cash flow": "自由现金流",
  "Diluted shares": "稀释股数", "Gross margin": "毛利率", "Operating margin": "营业利润率", "Net margin": "净利率",
  "EBITDA margin": "EBITDA 利润率", "FCF margin": "FCF 利润率", "R&D % revenue": "研发占营收",
  "ROIC (after tax)": "ROIC（税后）", "Cash & ST investments": "现金及短期投资", "Total debt": "总债务",
  "Net debt (neg = net cash)": "净债务（负数 = 净现金）", "Net debt / EBITDA": "净债务 / EBITDA",
  "Debt / equity": "债务 / 股东权益", "Current ratio": "流动比率", "Quick ratio": "速动比率",
  "Interest coverage (EBIT/int.)": "利息覆盖倍数（EBIT / 利息）", "Shareholders' equity": "股东权益",
  "Goodwill & intangibles": "商誉及无形资产", "Operating cash flow": "经营现金流", "Capex": "资本开支",
  "Capex % revenue": "资本开支占营收", "FCF / net income": "FCF / 净利润", "Stock comp % revenue": "股权激励占营收",
  "Buybacks": "回购", "Dividends": "分红", "Share count YoY": "股数同比",
  // last quarters, long record, revenue by business and by region
  "EPS announced / analysts' average": "公布的 EPS / 分析师平均预期",
  "Revenue against the analysts' average": "营收比分析师平均预期",
  "Lowest": "最低", "Median": "中位数", "Highest": "最高", "Line": "项目", "YoY": "同比", "Share": "占比",
  "FMP has no list of the year before, so there is no growth per line.": "FMP 没有前一年的列表，所以不给各项增速。",
  "Not in FMP's list": "FMP 列表里没有的部分", "Revenue rose in every year.": "营收每年都在增长。",
  "Next report: FMP has no date yet.": "下次财报：FMP 还没有日期。",
  "United States": "美国", "Outside the US": "美国以外", "Canada": "加拿大", "North America": "北美",
  "United States and Canada": "美国和加拿大", "Americas": "美洲", "Americas Excluding United States": "美洲（不含美国）",
  "Latin America": "拉丁美洲", "Mexico": "墨西哥",
  "Brazil": "巴西", "Europe": "欧洲", "EMEA": "欧洲、中东和非洲", "Europe, Middle East and Africa": "欧洲、中东和非洲",
  "Europe Middle East and Africa": "欧洲、中东和非洲",
  "United Kingdom": "英国", "Germany": "德国", "France": "法国", "Netherlands": "荷兰", "Middle East": "中东",
  "Africa": "非洲", "Middle East and Africa": "中东和非洲", "Asia": "亚洲", "Asia Pacific": "亚太",
  "Greater China": "大中华区", "China": "中国", "Hong Kong": "香港", "Taiwan": "台湾", "Japan": "日本",
  "South Korea": "韩国", "India": "印度", "Singapore": "新加坡", "Australia": "澳大利亚", "Rest of Asia": "亚洲其他地区",
  "Rest of World": "世界其他地区", "Rest of the World": "世界其他地区", "International": "国际", "Other Countries": "其他国家",
  "All Other Countries": "其他国家",
  // valuation measures
  "P/E on operating profit": "P/E（按经营利润）",
  "Enterprise value": "企业价值", "EV / sales": "EV / 营收", "Earnings yield": "盈利收益率", "FCF yield": "FCF 收益率",
  "Dividend yield (cash paid)": "股息率（实付现金）",
  "Shareholder yield (div + buyback - issuance)": "股东回报率（分红 + 回购 - 增发）",
  "(History = price on each fiscal-year-end date x that year's fundamentals.)": "（历史值 = 每个财年末的股价 × 当年的财务数据。）",
  // Piotroski
  "Operating cash flow > 0": "经营现金流 > 0", "ROA improved": "ROA 提升",
  "Cash flow > net income (accruals)": "现金流 > 净利润（应计项）", "Long-term leverage fell": "长期杠杆下降",
  "Current ratio improved": "流动比率提升", "No net share dilution": "股本没有净稀释",
  "Gross margin improved": "毛利率提升", "Asset turnover improved": "资产周转率提升",
  "pass": "通过", "fail": "未通过",
  "Piotroski F-score: needs at least 2 fiscal years.": "Piotroski F-score：至少需要 2 个财年的数据。",
  "Altman Z: not available (needs working capital, retained earnings, EBIT, revenue, total assets and total liabilities).":
    "Altman Z：无法计算（需要营运资本、留存收益、EBIT、营收、总资产和总负债）。",
  "(Altman Z was built for industrial companies and is not meaningful for this type of company.)":
    "（Altman Z 是为工业企业设计的，对这类公司没有意义。）",
  "(Altman Z is not meaningful for a company with a captive finance arm: the arm's loan book is in its assets and liabilities.)":
    "（这家公司有自有金融子公司，放贷业务的贷款和借款都在资产负债表里，Altman Z 没有意义。）",
  // DCF
  "FCF-based, 10 years + terminal value.": "基于自由现金流，10 年 + 永续价值。",
  "Capex at its average share of revenue": "资本开支换成平均占比", "Stock-based compensation": "股权激励",
  "Net interest after tax, counted through net debt": "税后净利息（在净债务里算，不重复扣）",
  "Starting cash flow": "起始现金流", "Free cash flow, average of the last 3 fiscal years": "自由现金流（近 3 个财年平均）",
  "n/a (FMP gives none)": "无（FMP 没有提供）",
  "Minority interests deducted": "扣除的少数股东权益", "Preferred stock deducted": "扣除的优先股",
  "Long-term investments, not counted": "长期投资（没有算进去）",
  "Starting FCF": "起始 FCF", "Growth yrs 1-5": "第 1-5 年增速", "Growth yrs 6-10": "第 6-10 年增速",
  "Discount rate": "折现率", "Net debt deducted": "扣除的净债务", "Shares": "股数",
  "Value per share (rows = discount rate, columns = growth yrs 1-5):": "每股价值（行 = 折现率，列 = 第 1-5 年增速）：",
  "Financial-sector company: an FCF-based DCF is not meaningful, so none is computed.":
    "金融类公司：基于自由现金流的 DCF 没有意义，所以不计算。",
  "The starting cash flow is not positive, so no DCF is computed.": "起始现金流不是正数，所以不计算 DCF。",
  "FMP has no free cash flow for the period the valuation uses, so no DCF is computed.":
    "FMP 没有估值所用这一期的自由现金流，所以不计算 DCF。",
  "Industrial company with a captive finance arm: its loan book's debt and cash flows are in the consolidated figures, so an FCF-based DCF is not meaningful and none is computed.":
    "有自有金融子公司的工业企业：放贷业务的债务和现金流都在合并报表里，基于自由现金流的 DCF 没有意义，所以不计算。",
  "The statements are in another currency than the price and FMP has no exchange rate, so no DCF is computed.":
    "财报和股价是两种币种，FMP 又没有汇率，所以不计算 DCF。",
  "DCF inputs invalid (discount rate must exceed terminal growth).": "DCF 参数无效（折现率必须高于永续增速）。",
  "DCF not available.": "无法计算 DCF。",
  "Reverse DCF: the implied growth is below -50% a year, outside the range searched.":
    "反向 DCF：隐含增速低于每年 -50%，超出了搜索范围。",
  "Reverse DCF: the implied growth is above 100% a year, outside the range searched.":
    "反向 DCF：隐含增速高于每年 100%，超出了搜索范围。",
  "Reverse DCF: not computable.": "反向 DCF：无法计算。",
  // forward multiples
  "Needs analyst estimates for the current and next fiscal years (not on this FMP plan or none published); forward multiples not available.":
    "需要本财年和下一财年的分析师预期（套餐不含或没有发布），算不了前瞻倍数。",
  "Not enough positive-earnings price history for a distribution of the forward multiples (needs about 6 months).":
    "盈利为正的历史股价数据不够（约需 6 个月），算不了前瞻倍数的分布。",
  "Forward P/E each day = close / next-12-month EPS: the fiscal year in progress and the one after it, weighted by the time left in the year (reported EPS once a year is reported, the analysts' average otherwise). This is how published forward P/E histories are built; a single fiscal year's EPS would make the multiple jump at every year end for a fast grower and skew the range.":
    "每天的前瞻 P/E = 当天收盘价 ÷ 未来 12 个月 EPS：当天所在财年和下一财年按该财年剩余时间加权（已公布的财年用实际数，其余用分析师平均预期）。市面上的前瞻 P/E 历史都是这么算的；如果只用单个财年的 EPS，高增长公司的倍数会在每个财年末跳一下，把区间拉偏。",
  "n/a = the EPS or EBITDA used is zero or negative (or missing), so there is no multiple.":
    "n/a = 所用的 EPS 或 EBITDA 为零或负数（或缺失），所以没有倍数。",
  "n/a = the statements are in another currency than the price and FMP has no exchange rate, so no multiple is computed.":
    "n/a = 财报和股价是两种币种，FMP 又没有汇率，所以不计算倍数。",
  "EV each day = price x shares + net debt + minority interest of the latest reported fiscal year; next-12-month EBITDA as for EPS above.":
    "每天的 EV = 股价 × 股数 + 净债务 + 少数股东权益（都用最近一个已公布财年的数）；未来 12 个月 EBITDA 的算法和上面的 EPS 一样。",
  // analyst / peers
  "No analyst estimates (not on this FMP plan, or none published).": "没有分析师预期（套餐不含，或没有发布）。",
  "The analysts use another revenue basis (often net instead of gross revenue), so the first year's revenue growth above is measured from their figure.":
    "分析师用的营收口径不同（通常是净额而不是总额），所以上表第一年的营收增速是从他们的数字算起的。",
  "A gap in EPS or EBITDA usually means the estimates are on an adjusted (non-GAAP) basis, for example before stock-based compensation.":
    "EPS 或 EBITDA 有差距，通常是因为预期用的是调整后（非 GAAP）口径，比如不扣股权激励。",
  "Each company's last fiscal year, same method for all (* = this company).": "各公司都用最近一个财年，算法相同（* = 本公司）。",
  "Peer median": "同行中位数",
  "no data (plan restriction or unknown ticker)": "无数据（套餐限制或代码有误）",
  // sector & industry
  "No industry or sector data: market data was skipped (--no-market).": "没有行业和板块数据：跳过了市场数据（--no-market）。",
  "Industry (equal-weight)": "行业（等权）", "Sector (equal-weight)": "板块（等权）", "S&P 500 (SPY)": "标普 500（SPY）",
  // rates & macro
  "10Y-2Y spread": "10Y-2Y 利差", "10Y-3M spread": "10Y-3M 利差",
  "The curve is inverted (10Y below 2Y).": "收益率曲线倒挂（10 年期低于 2 年期）。",
  "Treasury rates not available.": "没有拿到国债收益率数据。",
  "Fed funds rate (effective, monthly)": "联邦基金有效利率（月度）", "Unemployment rate": "失业率",
  "CPI index (1982-84=100)": "CPI 指数（1982-84=100）",
  "Fed rate decision": "美联储利率决议", "CPI YoY": "CPI 同比", "Core CPI YoY": "核心 CPI 同比", "CPI MoM": "CPI 环比",
  "Core CPI MoM": "核心 CPI 环比", "PPI YoY": "PPI 同比", "Core PPI YoY": "核心 PPI 同比", "PPI MoM": "PPI 环比",
  "Core PPI MoM": "核心 PPI 环比", "PCE price index YoY": "PCE 物价指数同比", "Core PCE price index YoY": "核心 PCE 物价指数同比",
  "Core PCE price index MoM": "核心 PCE 物价指数环比", "Nonfarm payrolls": "非农就业人数",
  "GDP growth (QoQ, annualized)": "GDP 环比折年率", "FOMC minutes": "FOMC 会议纪要",
  "Economic calendar not available (no US events returned).": "没有拿到经济日历（没有返回美国事件）。",
  "No key releases found in the last 60 days of the calendar.": "近 60 天的日历里没有找到关键数据。",
  "None of the tracked events is scheduled in the next 3 weeks.": "未来 3 周没有跟踪的关键数据。",
  // data notes
  "Data route: official FMP API.": "数据来源：FMP 官方 API。",
  "Treasury, sector and industry data skipped (--no-market).": "跳过了国债、板块和行业数据（--no-market）。",
  "Source: Financial Modeling Prep. Computed figures are approximations; verify against filings before acting.":
    "数据源：Financial Modeling Prep。计算结果是近似值，做决定前请对照财报核实。",
}));

const ZONE = { safe: "安全", grey: "灰色", distress: "危险" };
const SECTORS = {
  "Basic Materials": "基础材料", "Communication Services": "通信服务", "Consumer Cyclical": "可选消费",
  "Consumer Defensive": "必需消费", "Energy": "能源", "Financial Services": "金融服务", "Healthcare": "医疗保健",
  "Industrials": "工业", "Real Estate": "房地产", "Technology": "科技", "Utilities": "公用事业",
};
const sectorZh = s => SECTORS[s] ? `${SECTORS[s]}（${s}）` : s;
// FactSet's sector names (GICS), as in its weekly tables
const GICS_ZH = {
  "Communication Services": "通信服务", "Consumer Discretionary": "可选消费", "Consumer Staples": "必需消费",
  "Energy": "能源", "Financials": "金融", "Health Care": "医疗保健", "Industrials": "工业",
  "Information Technology": "信息技术", "Materials": "原材料", "Real Estate": "房地产", "Utilities": "公用事业",
};
const gicsZh = s => GICS_ZH[s] || s;
// Company types other than "general" and the measures that do not apply to them, as facts_report.py names them.
const KIND_ZH = {
  "Financial company": "金融公司",
  "Fee-based financial company (exchange, data provider, insurance broker, payment network or asset manager), analysed like other companies; clearing margin and client money may sit on its balance sheet":
    "收费型金融公司（交易所、数据服务商、保险经纪、支付网络或资产管理公司），按普通公司分析；清算保证金和客户资金可能记在它的资产负债表上",
  "REIT; net income is after property depreciation": "REIT；净利润已扣除物业折旧",
  "Regulated utility, capital-heavy": "受监管的公用事业公司，资本密集",
};
const MEASURE_ZH = {
  "gross margin": "毛利率", "EV / sales": "EV / 营收", "free cash flow": "自由现金流", "current ratio": "流动比率",
  "quick ratio": "速动比率", "interest coverage": "利息保障倍数", "net debt": "净债务", "net debt / EBITDA": "净债务 / EBITDA",
  "debt / equity": "债务 / 股东权益", "enterprise value": "企业价值",
};
const measuresZh = names => names.split(", ").map(x => MEASURE_ZH[x] || x).join("、");
// Why a multiple history is not comparable (facts_report.py HISTORY_PROBLEMS).
const HISTORY_ZH = {
  "The share counts in the statements do not match today's share basis (for example a stock split the statements do not reflect, an ADR ratio or several share classes)":
    "财报里的股数和现在的股本口径对不上（比如财报没有反映拆股、ADR 换股比例或多类股票）",
  "The price history has a one-day fall of more than 50% or rise of more than 100% (possibly a stock split the prices do not reflect)":
    "股价历史里有单日跌超过 50% 或涨超过 100% 的情况（可能是股价没有按拆股调整）",
  "The statements are in another currency than the price and FMP has no exchange rate":
    "财报和股价是两种币种，FMP 又没有汇率",
};
// Why the forward P/E's history uses diluted EPS for the reported years (facts_report.py EPS_REASONS).
const EPS_REASONS_ZH = {
  "the company reports in another currency than its price, and FMP does not say which one its quarterly EPS list is in":
    "公司财报和股价是两种币种，FMP 又没有说明每季 EPS 用的是哪一种",
  "FMP gave no quarterly EPS announcements for the company": "FMP 没给出这家公司每季公布的 EPS",
  "FMP's list of the quarterly EPS the company announced has gaps": "FMP 的每季 EPS 列表有缺口",
  "there is no analysts' figure for the last reported year to check the announced EPS against":
    "没有分析师对最近一个已公布财年的数字，没法核对公司公布的 EPS",
  "the quarterly EPS the company announced does not add up to the analysts' figure for the last reported year":
    "公司每季公布的 EPS 加起来，和分析师对最近一个已公布财年的数字对不上",
};
// The last quarters, and why a revenue split is not shown (facts_report.py STATEMENT_NAMES, SPLIT_PROBLEMS).
const PERIOD_ZH = { quarter: "季度", "half-year": "半年", year: "年度" };
const STATEMENT_ZH = { "revenue": "营收", "operating income": "营业利润", "net income": "净利润", "free cash flow": "自由现金流" };
const listZh = s => s.replace(/ \(([^)]+)\)/g, "（$1）").replace(/, /g, "、");
const splitZh = why => ({
  "FMP has none for this company": "FMP 没有这家公司的数据",
  "FMP's list has one line only": "FMP 的列表只有一项",
  "FMP's list repeats the one by business": "FMP 给的就是分业务的列表",
})[why] || why.replace(/^the newest one FMP has is of (\S+)$/, "FMP 最新的一份是 $1 的")
  .replace(/^FMP's list covers (\S+) of the revenue$/, "FMP 的列表只覆盖营收的 $1")
  .replace(/^lines of FMP's list overlap \(they add up to (\S+) of the revenue\)$/, "FMP 列表里的各项有重叠（加起来是营收的 $1）");
// FMP economic-calendar event names (period suffix removed, lower-cased) for the key US releases.
const EVENTS = {
  "fed interest rate decision": "美联储利率决议", "fomc minutes": "FOMC 会议纪要",
  "inflation rate yoy": "CPI 同比", "core inflation rate yoy": "核心 CPI 同比",
  "inflation rate mom": "CPI 环比", "core inflation rate mom": "核心 CPI 环比",
  "cpi yoy": "CPI 同比", "core cpi yoy": "核心 CPI 同比", "cpi mom": "CPI 环比", "core cpi mom": "核心 CPI 环比",
  "producer price index yoy": "PPI 同比", "producer price index mom": "PPI 环比",
  "ppi yoy": "PPI 同比", "ppi mom": "PPI 环比", "core ppi yoy": "核心 PPI 同比", "core ppi mom": "核心 PPI 环比",
  "pce price index yoy": "PCE 物价指数同比", "pce price index mom": "PCE 物价指数环比",
  "core pce price index yoy": "核心 PCE 物价指数同比", "core pce price index mom": "核心 PCE 物价指数环比",
  "non farm payrolls": "非农就业人数", "nonfarm payrolls": "非农就业人数", "unemployment rate": "失业率",
  "gdp growth rate qoq": "GDP 环比折年率", "gdp growth rate qoq adv": "GDP 环比折年率（初值）",
  "gdp growth rate qoq 2nd est": "GDP 环比折年率（修正值）", "gdp growth rate qoq final": "GDP 环比折年率（终值）",
};
const MONTHS = { Jan: 1, Feb: 2, Mar: 3, Apr: 4, May: 5, Jun: 6, Jul: 7, Aug: 8, Sep: 9, Oct: 10, Nov: 11, Dec: 12 };
function eventZh(name) {
  const m = name.match(/^(.*?)(?:\s*\((\w{3}|Q[1-4])\))?$/);
  if (!m) return name;  // "." stops at a line break inside the text (\r, U+2028, U+2029): not an event name
  const base = EVENTS[m[1].toLowerCase().replace(/-/g, " ").replace(/\s+/g, " ").trim()];
  if (!base) return name;
  const period = m[2] ? (MONTHS[m[2]] ? `${MONTHS[m[2]]} 月` : m[2]) : "";
  return period ? `${base}（${period}）` : base;
}

// Sentence templates and fragments, applied in order to text not matched above.
const ZH_RULES = [
  // header, growth, valuation
  [/^(.+?) \/ (.+) \| ([^|]+) \| Price (\S+(?: [A-Z]{3})?) \| Market cap (\S+) \| Beta (\S+)$/,
    (m, sector, industry, ex, px, cap, beta) => `${sectorZh(sector)} / ${industry} | ${ex} | 股价 ${px} | 市值 ${cap} | Beta ${beta}`],
  [/^Data basis: annual (\S+)(?: in (\S+))?(?:, converted from (\S+))?(?: \+ TTM to (\S+)( \(two half-years\))?| \(TTM unavailable: using last fiscal year\))\. Valuation uses (\S+) figures\. As of (\S+)\.$/,
    (m, years, ccy, from, ttm, halves, basis, asOf) => `数据口径：${years} 年报` + (ccy ? `，币种 ${ccy}` : "") +
      (from ? `（由 ${from} 换算）` : "") +
      (ttm ? `，另加截至 ${ttm} 的 TTM` + (halves ? "（两个半年）" : "") : "（没有 TTM 数据，用最近一个财年）") +
      `。估值用 ${basis} 的数据。数据截至 ${asOf}。`],
  [/^Method version (\S+)\.$/, "方法版本：$1。"],
  [/^Next report: (\S+) \(FMP's date, which can still move\)\.(?: Analysts' average for it: (.+)\.)?$/,
    (m, day, average) => `下次财报：${day}（FMP 给的日期，可能会变）。` +
      (average ? `分析师平均预期：${average.replace("revenue", "营收").replace(", ", "，")}。` : "")],
  [/^SEC filings: (.+)\.$/, (m, links) => "SEC 公告：" + links.replace("[all filings]", "[全部公告]").replace(/, \[/g, "、[")
    .replace(/ of ([\d-]+) with the latest results/, "（$1，最新业绩）").replace(/ of ([\d-]+)/g, "（$1）") + "。"],
  [/^\*\*Newest cash flow statement missing:\*\* FMP has the income statement to (\S+) but not the cash flow statement yet, so (?:the figures stop at (\S+)|(.+) has no free cash flow figures)\.$/,
    (m, end, used, fy) => `**最新一期缺现金流量表：** FMP 已有截至 ${end} 的利润表，还没有现金流量表，所以` +
      (used ? `这里的数据只到 ${used}。` : ` ${fy} 没有自由现金流数据。`)],
  [/^\*\*Company type:\*\* (.+?)\.( Revenue is net of interest expense \(FMP's revenue, which includes interest income, less interest expense\), roughly as banks report it and analysts forecast it; margins, growth and P\/S use it\.)?(?: Not meaningful for this type of company: (.+)\.)?$/,
    (m, kind, net, names) => `**公司类型：** ${KIND_ZH[kind] || kind}。` +
      (net ? "营收按扣除利息支出的净额计（FMP 的营收含利息收入，这里减去利息支出），大致和银行自己的口径、分析师预测的口径一致；利润率、增速和 P/S 都用它。" : "") +
      (names ? `对这类公司没有意义的指标：${measuresZh(names)}。` : "")],
  [/^\*\*Captive finance arm:\*\* the company lends to its customers and dealers \(vehicle or equipment loans and leases\), and that lender's borrowing is in the consolidated debt\.(?: Not meaningful for this company: (.+)\.)?$/,
    (m, names) => "**自有金融子公司：** 公司向客户和经销商放贷（车辆或设备贷款和租赁），这块放贷业务的借款算在合并报表的债务里。" +
      (names ? `对这家公司没有意义的指标：${measuresZh(names)}。` : "")],
  [/^Last column: compound annual growth \(CAGR\) over (\d+) years?, (\S+) to (\S+)\.$/, "最后一列是 $2 至 $3 的 $1 年复合增速（CAGR）。"],
  [/^Price (\S+(?: [A-Z]{3})?), (\S+) fundamentals\.$/, "股价 $1，基于 $2 的财务数据。"],
  [/^(.+), so the (fiscal-year-end|multiple) history is not comparable( and no distribution is shown)?\.$/,
    (m, why, which, none) => HISTORY_ZH[why] ? `${HISTORY_ZH[why]}，${which === "multiple" ? "" : "财年末的"}历史倍数没法比` +
      (none ? "，所以不显示分布" : "") + "。" : m],
  [/^\*\*Non-operating items:\*\* (?:(\S+) of the (\S+) pre-tax profit of (\S+) \((\S+)\) came from items outside operating income \(for example gains on investments, a share in other companies' profits, interest income or a one-time payment\)|items outside operating income \(for example losses on investments, a write-down or a one-time charge\) took (\S+) off the (\S+) pre-tax profit, leaving (\S+))\. (?:Without them(?:, and with tax at (\S+) instead of the reported (\S+),)? the P\/E is (\S+), not (\S+)|Without them there is no profit, so no P\/E)\.$/,
    (m, gain, p1, profit, share, loss, p2, left, rate, tax, pe, was) => "**营业外项目：** " +
      (gain ? `${p1} 税前利润 ${profit} 里有 ${gain}（${share}）来自营业利润以外的项目（比如投资收益、联营公司的利润、利息收入或一次性收款）。`
        : `营业利润以外的项目（比如投资亏损、减值或一次性费用）让 ${p2} 税前利润少了 ${loss}，剩 ${left}。`) +
      (pe ? `不算这些${rate ? `，并且税率按 ${rate} 算（公布的是 ${tax}）` : ""}，P/E 是 ${pe}，不是 ${was}。`
        : "不算这些就没有利润，也就没有 P/E。")],
  // last quarters, long record, revenue by business and by region
  [/^Last (\d+) (quarter|half-year)s$/, (m, n, one) => `最近 ${n} 个${PERIOD_ZH[one]}`],
  [/^Long record, (\S+) to (\S+)$/, "长期记录，$1 至 $2"],
  [/^Revenue by (business|region), (\S+)$/, (m, by, fy) => `${by === "business" ? "分业务" : "分地区"}营收，${fy}`],
  [/^(\S+) \((FY\d{4})\)$/, "$1（$2）"],
  [/^(\d+) smaller lines together$/, "其余 $1 项合计"],
  [/^The EPS the company announced was above the analysts' average in (\d+) of (\d+) (quarter|half-year)s(?:, its revenue in (\d+) of (\d+))?\. Announced EPS is often adjusted: compare it with the analysts' average, not with the diluted EPS\.(?: FMP gives both in (\S+) at the exchange rates of the time\.)?$/,
    (m, a, n, one, b, of, ccy) => `${n} 个${PERIOD_ZH[one]}里，公司公布的 EPS 有 ${a} 个高于分析师平均预期` +
      (b ? `，营收 ${of} 个里有 ${b} 个` : "") + "。公布的 EPS 常常是调整后的数字：只和分析师预期比，不要和稀释 EPS 比。" +
      (ccy ? `这两个数字 FMP 都是按当时的汇率以 ${ccy} 给出的。` : "")],
  [/^The announced EPS of these (quarter|half-year)s includes items outside operating income, which analysts do not usually forecast \(their share of the pre-tax profit in brackets\): (.+)\.$/,
    (m, one, list) => `这些${PERIOD_ZH[one]}公布的 EPS 含有营业利润以外的项目，分析师通常不预测它们（括号里是它们占税前利润的比例）：${listZh(list)}。`],
  [/^Revenue changed abruptly in (.+): see in the filing whether a business was bought, sold or spun off, because FMP does not always restate the (quarter|half-year)s before\.$/,
    (m, list, one) => `营收在 ${listZh(list)}突然变化：请到财报原文里看是不是买入、卖出或分拆了业务，FMP 不一定会重列之前的${PERIOD_ZH[one]}。`],
  [/^The (quarter|half-year)s add up to another figure than the annual statement: (.+)\. One of the two was restated, or FMP counts an item in one of them alone(, so there is no growth rate where revenue differs)?\.$/,
    (m, one, list, yoy) => `各${PERIOD_ZH[one]}加起来和年报对不上：` + list.split(/, (?=FY)/).map(x =>
      x.replace(/^(\S+) (.+) \((\S+) against (\S+)\)$/, (_, fy, name, sum, annual) =>
        `${fy} ${STATEMENT_ZH[name] || name}（合计 ${sum}，年报 ${annual}）`)).join("、") +
      "。其中一边重列过，或者有的项目 FMP 只计入了一边" + (yoy ? "，所以营收对不上的地方不给增速。" : "。")],
  [/^Gross margin is left out: it jumps from one (quarter|half-year|year) to the next while the operating margin does not, so FMP seems to sort costs differently in them\.$/,
    (m, one) => `不显示毛利率：相邻${PERIOD_ZH[one]}之间毛利率大幅跳动，营业利润率却没有跟着动，看来 FMP 对成本的归类前后不一致。`],
  [/^Revenue fell in (.+)\.$/, (m, list) => `营收下降的年份：${listZh(list)}。`],
  [/^Free cash flow was negative in (.+)\.$/, (m, list) => `自由现金流为负的年份：${listZh(list)}。`],
  [/^EPS and shares are left out: a listing, a merger or a stock split changed the share count before (\S+)\.$/,
    "不显示 EPS 和股数：$1 之前，上市、合并或拆股改变了股数。"],
  [/^The lines of (\S+) are different ones, so there is no growth per line\.$/, "$1 的项目划分和现在不同，所以不给各项增速。"],
  [/^Not in FMP's list for (\S+) under the same name: (.+)\.$/, (m, fy, list) => `FMP 的 ${fy} 列表里没有同名的项目：${list.split("; ").map(x => ZH_EXACT.get(x) || x).join("；")}。`],
  [/^FMP's list for (\S+) does not add up to that year's revenue, so there is no growth per line\.$/, "FMP 的 $1 列表加起来和那一年的营收对不上，所以不给各项增速。"],
  [/^FMP does not have this split for (\S+) yet\.$/, "FMP 还没有 $1 的这份数据。"],
  // quality scores
  [/^\*\*Piotroski F-score (\S+): (\d+) \/ (\d+)\*\* \(tests passed \/ tests with data\)$/,
    "**Piotroski F-score $1：$2 / $3**（通过的检验项 / 有数据的检验项）"],
  [/Altman Z ([-\d.]+) \((\w+); >2\.99 safe, <1\.81 distress\)/g, (m, z, zone) => `Altman Z ${z}（${ZONE[zone] || zone}；>2.99 安全，<1.81 危险）`],
  [/Z'' \(non-manufacturer\) ([-\d.]+) \((\w+); >2\.6 safe, <1\.1 distress\)/g, (m, z, zone) => `Z''（非制造业）${z}（${ZONE[zone] || zone}；>2.6 安全，<1.1 危险）`],
  // DCF
  [/ ?\(average FCF of last 3 fiscal years\)/g, "（近 3 个财年 FCF 平均）"],
  [/^Free cash flow \((\S+)\)$/, "自由现金流（$1）"],
  [/^(\S+) \((\S+) of revenue on average in (\S+), (\S+) in (?:the )?(\S+)\)$/, "$1（$3 平均占营收 $2，$5 是 $4）"],
  [/^(\S+) \(without (\S+) of operating leases: their rent is in the cash flow\)$/, "$1（不含经营租赁 $2：租金已经在现金流里扣过）"],
  [/^(\S+) \((\S+) per share\)$/, "$1（每股 $2）"],
  [/^At the capex of (?:the )?(\S+) the starting cash flow is (\S+): no DCF\.$/, "按 $1 的资本开支算，起始现金流是 $2，算不出 DCF。"],
  [/^At the capex of (?:the )?(\S+) the starting cash flow is (\S+) and the value (\S+) per share\.$/,
    "按 $1 的资本开支算，起始现金流是 $2，每股价值 $3。"],
  [/^(\S+) \((\S+) FCF\)$/, "$1（$2 FCF）"],
  [/ ?\(historical revenue CAGR, clamped to 0-15%\)/g, "（历史营收复合增速，限制在 0-15%）"],
  [/ ?\(default \(no usable revenue history\)\)/g, "（默认值：没有可用的营收历史）"],
  [/ ?\(user input\)/g, "（手动输入）"],
  [/^fades linearly to terminal (\S+)$/, "线性降到永续增速 $1"],
  [/ ?\(fixed default; --no-market\)/g, "（固定默认值；--no-market）"],
  [/ ?\(fixed default; Treasury\/risk-premium data unavailable\)/g, "（固定默认值：缺少国债或股权风险溢价数据）"],
  [/ ?\(CAPM: 10Y Treasury (\S+) \((\S+)\) \+ beta (\S+) x US equity risk premium (\S+)( \[beta defaulted to 1\.0\])?( = (\S+?))?(, kept within (\S+))?(, rounded)?\)/g,
    (m, rf, d, b, erp, dflt, eq, raw, kept, range, rnd) =>
      `（CAPM：10 年期国债 ${rf}（${d}）+ Beta ${b} × 美国股权风险溢价 ${erp}` + (dflt ? "［缺少 Beta，按 1.0 计］" : "") +
      (eq ? ` = ${raw}` : "") + (kept ? `，限制在 ${range}` : "") + (rnd ? "，四舍五入" : "") + "）"],
  [/^\*\*Base-case value (\S+) per share\.\*\* Range \(discount rate \+\/-1pt, growth \+\/-2pt\): (\S+) - (\S+)\. Terminal value is (\S+) of the total\.$/,
    "**基准情形每股价值 $1。** 区间（折现率 ±1 个百分点、增速 ±2 个百分点）：$2 - $3。永续价值占总价值的 $4。"],
  [/^\*\*Base-case value (\S+) per share is not positive: net debt exceeds the discounted cash flows\.\*\* Range \(discount rate \+\/-1pt, growth \+\/-2pt\): (\S+) - (\S+)\. Terminal value is (\S+) of the total\.$/,
    "**基准情形每股价值 $1，不是正数：净债务超过了现金流折现值。** 区间（折现率 ±1 个百分点、增速 ±2 个百分点）：$2 - $3。永续价值占总价值的 $4。"],
  [/^\*\*Reverse DCF:\*\* today's price implies ~(\S+) cash flow growth per year for 5 years \(then fading\), at a (\S+) discount rate(?:\.|; ~(\S+) at the capex of (?:the )?(\S+)\.)$/,
    (m, g, r, now, basis) => `**反向 DCF：** 按 ${r} 的折现率，当前股价隐含未来 5 年现金流每年增长约 ${g}（之后逐步回落）` +
      (now ? `；按 ${basis} 的资本开支算是约 ${now}。` : "。")],
  // analyst consensus, forward multiples
  [/^(\d{4}) \(ended, not yet reported\)$/, "$1（已结束，尚未公布）"],
  [/^Analysts' figures for (\S+), the last reported year, against the reported ones:$/, "分析师对最近一个已公布财年 $1 的预期与公布值对比："],
  [/^FY(\d{4}) EPS \(consensus\)$/, "FY$1 EPS（一致预期）"],
  [/^next-12-month (EPS|EBITDA)(?: \((\d+)% FY(\d{4}) \+ (\d+)% FY(\d{4})\))?$/,
    (m, k, a, fyA, b, fyB) => `未来 12 个月 ${k}` + (a ? `（${a}% FY${fyA} + ${b}% FY${fyB}）` : "")],
  [/^No (\d+)-year distribution: it needs analyst estimates for the current and next fiscal years\.$/,
    "没有过去 $1 年的分布：需要本财年和下一财年的分析师预期。"],
  [/^(\d+)-year forward (P\/E|EV\/EBITDA) on next-12-month (EPS|EBITDA): 25th percentile (\S+), median (\S+), 75th percentile (\S+) \(10th-90th (\S+) - (\S+); (\d+) trading days, (\S+) to (\S+)\)\.$/,
    "过去 $1 年按未来 12 个月 $3 算的前瞻 $2：25 分位 $4，中位数 $5，75 分位 $6（10-90 分位 $7 - $8；$9 个交易日，$10 至 $11）。"],
  [/^Today's forward (P\/E|EV\/EBITDA): (\S+), at the (\d+)(?:st|nd|rd|th) percentile of that history\.$/,
    "当前前瞻 $1：$2，处于这段历史的第 $3 百分位。"],
  [/^Today's forward (P\/E|EV\/EBITDA): (\S+), (below|above) every day of that history\.$/,
    (m, k, v, dir) => `当前前瞻 ${k}：${v}，${dir === "below" ? "低于" : "高于"}这段历史里的每一天。`],
  [/^Today's next-12-month (EPS|EBITDA) is not positive, so there is no forward (P\/E|EV\/EBITDA) for today\.$/,
    "今天的未来 12 个月 $1 不是正数，所以今天没有前瞻 $2。"],
  [/^No forward (P\/E|EV\/EBITDA) distribution: EV multiples do not apply to a financial company\.$/,
    "没有前瞻 $1 分布：EV 类倍数不适用于金融公司。"],
  [/^No forward (P\/E|EV\/EBITDA) distribution: EV multiples are not meaningful for a company with a captive finance arm \(the arm's borrowing is in the enterprise value\)\.$/,
    "没有前瞻 $1 分布：公司有自有金融子公司，放贷业务的借款算进了企业价值，EV 类倍数没有意义。"],
  [/^No forward (P\/E|EV\/EBITDA) distribution: no net debt or share count for the enterprise value\.$/,
    "没有前瞻 $1 分布：缺少计算企业价值所需的净债务或股数。"],
  [/^No forward (P\/E|EV\/EBITDA) distribution: next-12-month EBITDA is not positive\.$/,
    "没有前瞻 $1 分布：未来 12 个月 EBITDA 不是正数。"],
  [/^No forward (P\/E|EV\/EBITDA) distribution: the analysts' EBITDA is on another basis than the company's \(see below\)\.$/,
    "没有前瞻 $1 分布：分析师的 EBITDA 和公司的口径不同（见下）。"],
  [/^Reported EPS here is the quarterly EPS the company announced, added up \((\S+): (\S+), against diluted EPS of (\S+)\)\. Analysts forecast on the same, often adjusted, basis, so today's multiple and its history compare like with like\.$/,
    "这里已公布财年的 EPS 是公司每季公布的 EPS 加总（$1：$2，同年稀释 EPS 是 $3）。分析师预测的也是这个口径（多为调整后），所以当前倍数和历史可以直接比。"],
  [/^Reported EPS here is diluted EPS from the income statement, because (.+)\.$/,
    (m, why) => EPS_REASONS_ZH[why] ? `这里已公布财年的 EPS 是利润表里的稀释 EPS，因为${EPS_REASONS_ZH[why]}。` : m],
  [/^Analysts' (\S+) EBITDA \((\S+)\) differs from the company's operating income plus D&A \((\S+)\) by (\S+), so they measure something else \(for example before stock-based compensation, or before a media company's content amortization\): the forward EV\/EBITDA above does not compare with the EV\/EBITDA in section 5\.$/,
    "分析师对 $1 的 EBITDA（$2）和公司的营业利润加折旧摊销（$3）相差 $4，说明两者算的不是一回事（比如不扣股权激励，或者媒体公司加回了内容摊销）：上面的前瞻 EV/EBITDA 不能和第 5 节的 EV/EBITDA 比。"],
  [/^Not enough positive-(earnings|EBITDA) price history for a forward (P\/E|EV\/EBITDA) distribution \(needs about 6 months\)\.$/,
    (m, base, k) => `${base === "earnings" ? "盈利" : "EBITDA "}为正的历史股价数据不够（约需 6 个月），算不了前瞻 ${k} 分布。`],
  [/^Analysts' (\S+) EPS \((\S+)\) differs from reported diluted EPS \((\S+)\) by (\S+): the estimates may be on an adjusted \(non-GAAP\) basis, while the P\/E history uses reported EPS for reported years\.$/,
    "分析师对 $1 的 EPS（$2）和公司公布的稀释 EPS（$3）相差 $4：预期可能是调整后（非 GAAP）口径，而历史 P/E 在已公布的财年用的是公布的 EPS。"],
  [/^Analysts' (\S+) EBITDA \((\S+)\) differs from reported EBITDA \((\S+)\) by (\S+): the estimates may be on an adjusted basis \(for example before stock-based compensation\), while the EV\/EBITDA history uses reported EBITDA for reported years\.$/,
    "分析师对 $1 的 EBITDA（$2）和公司公布的 EBITDA（$3）相差 $4：预期可能是调整后口径（比如不扣股权激励），而历史 EV/EBITDA 在已公布的财年用的是公布的 EBITDA。"],
  // sector & industry
  [/^(\S+) \(company\)$/, "$1（公司）"],
  [/^Industry: (.+)$/, "行业：$1"],
  [/^Sector: (.+)$/, (m, x) => "板块：" + sectorZh(x)],
  [/^negative \((\S+)\)$/, "负值（$1）"],
  [/^n\/a \(last (\S+)\)$/, "n/a（最近一次 $1）"],
  [/Company P\/E vs industry: (\S+); vs sector: (\S+)\. /, "公司 P/E 相对行业 $1，相对板块 $2。"],
  [/Industry\/sector P\/E is FMP's aggregate for the group \((\S+)-listed companies\), not a market-cap-weighted index\. /, "行业和板块 P/E 是 FMP 对这一组 $1 上市公司的汇总，不是市值加权指数。"],
  [/Industry\/sector P\/E is FMP's aggregate for the group, not a market-cap-weighted index\. /, "行业和板块 P/E 是 FMP 对这一组公司的汇总，不是市值加权指数。"],
  [/History: (.+)\.$/, (m, s) => "历史数据：" + s
    .replace(/company at its last (\d+) fiscal year-ends/, "公司取最近 $1 个财年末")
    .replace(/industry daily since (\S+) \(latest (\S+)\)/, "行业为 $1 起的每日数据（最新 $2）")
    .replace(/sector daily since (\S+) \(latest (\S+)\)/, "板块为 $1 起的每日数据（最新 $2）")
    .replace(/; /g, "；") + "。"],
  [/^Price performance to (\S+):$/, "截至 $1 的涨跌幅："],
  // rates & macro
  [/^now \((\S+)\)$/, "当前（$1）"], [/^now$/, "当前"],
  [/^1M ago(?: \((\S+)\))?$/, (m, d) => "1 个月前" + (d ? `（${d}）` : "")],
  [/^3M ago(?: \((\S+)\))?$/, (m, d) => "3 个月前" + (d ? `（${d}）` : "")],
  [/^1Y ago(?: \((\S+)\))?$/, (m, d) => "1 年前" + (d ? `（${d}）` : "")],
  [/^US equity risk premium \(FMP market-risk-premium\): (\S+)\.$/, "美国股权风险溢价（FMP market-risk-premium）：$1。"],
  [/^([+-][\d.]+)pt$/, "$1 个百分点"],
  [/^([+-][\d.]+)% MoM$/, "环比 $1%"],
  [/^(\S+) \((\d{4}-\d{2}-\d{2})\)$/, "$1（$2）"],
  // data notes
  [/^Data route: third-party proxy at (\S+)\. Data is not served by FMP directly; spot-check key figures against company filings\.$/,
    "数据来源：第三方代理 $1，不是 FMP 官方服务器；重要数字请对照公司财报核实。"],
  [/^API calls: (\d+) network, (\d+) from cache\.$/, "API 调用：网络 $1 次，缓存 $2 次。"],
  [/^Price from the latest quote at (\S+ \S+) New York time\.$/, "股价来自最新报价，美东时间 $1。"],
  [/^Price from the latest quote\.$/, "股价来自最新报价。"],
  [/^Price from the company profile, which is cached for up to a day \(no current quote\)\.$/, "股价来自公司资料，最多缓存一天（没有拿到当前报价）。"],
  [/^Treasury yields as of (\S+) \(FMP treasury-rates\)\.$/, "国债收益率日期：$1（FMP treasury-rates）。"],
  [/^(Treasury yields and US equity risk premium|Treasury yields|US equity risk premium) unavailable(: DCF used the fixed default discount rate)?\.$/,
    (m, what, dcf) => "缺少" + { "Treasury yields and US equity risk premium": "国债收益率和美国股权风险溢价",
      "Treasury yields": "国债收益率", "US equity risk premium": "美国股权风险溢价" }[what] +
      (dcf ? "：DCF 用了固定默认折现率。" : "。")],
  [/^Statements are in (\S+) and the price in (\S+): the multiples and yields mix the two currencies, and the DCF value per share is in (\S+)\.$/,
    "财报币种是 $1，股价币种是 $2：倍数和收益率混用了两种币种，DCF 的每股价值以 $3 计。"],
  [/^Statements are in (\S+) and the price in (\S+), and FMP has no exchange rate: the multiples, yields, multiple history, DCF and Altman Z are not computed; Altman Z'' does not use the price and is\.$/,
    "财报币种是 $1，股价币种是 $2，FMP 又没有汇率：倍数、收益率、历史倍数、DCF 和 Altman Z 都不计算；Altman Z'' 不用股价，照常计算。"],
  [/^Statements are reported in (\S+); they, the TTM and the analysts' figures FMP gives in \S+ are converted to (\S+) at today's rate, (\S+) (\S+) per (\S+) \((\S+), FMP forex\), so growth rates are in (\S+)\. (The multiple history uses each day's rate\.|FMP had no daily rates: the multiple history uses today's rate too\.)$/,
    (m, from, to, rate, to2, from2, day, ccy, hist) => `财报以 ${from} 列报；财报、TTM 以及 FMP 以 ${from} 给出的分析师预测都按今天的汇率换算成 ${to}：` +
      `1 ${from2} = ${rate} ${to2}（${day}，FMP 外汇报价），所以增速是按 ${ccy} 算的。` +
      (hist.startsWith("The") ? "历史倍数用每天各自的汇率。" : "FMP 没有每日汇率：历史倍数也用今天的汇率。")],
  [/^EBITDA leaves out content amortization \((\S+): (\S+)\), which FMP counts as D&A: films and programmes are a media company's running cost\.$/,
    "EBITDA 没有加回内容摊销（$1：$2）；FMP 把它算在折旧摊销里，但影视内容是媒体公司的日常成本。"],
  [/^FMP has no full D&A for (\S+): EBITDA uses that of (\S+)\.$/, "FMP 没有 $1 完整的折旧摊销，EBITDA 用的是 $2 的折旧摊销。"],
  [/^FMP gives 0 for (.+) while other periods are not 0: treated as missing\.$/, "FMP 给出的 $1 是 0，但其他期间不是 0：按缺失处理。"],
  [/^No table of the last quarters: FMP has no interim statements for this company\.$/, "没有最近几个季度的表：FMP 没有这家公司的季报数据。"],
  [/^No table of the last quarters: FMP's interim statements do not follow each other at regular intervals\.$/,
    "没有最近几个季度的表：FMP 的季报数据间隔不规则。"],
  [/^No revenue by (business|region): (.+)\. The notes of the annual report say how the company splits it\.$/,
    (m, by, why) => `没有${by === "business" ? "分业务" : "分地区"}营收：${splitZh(why)}。公司怎么划分，见年报的附注。`],
  [/^Skipped \(not in your FMP plan\): (.+)$/, "已跳过（套餐不含）：$1"],
  [/^Error: (.+)$/, "错误：$1"],
];

function zh(text) {
  const s = String(text ?? "");
  const key = s.trim();
  if (ZH_EXACT.has(key)) return ZH_EXACT.get(key);
  const head = key.match(/^(\d+)\.\s+(.+)$/);  // numbered section heading
  if (head) return `${head[1]}. ${zh(head[2])}`;
  const ev = eventZh(key);
  if (ev !== key) return ev;
  let out = key;
  for (const [re, rep] of ZH_RULES) out = out.replace(re, rep);
  return out;
}

#!/usr/bin/env python3
"""
Minimal client for the Financial Modeling Prep (FMP) *stable* API.

- Standard library only (no pip install needed); works on Windows, macOS and Linux.
- Talks only to FMP's official API (https://financialmodelingprep.com/stable), with HTTPS
  certificate verification on.
- The API key is read from the FMP_API_KEY environment variable, or without one from fmp_api_key.txt in
  the skill's folder (a private copy only, never the repository). It never appears in cache files or
  printed output.
- Responses are cached on disk (fundamentals change quarterly, prices daily; the live quote for a minute). Once a
  company has reported, statements that do not hold the new period yet are asked for again after a few hours.
- Endpoints that your plan does not include raise RestrictedEndpoint
  (or return None via try_get) instead of crashing an analysis.

Settings (environment variables):
  FMP_API_KEY       your FMP key (required, unless fmp_api_key.txt holds it).
  FMP_MAX_PER_MIN   request rate cap shared by all threads (default 280).
  FMP_MAX_WORKERS   parallel requests analyze.py may run (default 6; 1 = one at a time).
  FMP_TIMEOUT       seconds to wait for each response (default 30).
  FMP_CACHE_DIR     cache folder (default ~/.cache/fmp-fundamentals).

CLI:
  python fmp_client.py check [SYMBOL]          the API address + which endpoints work
                                               (company, sector/industry and macro data)
  python fmp_client.py check --peek            same, plus field names and first/last rows
                                               of each sector/macro response
  python fmp_client.py get ENDPOINT k=v ...    raw JSON from any stable endpoint
  python fmp_client.py clear-cache             delete the local cache
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://financialmodelingprep.com"   # FMP's official API, the only server the client talks to
HOST = "financialmodelingprep.com"
PREFIX = "stable"
KEY_FILE = Path(__file__).resolve().parent.parent / "fmp_api_key.txt"
ROUTE = "official FMP API"                   # describe()["route"]: data_quality.route of the fa-2.0 document
DEFAULT_CACHE_DIR = Path(
    os.environ.get("FMP_CACHE_DIR") or (Path.home() / ".cache" / "fmp-fundamentals")
)

DAY = 86400
TTL_BY_ENDPOINT = {
    "quote": 60,  # the analysis takes its price from here, so a new run shows the current price
    "profile": DAY,
    "historical-price-eod/light": DAY // 2,
    "historical-price-eod/full": DAY // 2,
    "price-target-consensus": DAY,
    "analyst-estimates": DAY,
    "stock-peers": 7 * DAY,
    "company-screener": 7 * DAY,
    "income-statement": 7 * DAY,
    "balance-sheet-statement": 7 * DAY,
    "cash-flow-statement": 7 * DAY,
    "cash-flow-statement-as-reported": 7 * DAY,
    "balance-sheet-statement-as-reported": 7 * DAY,
    "revenue-product-segmentation": 7 * DAY,
    "revenue-geographic-segmentation": 7 * DAY,
    "sec-filings-search/symbol": DAY // 4,  # the filings of a report come in over the day
    "key-metrics": 7 * DAY,
    "ratios": 7 * DAY,
    "financial-growth": 7 * DAY,
    # market-wide data used by macro.py (requests carry from/to dates, so a new day is a new key)
    "treasury-rates": DAY // 4,
    "market-risk-premium": DAY,
    "economic-indicators": DAY // 2,
    "economic-calendar": 3 * 3600,
    "sector-performance-snapshot": DAY // 2,
    "historical-sector-pe": DAY // 2,
    "historical-industry-pe": DAY // 2,
    "historical-sector-performance": DAY // 2,
    "historical-industry-performance": DAY // 2,
}
DEFAULT_TTL = DAY
# A cached answer known to lack a period the company has already reported is good for this long only.
LAGGING_TTL = 6 * 3600

# Phrases FMP uses when a plan does not cover an endpoint, symbol or parameter.
RESTRICTED_MARKERS = (
    "restricted",
    "subscription",
    "upgrade",
    "premium",
    "not available under your current",
    "exclusive",
)


class FMPError(Exception):
    """Any failure talking to FMP."""


class RestrictedEndpoint(FMPError):
    """The endpoint (or this symbol / parameter) is not included in the current plan."""


class InvalidKey(FMPError):
    """Missing or rejected API key."""


def _error_message(body: str):
    """Return FMP's error text if the body is an error payload, else None."""
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if isinstance(data, dict):
        for k in ("Error Message", "error", "Error"):
            if k in data and data[k]:
                return str(data[k])
        if "message" in data and len(data) <= 2:
            return str(data["message"])
    return None


def _is_timeout(exc):
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, TimeoutError) or "timed out" in str(reason).lower()


def _is_cert_error(exc):
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, (ssl.SSLCertVerificationError, ssl.CertificateError)) or \
        "CERTIFICATE_VERIFY_FAILED" in str(reason)


def iso_day(text):
    """The day of one of FMP's dates (YYYY-MM-DD, with or without a time after it), or None."""
    try:
        return dt.date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


# Days between a period's end and the report on it: a quarter is reported 10 to 90 days after it ends, so a report
# more than 95 days after the newest quarter FMP gives is about a later one; for fiscal years, more than 370.
REPORT_AFTER = {"annual": 370, "quarter": 95}


def period_missing(rows, period, reported):
    """True when the newest of `rows` (statements, or None) cannot be the period the company reported on the day
    `reported` (YYYY-MM-DD): FMP had not added that period yet when it gave them."""
    try:
        newest = max(dt.date.fromisoformat(str(r["date"])[:10]) for r in rows)
        return (dt.date.fromisoformat(str(reported)[:10]) - newest).days > REPORT_AFTER[period]
    except (KeyError, TypeError, ValueError):
        return False


def find_key():
    """FMP_API_KEY, or else the first word of fmp_api_key.txt in the skill's folder; "" without either. The file is for
    a private copy of the skill in a place that has no environment variables, such as a chat on claude.ai."""
    key = os.environ.get("FMP_API_KEY", "").strip()
    if not key:
        try:
            key = (KEY_FILE.read_text(encoding="utf-8-sig").split() or [""])[0]
        except (OSError, ValueError):   # no such file, or not a text file
            pass
    return key


class FMPClient:
    def __init__(self, api_key=None, cache_dir=None, use_cache=True, refresh=False,
                 max_per_min=None, timeout=30):
        self.api_key = (api_key or "").strip() or find_key()
        if not self.api_key:
            raise InvalidKey(
                "FMP_API_KEY is not set. Set it as an environment variable "
                "(Windows: setx FMP_API_KEY \"your_key\", then open a new terminal). A private copy of the skill can "
                f"hold the key in {KEY_FILE.name} in its folder instead."
            )
        self.cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
        self.use_cache = use_cache
        self.refresh = refresh
        per_min = max_per_min or int(os.environ.get("FMP_MAX_PER_MIN", "280"))
        self.rate = max(per_min, 1) / 60.0  # requests per second
        self.burst = min(10.0, float(max(per_min, 1)))
        try:
            self.timeout = float(os.environ.get("FMP_TIMEOUT") or timeout)
        except ValueError:
            self.timeout = timeout
        self._tokens, self._refilled = self.burst, time.time()
        self._lock = threading.Lock()  # guards the rate limiter, stats and the lists below
        self.stats = {"network_calls": 0, "cache_hits": 0}
        self.restricted = []  # endpoints skipped because the plan lacks them
        self.errors = []      # optional endpoints that failed for other reasons
        self.base = BASE      # part of every cache key

    # ------------------------------------------------------------------ connection
    def _url(self, endpoint, params):
        query = ("?" + urllib.parse.urlencode(params)) if params else ""
        return f"{BASE}/{PREFIX}/{endpoint}{query}"

    def _headers(self):
        return {"Accept": "application/json", "User-Agent": "fmp-fundamental-analysis-skill/1.1",
                "apikey": self.api_key}

    def _cert_hint(self, exc):
        return (f"HTTPS certificate verification failed for {HOST}: {getattr(exc, 'reason', exc)}. Python's "
                f"certificate store may be missing or out of date (Python from python.org on a Mac: run "
                f"Install Certificates.command once), or something on this network intercepts HTTPS.")

    def describe(self):
        """Where the data comes from. analyze.py keeps it with the result; facts.py writes its route to the
        fa-2.0 document (data_quality.route)."""
        return {"route": ROUTE, "base": BASE}

    # ------------------------------------------------------------------ low level
    def _http_get(self, url):
        req = urllib.request.Request(url, headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            return e.code, body

    def _cache_path(self, endpoint, params):
        key = self.base + "|" + endpoint + "?" + urllib.parse.urlencode(sorted(params.items()))
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
        safe_ep = endpoint.replace("/", "_")
        sym = "".join(c for c in str(params.get("symbol", "all")) if c.isalnum() or c in ".-_")
        return self.cache_dir / f"{safe_ep}__{sym}__{digest}.json"

    def _count(self, key):
        with self._lock:
            self.stats[key] += 1

    def _throttle(self):
        """Token bucket shared by all threads: short bursts of up to 10 requests, and
        about FMP_MAX_PER_MIN per minute over time. A caller that finds the bucket empty
        reserves the next token and sleeps until it is due."""
        with self._lock:
            now = time.time()
            self._tokens = min(self.burst, self._tokens + (now - self._refilled) * self.rate)
            self._refilled = now
            self._tokens -= 1
            wait = -self._tokens / self.rate if self._tokens < 0 else 0.0
        if wait > 0:
            time.sleep(wait)

    def _fetch(self, endpoint, params):
        url = self._url(endpoint, params)
        last_err = None
        for attempt in range(4):
            self._throttle()
            try:
                status, body = self._http_get(url)
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                if _is_cert_error(e):
                    raise FMPError(self._cert_hint(e))
                last_err = FMPError(f"network error on {endpoint}: {getattr(e, 'reason', e)}"
                                    + (f" (no response within {self.timeout:g}s)" if _is_timeout(e) else ""))
                time.sleep(2 ** attempt)
                continue
            self._count("network_calls")
            if status == 429 or status >= 500:
                last_err = FMPError(f"HTTP {status} on {endpoint} (rate limit or server error)")
                time.sleep(2 ** attempt + 1)
                continue
            msg = _error_message(body)
            low = (msg or "").lower()
            if status == 401 or "invalid api key" in low:
                raise InvalidKey(f"key rejected on {endpoint}: {msg or status}")
            if status in (402, 403) or any(m in low for m in RESTRICTED_MARKERS):
                detail = (msg or body or f"HTTP {status}").strip().replace("\n", " ")[:160]
                raise RestrictedEndpoint(f"{endpoint}: not included in your plan ({detail})")
            if status >= 400:
                raise FMPError(f"HTTP {status} on {endpoint}: {(msg or body)[:200]}")
            if msg:
                raise FMPError(f"{endpoint}: {msg[:200]}")
            if not body.strip():
                return []
            try:
                return json.loads(body)
            except ValueError:
                raise FMPError(f"{endpoint}: response was not JSON: {body[:120]!r}")
        raise last_err or FMPError(f"{endpoint}: failed after retries")

    # ------------------------------------------------------------------ public
    def get(self, endpoint, ttl=None, lags=None, **params):
        """GET a stable endpoint, e.g. get('income-statement', symbol='AAPL', limit=5). lags: a test of the cached
        answer; one it is true for (it lacks something FMP should have by now) is kept for LAGGING_TTL at most."""
        endpoint = endpoint.strip("/")
        params = {k: v for k, v in params.items() if v is not None}
        ttl = TTL_BY_ENDPOINT.get(endpoint, DEFAULT_TTL) if ttl is None else ttl
        path = self._cache_path(endpoint, params)
        if self.use_cache and not self.refresh and path.exists():
            age = time.time() - path.stat().st_mtime
            if age < ttl:
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if not (lags and age >= LAGGING_TTL and lags(data)):
                        self._count("cache_hits")
                        return data
                except (OSError, ValueError):
                    pass
        data = self._fetch(endpoint, params)
        if self.use_cache:
            # write-then-rename so a parallel reader never sees a half-written file
            tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_text(json.dumps(data), encoding="utf-8")
                os.replace(tmp, path)
            except OSError:
                try:
                    tmp.unlink()
                except OSError:
                    pass
        return data

    def try_get(self, endpoint, **params):
        """Like get(), but returns None (and records why) for optional data."""
        try:
            return self.get(endpoint, **params)
        except InvalidKey:
            raise
        except RestrictedEndpoint:
            extra = ", ".join(f"{k}={v}" for k, v in params.items()
                              if k not in ("symbol", "page", "from", "to", "ttl", "lags"))
            label = f"{endpoint} ({extra})" if extra else endpoint
            with self._lock:
                if label not in self.restricted:
                    self.restricted.append(label)
        except FMPError as e:
            with self._lock:
                self.errors.append(str(e))
        return None

    def unrestrict(self, endpoint):
        """Drop earlier 'not in your plan' notes for an endpoint that later succeeded."""
        with self._lock:
            self.restricted[:] = [x for x in self.restricted if not x.startswith(endpoint)]

    def add_error(self, msg):
        with self._lock:
            self.errors.append(msg)

    # ------------------------------------------------------------------ helpers
    def profile(self, symbol):
        data = self.get("profile", symbol=symbol)
        if isinstance(data, list):
            return data[0] if data else None
        return data or None

    def statements(self, kind, symbol, period="annual", limit=5, optional=False, reported=None):
        """kind: 'income-statement' | 'balance-sheet-statement' | 'cash-flow-statement', or another list with one
        row per period (the revenue segmentation, of which FMP gives every year whatever the limit).
        Returns rows sorted oldest -> newest. Falls back to limit=5 if a longer
        history is restricted by the plan. reported: the day of the company's latest earnings report; a cached
        answer that does not reach the period reported that day is asked for again (see period_missing)."""
        getter = self.try_get if optional else self.get
        ask = {"symbol": symbol, "period": period}
        if reported:
            ask["lags"] = lambda rows: period_missing(rows, period, reported)
        try:
            rows = getter(kind, **ask, limit=limit)
        except RestrictedEndpoint:
            if limit > 5:
                rows = getter(kind, **ask, limit=5)
            else:
                raise
        if rows is None and optional and limit > 5:
            rows = self.try_get(kind, **ask, limit=5)
            # one note at most: none when the shorter history came, else the first request's
            self.unrestrict(f"{kind} (period={period}, limit={5 if rows is None else limit})")
        if not isinstance(rows, list):
            return [] if rows is None else [rows]
        return sorted(rows, key=lambda r: str(r.get("date", "")))

    def prices(self, symbol, start, end):
        """Daily closes [(date, price)] oldest -> newest."""
        data = self.get("historical-price-eod/light", symbol=symbol, **{"from": start, "to": end})
        if isinstance(data, dict):  # some responses wrap rows in "historical"
            data = data.get("historical", [])
        out = []
        for r in data or []:
            p = r.get("price", r.get("close", r.get("adjClose")))
            if r.get("date") and isinstance(p, (int, float)):
                out.append((str(r["date"])[:10], float(p)))
        return sorted(out)

    def ohlc(self, symbol, start, end):
        """Daily bars [(date, open, high, low, close, volume)] oldest -> newest, for the local page's candlestick
        chart only. Rows missing any of open/high/low/close are skipped; volume may be None."""
        data = self.get("historical-price-eod/full", symbol=symbol, **{"from": start, "to": end})
        if isinstance(data, dict):
            data = data.get("historical", [])
        out = []
        for r in data or []:
            o, h, lo, c = (r.get(k) for k in ("open", "high", "low", "close"))
            if r.get("date") and all(isinstance(v, (int, float)) for v in (o, h, lo, c)):
                v = r.get("volume")
                out.append((str(r["date"])[:10], float(o), float(h), float(lo), float(c),
                            float(v) if isinstance(v, (int, float)) else None))
        return sorted(out)


# ---------------------------------------------------------------------- CLI
PROBES = [
    ("profile", {}),
    ("quote", {}),
    ("income-statement", {"period": "annual", "limit": 5}),
    ("income-statement", {"period": "annual", "limit": 11}),
    ("income-statement", {"period": "quarter", "limit": 12}),
    ("balance-sheet-statement", {"period": "annual", "limit": 5}),
    ("cash-flow-statement", {"period": "annual", "limit": 5}),
    ("cash-flow-statement-as-reported", {"period": "annual", "limit": 5}),
    ("balance-sheet-statement-as-reported", {"period": "quarter", "limit": 5}),
    ("revenue-product-segmentation", {"period": "annual"}),
    ("revenue-geographic-segmentation", {"period": "annual"}),
    ("sec-filings-search/symbol", {"page": 0, "limit": 100}),
    ("financial-reports-dates", {}),
    ("historical-price-eod/light", {}),
    ("stock-peers", {}),
    ("analyst-estimates", {"period": "annual", "page": 0, "limit": 10}),
    ("earnings", {"limit": 40}),
]


# Market-wide data (no symbol): the sector/industry and macro endpoints the scripts call.
# {today}, {month_ago}, {week_ago}, {in_2w} and {last_bday} are filled in at run time.
MARKET_PROBES = [
    ("sector-performance-snapshot", {"date": "{last_bday}"}),
    ("historical-sector-performance", {"sector": "Technology"}),
    ("historical-sector-performance", {"sector": "Technology", "from": "{year_ago}", "to": "{today}"}),
    ("historical-sector-pe", {"sector": "Technology"}),
    ("historical-sector-pe", {"sector": "Technology", "from": "{five_years_ago}", "to": "{today}"}),
    ("historical-industry-pe", {"industry": "Consumer Electronics", "from": "{five_years_ago}", "to": "{today}"}),
    ("historical-industry-performance", {"industry": "Consumer Electronics", "from": "{year_ago}", "to": "{today}"}),
    ("historical-price-eod/light", {"symbol": "SPY", "from": "{month_ago}", "to": "{today}"}),
    ("treasury-rates", {"from": "{month_ago}", "to": "{today}"}),
    ("treasury-rates", {"from": "{year_ago}", "to": "{today}"}),
    ("market-risk-premium", {}),
    ("economic-indicators", {"name": "federalFunds"}),
    ("economic-indicators", {"name": "federalFunds", "from": "{two_years_ago}", "to": "{today}"}),
    ("economic-indicators", {"name": "CPI", "from": "{two_years_ago}", "to": "{today}"}),
    ("economic-indicators", {"name": "unemploymentRate", "from": "{two_years_ago}", "to": "{today}"}),
    ("economic-calendar", {"from": "{week_ago}", "to": "{in_2w}"}),
]


def _peek(data):
    """Field names plus the first and last rows, for working out a response's shape."""
    rows = data if isinstance(data, list) else [data]
    show = lambda r: json.dumps(r, ensure_ascii=False, default=str)[:400]
    lines = [f"      fields: {', '.join(rows[0].keys()) if isinstance(rows[0], dict) else type(rows[0]).__name__}",
             f"      first : {show(rows[0])}"]
    if len(rows) > 1:
        lines.append(f"      last  : {show(rows[-1])}")
    # rows the macro features will look for: the US risk premium and key US calendar events
    dicts = [r for r in rows if isinstance(r, dict)]
    us = [r for r in dicts if "united states" in str(r.get("country", "")).lower()
          or str(r.get("country", "")).upper() in ("US", "USA")]
    if us and "event" in dicts[0]:
        keys = ("cpi", "ppi", "pce", "fed", "fomc", "interest rate", "nonfarm", "gdp")
        hits = [r for r in us if any(k in str(r.get("event", "")).lower() for k in keys)]
        lines += [f"      US    : {show(r)}" for r in hits[:12]]
    elif us:
        lines.append(f"      US    : {show(us[0])}")
    return "\n".join(lines)


def _probe(client, ep, params, peek=False):
    try:
        data = client.get(ep, **params)
        n = len(data) if isinstance(data, list) else (1 if data else 0)
        if n and peek:
            return "OK", f"{n} rows\n{_peek(data)}"
        return ("OK", f"{n} rows") if n else ("EMPTY", "no rows returned")
    except RestrictedEndpoint as e:
        return "RESTRICTED", str(e).split("(", 1)[-1].rstrip(")")[:60]
    except InvalidKey:
        raise
    except FMPError as e:
        return "ERROR", str(e)[:60]


def _cmd_check(symbol, peek=False):
    client = FMPClient(refresh=True)
    c = client.describe()
    print(f"Connection: {c['route']} at {c['base']}/{PREFIX} (HTTPS certificate verified)")
    print(f"\nProbing company endpoints with {symbol} ...\n")
    print(f"{'endpoint':<30} {'params':<28} {'result':<11} detail")
    print("-" * 92)
    now = time.time()
    day = lambda offset: time.strftime("%Y-%m-%d", time.localtime(now + offset * DAY))
    last_bday = next(day(-i) for i in range(1, 8)
                     if time.localtime(now - i * DAY).tm_wday < 5)
    dates = {"today": day(0), "month_ago": day(-30), "week_ago": day(-7), "in_2w": day(14),
             "last_bday": last_bday, "year_ago": day(-365), "two_years_ago": day(-730),
             "five_years_ago": day(-1826)}
    try:
        for ep, params in PROBES:
            label = " ".join(f"{k}={v}" for k, v in params.items() if k != "page")
            if ep.startswith(("historical-price", "sec-filings")):
                params = dict(params, **{"from": dates["month_ago"], "to": dates["today"]})
                label = "last 30 days"
            result, detail = _probe(client, ep, dict(params, symbol=symbol))
            print(f"{ep:<30} {label:<28} {result:<11} {detail}")
        print("\nProbing sector/industry and macro endpoints ...\n")
        print(f"{'endpoint':<30} {'params':<38} {'result':<11} detail")
        print("-" * 102)
        for ep, params in MARKET_PROBES:
            params = {k: v.format(**dates) for k, v in params.items()}
            label = " ".join(f"{k}={v}" for k, v in params.items() if k not in ("from", "to"))
            if "from" in params:
                label = (label + f" {params['from']}..{params['to']}").strip()
            result, detail = _probe(client, ep, params, peek)
            print(f"{ep:<30} {label:<38} {result:<11} {detail}")
    except InvalidKey as e:
        print(f"\nKey problem: {e}")
        return 2
    print(f"\nNetwork calls used: {client.stats['network_calls']}")
    return 0


def _cmd_get(endpoint, kvs):
    params = {}
    for kv in kvs:
        if "=" not in kv:
            print(f"Ignoring argument without '=': {kv}", file=sys.stderr)
            continue
        k, v = kv.split("=", 1)
        params[k] = v
    client = FMPClient()
    print(json.dumps(client.get(endpoint, **params), indent=2, ensure_ascii=False))
    return 0


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    try:
        if cmd == "check":
            rest = [a for a in argv[1:] if a != "--peek"]
            from symbols import normalize_symbol
            return _cmd_check(normalize_symbol(rest[0] if rest else "AAPL"), peek="--peek" in argv)
        if cmd == "get" and len(argv) >= 2:
            return _cmd_get(argv[1], argv[2:])
        if cmd == "clear-cache":
            shutil.rmtree(DEFAULT_CACHE_DIR, ignore_errors=True)
            print(f"Cleared {DEFAULT_CACHE_DIR}")
            return 0
    except FMPError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

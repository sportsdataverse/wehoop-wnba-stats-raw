# CLAUDE.md — wehoop-wnba-stats-raw

Raw store of **WNBA Stats API** (`stats.wnba.com`) payloads plus the league's official injury
report PDFs and referee crews (`official.nba.com`). Read [`README.md`](README.md) for the layout and [`RUNBOOK.md`](RUNBOOK.md) before
running or changing a stage. Downstream is
[`wehoop-wnba-stats-data`](https://github.com/sportsdataverse/wehoop-wnba-stats-data): a push
under `wnba_stats/json/**` starts its compile, except `injury_report/`. Distinct from
[`wehoop-wnba-raw`](https://github.com/sportsdataverse/wehoop-wnba-raw) (ESPN).

## Commands

```sh
uv sync --dev
uv run pytest -q -m "not archive"      # offline; `archive` tests need the captured store
uv run ruff check python tests
```

- Stages are `python/wnba_stats_NN_*.py`; fetching and parsing live in `sportsdataverse-py`, never here.
- Clone with `--filter=blob:none --sparse`: the store is over 100k files.
- A cloud session cannot reach `stats.wnba.com`; the injury report is on another host and is
  saved by GitHub Actions (`.github/workflows/injury_report.yml`).

## Gotchas — stats.wnba.com handling (the non-obvious part)
Any scraper here must follow the WNBA Stats request convention that lives in
`wehoop` (`R/utils_wnba_stats.R`, `request_with_proxy`) — un-proxied / header-less calls
to `stats.wnba.com` time out:
- **Load-bearing headers**: `Host: stats.wnba.com`, a desktop-Chrome `User-Agent`,
  `x-nba-stats-origin: stats`, `x-nba-stats-token: true`,
  `Origin: https://stats.wnba.com`, `Referer: https://www.wnba.com/`.
- **`pad_id()`** (zero-pad game IDs to 10 digits) and **`LeagueID="10"`** must be applied
  before any HTTP call.
- **Proxy + rate-limit** are required at volume. See `wehoop-wnba-stats-data/R/utils.R`
  (`load_proxies` precedence: `PROXY_KEY`+`PROXY_PKG` env → proxybonanza pull → local
  `proxylist.csv` → un-proxied; `select_proxy()` per request; `rate_limit()` trailing-window
  token bucket tuned by `STATS_RATE_MAX/_WINDOW/_HITS`). Keep the fetch loop **sequential**
  — parallel workers blow the shared per-IP budget.
- WNBA time math: 10-min quarters, 2400s regulation. Do not copy NBA constants from
  `hoopR-nba-stats-raw`.

## Commits
Conventional Commits (`feat(scrape):`, `fix(scrape):`, `ci:`, `docs:`).
**Never add AI co-author / `Co-Authored-By` trailers to commits.**

Refs: `wehoop` (SDK + shared WNBA Stats conventions) · `wehoop-wnba-stats-data` (downstream parser/uploader) · `sportsdataverse-py` (the layer the stages call into).

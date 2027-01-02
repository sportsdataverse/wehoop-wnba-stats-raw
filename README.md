# **wehoop-wnba-stats-raw** <a href='https://wehoop.sportsdataverse.org/'><img alt="wehoop hex logo" src='https://raw.githubusercontent.com/sportsdataverse/wehoop/main/logo.png' align="right" width="20%" min-width="100px"/></a>

**Raw stats.wnba.com data: one JSON file per game, endpoint and season, saved daily in season and built into tables by `wehoop-wnba-stats-data`.**

<!-- badges: start -->

[![tests](https://img.shields.io/github/actions/workflow/status/sportsdataverse/wehoop-wnba-stats-raw/tests.yml?branch=main&label=tests&logo=github&style=for-the-badge)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/actions/workflows/tests.yml?query=branch%3Amain)
[![orphan scripts](https://img.shields.io/github/actions/workflow/status/sportsdataverse/wehoop-wnba-stats-raw/orphan_scripts.yml?branch=main&label=orphan%20scripts&logo=github&style=for-the-badge)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/actions/workflows/orphan_scripts.yml?query=branch%3Amain)
[![injury report](https://img.shields.io/github/actions/workflow/status/sportsdataverse/wehoop-wnba-stats-raw/injury_report.yml?branch=main&label=injury%20report&logo=github&style=for-the-badge)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/actions/workflows/injury_report.yml?query=branch%3Amain)
[![License: CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-blue.svg?style=for-the-badge)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/blob/main/LICENSE)
[![Contributors](https://img.shields.io/github/contributors/sportsdataverse/wehoop-wnba-stats-raw?style=for-the-badge)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/graphs/contributors)
[![GitHub stars](https://img.shields.io/github/stars/sportsdataverse/wehoop-wnba-stats-raw?logo=github&style=for-the-badge)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw)
[![X Follow](https://img.shields.io/twitter/follow/SportsDataverse?color=blue&label=%40SportsDataverse&logo=x&style=for-the-badge)](https://x.com/SportsDataverse)

<!-- badges: end -->

## **wehoop WNBA Stats workflow diagram**

This repository saves what stats.wnba.com returns. [`wehoop-wnba-stats-data`](https://github.com/sportsdataverse/wehoop-wnba-stats-data)
compiles it into one table per season and publishes the releases.

```mermaid
  graph LR;
    S[stats.wnba.com]-->A[wehoop-wnba-stats-raw];
    A[wehoop-wnba-stats-raw]-->B[wehoop-wnba-stats-data];
    A[wehoop-wnba-stats-raw]-->D[wnba-stats-raw-json season bundles];
    B[wehoop-wnba-stats-data]-->C1[wnba_stats_schedules];
    B[wehoop-wnba-stats-data]-->C2[wnba_stats_pbp];
    B[wehoop-wnba-stats-data]-->C3[wnba_stats_possessions];
    B[wehoop-wnba-stats-data]-->C4[wnba_stats_game_lineups];
    B[wehoop-wnba-stats-data]-->C5[wnba_stats_lineups];
    B[wehoop-wnba-stats-data]-->C6[wnba_stats_shots];
    B[wehoop-wnba-stats-data]-->C7[wnba_stats_player_boxscores];
    B[wehoop-wnba-stats-data]-->C8[wnba_stats_team_boxscores];
    B[wehoop-wnba-stats-data]-->C9[wnba_stats_player_game_logs];
    B[wehoop-wnba-stats-data]-->C10[wnba_stats_player_season_stats];
    B[wehoop-wnba-stats-data]-->C11[wnba_stats_team_season_stats];
    B[wehoop-wnba-stats-data]-->C12[wnba_stats_game_rosters];
    B[wehoop-wnba-stats-data]-->C13[wnba_stats_rosters];
    B[wehoop-wnba-stats-data]-->C14[wnba_stats_standings];
    B[wehoop-wnba-stats-data]-->C15[wnba_stats_officials];
    B[wehoop-wnba-stats-data]-->C16[wnba_stats_coaches];
    B[wehoop-wnba-stats-data]-->C17[wnba_stats_draft];
    B[wehoop-wnba-stats-data]-->C18[wnba_stats_leaguedash];
```

```mermaid
flowchart TB;
    subgraph A[wehoop-wnba-stats-raw];
        direction TB;
        A0[scripts/daily_refresh.sh]-->A1[python/wnba_stats_01_season_endpoints.py];
        A1[python/wnba_stats_01_season_endpoints.py]-->A2[python/wnba_stats_02_game_endpoints.py];
        A2[python/wnba_stats_02_game_endpoints.py]-->A3[python/wnba_stats_03_period_boxscores.py];
        A3[python/wnba_stats_03_period_boxscores.py]-->A35[python/wnba_stats_05_referee_assignments.py];
        A35[python/wnba_stats_05_referee_assignments.py]-->A4[python/wnba_stats_10_leaguegamelog_player_topup.py];
        A4[python/wnba_stats_10_leaguegamelog_player_topup.py]-->A5[python/wnba_stats_20_refill_empty.py];
        A5[python/wnba_stats_20_refill_empty.py]-->A6[python/wnba_stats_99_schedule_master_creation.py];
        A6[python/wnba_stats_99_schedule_master_creation.py]-->A7[ops/publish_season_bundles.sh];
    end;

    subgraph B[wehoop-wnba-stats-data];
        direction TB;
        B0[scripts/daily_wnba_stats_python_processor.sh]-->B1[python/wnba_stats_01_standings_creation.py];
        B1[python/wnba_stats_01_standings_creation.py]-->B2[python/wnba_stats_02_player_season_stats_creation.py];
        B2[python/wnba_stats_02_player_season_stats_creation.py]-->B3[python/wnba_stats_03_team_season_stats_creation.py];
        B3[python/wnba_stats_03_team_season_stats_creation.py]-->B4[python/wnba_stats_04_lineups_creation.py];
        B4[python/wnba_stats_04_lineups_creation.py]-->B5[python/wnba_stats_05_rosters_creation.py];
        B5[python/wnba_stats_05_rosters_creation.py]-->B6[python/wnba_stats_06_coaches_creation.py];
        B6[python/wnba_stats_06_coaches_creation.py]-->B7[python/wnba_stats_07_draft_creation.py];
        B7[python/wnba_stats_07_draft_creation.py]-->B8[python/wnba_stats_08_schedules_creation.py];
        B8[python/wnba_stats_08_schedules_creation.py]-->B9[python/wnba_stats_09_player_game_logs_creation.py];
        B9[python/wnba_stats_09_player_game_logs_creation.py]-->B10[python/wnba_stats_10_pbp_creation.py];
        B10[python/wnba_stats_10_pbp_creation.py]-->B11[python/wnba_stats_11_game_rosters_creation.py];
        B11[python/wnba_stats_11_game_rosters_creation.py]-->B12[python/wnba_stats_12_officials_creation.py];
    end;

    subgraph C[sportsdataverse-data Releases];
        direction TB;
        C1[wnba_stats_schedules];
        C2[wnba_stats_pbp];
        C3[wnba_stats_possessions];
        C4[wnba_stats_game_lineups];
        C5[wnba_stats_lineups];
        C6[wnba_stats_shots];
        C7[wnba_stats_player_boxscores];
        C8[wnba_stats_team_boxscores];
        C9[wnba_stats_player_game_logs];
        C10[wnba_stats_player_season_stats];
        C11[wnba_stats_team_season_stats];
        C12[wnba_stats_game_rosters];
        C13[wnba_stats_rosters];
        C14[wnba_stats_standings];
        C15[wnba_stats_officials];
        C16[wnba_stats_coaches];
        C17[wnba_stats_draft];
        C18[wnba_stats_leaguedash];
    end;

    A-->B;
    B-->C;
```

`scripts/daily_refresh.sh` (raw) and `scripts/daily_wnba_stats_python_processor.sh`
(data) are the drivers; the raw side also publishes whole-season JSON bundles to
its own `wnba-stats-raw-json` release. Stage numbers are intended build order,
not run order.

## **What it produces**

The files are committed here, one commit per season. A season is the calendar year it is played in.

| Folder or file | What it holds |
|---|---|
| `wnba_stats/json/{endpoint}/{season}/{game_id}.json` | Play-by-play, box scores and other per-game endpoints |
| `wnba_stats/json/{endpoint}/{season}/{variant}.json` | Season endpoints, one file per season type and mode |
| `wnba_stats/json/{endpoint}/{season}.json` | Season endpoints with a single answer, such as the draft |

The whole store is also published as one archive per season on the
[`wnba-stats-raw-json`](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/releases/tag/wnba-stats-raw-json) release, which is much
faster than reading the files one by one.

**The season in a path describes the payload.** `{endpoint}/2013.json` holds what the API returned when asked for
2013. An endpoint that ignores its season filter answers with every season instead of an error, so when you add
one, check that two seasons' files differ.

## **Usage**

### **Use the data**

Most people want the finished tables, not these files. [`wehoop`](https://wehoop.sportsdataverse.org/) loads them in R, and
[`sportsdataverse`](https://py.sportsdataverse.org/) loads them in Python.

- **Reprocess or recreate:** a backfill skips files already saved, so running it again fetches only what is missing. To fetch a file again, delete it first. The daily refresh fetches the current season's season-level files again each time.
- **To rebuild the tables** from the saved files, use `wehoop-wnba-stats-data`.
- **Each script's header comment is its full documentation.** Read it before you run one.

### **Run order**

1. **Cold backfill** (rare, multi-hour): `bash scripts/backfill.sh 1997:2026`
   — or, for unattended runs, wrap the sweep in the crash-restart supervisor:
   `tmux new-session -d -s sweepsup 'bash ops/supervise_sweep.sh 1997:2026'`.
   Run `bash ops/commit_loop.sh <launcher_pid>` alongside so multi-hour
   captures are committed per season as they finish, not lost on a crash.
2. **Daily** (cron): `bash scripts/daily_refresh.sh` — current-season top-up,
   then commit+push.
3. **Repair** (as needed): `bash ops/refill_empty_payloads.sh --check`
   to census empty `{}` payloads, then run without `--check` from a
   residential IP to refetch them.
4. **Injury report** (nightly, GitHub Actions, all year):
   `.github/workflows/injury_report.yml` saves the league's official injury
   report PDFs and their rows. See [RUNBOOK.md](RUNBOOK.md#injury-report-github-actions-nightly).
5. **Publish** (after a backfill or season close): `bash
   ops/publish_season_bundles.sh` — a real pipeline stage, not optional:
   `wehoop-wnba-stats-data`'s full rebuilds consume its per-season tarballs
   instead of ~100k per-file GETs.

All `stats.wnba.com` scrapes need a residential IP or the proxy pool — it hangs
(does not error) on datacenter IPs.

### **Ops scripts**

| Script | What / when | Watch |
|---|---|---|
| `scripts/backfill.sh [A:B]` | Full resumable backfill driver (skips on-disk payloads; refuses to run un-proxied). Manual, rare. | `tail -f logs/backfill.log` |
| `ops/supervise_sweep.sh [A:B]` | Crash-restart wrapper around the capture stages (10, 11 and 12 of `scripts/run_pipeline.sh`): relaunches when they fail, stops when they all succeed, gives up after `MAX_RESTARTS`. Launch under tmux/nohup. | `tail -f logs/watchdog_*.log` |
| `ops/commit_loop.sh <pid>` | Commits the store per-season on a timer while a sweep runs, exits when the watched pid dies. Pass the pid — `pgrep` fallback is blind under Git Bash. | `git log --oneline` |
| `ops/commit_raw_json.sh` | Per-season commit+push of captured JSON (both store shapes). Idempotent; the "(Start: YYYY End: YYYY)" subject is parsed downstream. | `git log --oneline` |
| `scripts/daily_refresh.sh` | Cron entry point: sweep the current season, commit+push. Near-no-op in the offseason. | `tail -f logs/daily_refresh_*.log` |
| `ops/publish_season_bundles.sh [A:B]` | Builds one tarball per season under `.bundles/` (not tracked) and uploads to the `wnba-stats-raw-json` release. `DRY_RUN=1` to build without uploading; needs authed `gh`. | script stdout |
| `ops/run_inside_the_game.sh` | nba.com Inside the Game season endpoints (shot quality, gravity; 2025 on), stage 01 narrowed with `--endpoints`. Resumable, run by hand from a residential IP; `USE_PROXY=1` for the pool. | `tail -f logs/inside_the_game.log` |
| `ops/refill_empty_payloads.sh` + `python/wnba_stats_20_refill_empty.py` | Repair pair for `{}` payloads persisted before the empty-payload guard: shell wrapper handles env/proxy/log, the python module deletes files `<= 2` bytes and refetches exactly those tuples. `--check` = census only, no network. | `tail -f logs/wnba_stats_20_refill_empty.log` |
| `python/wnba_stats_10_leaguegamelog_player_topup.py` | One-off top-up of the player-variant leaguegamelog (`*_p.json`); see its docstring for env caveats. | script stdout |
| `scripts/_venv.sh` | Sourced by every driver: resolves `SDV_PY` to the repo `.venv` (override with `WNBA_VENV_PYTHON`). Not run directly. | — |

### **Settings**

Rate/behavior tuning is env-only — never hardcoded — so a throttled run can
be re-paced without code edits:

- `SCRAPE_WORKERS` — sweep parallelism (backfill default 6, daily 4).
- `SDV_PY_NBA_STATS_TIMEOUT` — per-request timeout seconds (drivers default 90).
- `WNBA_VENV_PYTHON` — interpreter override, beats `.venv` (see `scripts/_venv.sh`).
- `PROXY_ENDPOINT` / `PROXY_KEY` / `PROXY_PKG` — proxy pool; live in
  `~/.Renviron`, which the drivers export (Python does not read `.Renviron`).
- `MAX_RESTARTS`, `INTERVAL`, `DRY_RUN`, `BUNDLE_TAG`, `BUNDLE_OUT_DIR` —
  per-script knobs; see the respective headers.

## **Repository layout**

<!-- BEGIN GENERATED: layout -->

```
wehoop-wnba-stats-raw/
├── logs/   # per-run logs (gitignored where large)
├── ops/   # cron definitions and runbooks
│   ├── oneoff/
│   ├── commit_loop.sh
│   ├── commit_raw_json.sh
│   ├── publish_season_bundles.sh
│   ├── refill_empty_payloads.sh
│   └── supervise_sweep.sh
├── python/   # Python pipeline stages, numbered in build order
│   ├── wehoop_wnba_stats_raw_scrape.egg-info/
│   ├── wnba_stats_raw_scrape/
│   ├── wnba_stats_01_season_endpoints.py
│   ├── wnba_stats_02_game_endpoints.py
│   ├── wnba_stats_03_period_boxscores.py
│   ├── wnba_stats_04_injury_report.py
│   ├── wnba_stats_05_referee_assignments.py
│   ├── wnba_stats_10_leaguegamelog_player_topup.py
│   ├── wnba_stats_20_refill_empty.py
│   └── wnba_stats_99_schedule_master_creation.py
├── scripts/   # bash drivers (the daily/weekly entry points)
│   ├── pipeline/
│   ├── _venv.sh
│   ├── backfill.sh
│   ├── daily_refresh.sh
│   └── run_pipeline.sh
├── tests/   # test suite
│   ├── test_endpoint_floor.py
│   ├── test_period_capture.py
│   ├── test_period_count_from_disk.py
│   ├── test_schedule_master.py
│   ├── test_scraper_wiring.py
│   ├── test_season_capture.py
│   └── test_twin_consistency.py
└── wnba_stats/
    └── json/
```

<!-- END GENERATED: layout -->

## **Reports & explainers**

<!-- BEGIN GENERATED: reports -->

| Report | What it is | Last updated |
|---|---|---|
| _none yet_ | — | — |

<!-- END GENERATED: reports -->

## **Automation & status**

<!-- BEGIN GENERATED: status -->

| workflow | schedule | last run |
|---|---|---|
| [![orphan_scripts.yml](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/actions/workflows/orphan_scripts.yml/badge.svg)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/actions/workflows/orphan_scripts.yml) | on push / dispatch | 2026-08-27 |
| [![tests.yml](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/actions/workflows/tests.yml/badge.svg)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw/actions/workflows/tests.yml) | on push / PR / dispatch | 2026-08-27 |

<!-- END GENERATED: status -->

## **Consumers**

The packages that read what this repo produces:

- **R:** [wehoop](https://wehoop.sportsdataverse.org): docs at <https://wehoop.sportsdataverse.org>
- **Python:** [`sportsdataverse.wnba (raw-store backend)`](https://github.com/sportsdataverse/sportsdataverse-py): docs at <https://py.sportsdataverse.org>

Related repositories:

- [wehoop-wbb-raw repository (source: ESPN)](https://github.com/sportsdataverse/wehoop-wbb-raw)
- [wehoop-wbb-data repository (source: ESPN)](https://github.com/sportsdataverse/wehoop-wbb-data)
- [wehoop-wnba-raw repository (source: ESPN)](https://github.com/sportsdataverse/wehoop-wnba-raw)
- [wehoop-wnba-data repository (source: ESPN)](https://github.com/sportsdataverse/wehoop-wnba-data)
- [wehoop-wnba-stats-data repository (source: WNBA Stats)](https://github.com/sportsdataverse/wehoop-wnba-stats-data)
- [ncaa-wbb-hoops-raw repository (source: stats.ncaa.org)](https://github.com/sportsdataverse/ncaa-wbb-hoops-raw)
- [ncaa-wbb-hoops-data repository (source: stats.ncaa.org)](https://github.com/sportsdataverse/ncaa-wbb-hoops-data)

## **Stage inventory**

Every numbered pipeline stage in `python/` (auto-listed; run subsets with the `scripts/*.sh` drivers by number or name):

- `python/wnba_stats_01_season_endpoints.py`
- `python/wnba_stats_02_game_endpoints.py`
- `python/wnba_stats_03_period_boxscores.py`
- `python/wnba_stats_04_injury_report.py`
- `python/wnba_stats_05_referee_assignments.py`
- `python/wnba_stats_10_leaguegamelog_player_topup.py`
- `python/wnba_stats_20_refill_empty.py`
- `python/wnba_stats_99_schedule_master_creation.py`

## **Maintainer setup**

- **Python 3 with [uv](https://docs.astral.sh/uv/).** These are the checks `tests.yml` runs:

  ```sh
  uv sync --frozen --dev
  uv run pytest -q -m "not archive"
  uv run ruff check python tests
  (for f in scripts/*.sh; do bash -n "$f" || exit 1; done)
  ```

- **Secrets (names only):** `SDV_GH_TOKEN` lets a push start the build in `wehoop-wnba-stats-data`.
- Contributions are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) has the commit and pull request rules; run the checks above instead of its R package steps.

## **The SportsDataverse**

`wehoop-wnba-stats-raw` is part of the [SportsDataverse](https://sportsdataverse.org/), a set of
open-source packages for sports data. It stores the raw stats.wnba.com data behind the tables that `wehoop` and the Python package load.

| Package | Sport / Scope |
|---|---|
| [**cfbfastR**](https://cfbfastR.sportsdataverse.org/) | College football |
| [**hoopR**](https://hoopR.sportsdataverse.org/) | Men's basketball (NBA and NCAA) |
| [**wehoop**](https://wehoop.sportsdataverse.org/) | Women's basketball (WNBA and NCAA) |
| [**fastRhockey**](https://fastRhockey.sportsdataverse.org/) | Hockey (NHL and PWHL) |
| [**baseballr**](https://billpetti.github.io/baseballr/) | Baseball (MLB, MiLB, NCAA) |
| [**softballR**](https://github.com/sportsdataverse/softballR) | College softball |
| [**oddsapiR**](https://oddsapiR.sportsdataverse.org/) | Sports betting odds |
| [**recruitR**](https://recruitR.sportsdataverse.org/) | College football recruiting |
| [**usfootballR**](https://usfootballR.sportsdataverse.org/) | US soccer |
| [**cfbseedR**](https://cfbseedR.sportsdataverse.org/) · [**cfb4th**](https://cfb4th.sportsdataverse.org/) | CFB playoff simulation · fourth-down decisions |
| [**cfbplotR**](https://cfbplotR.sportsdataverse.org/) · [**sdvplotR**](https://sdvplotR.sportsdataverse.org/) · [**sportyR**](https://sportyR.sportsdataverse.org/) | Logos, colors, tables · playing surfaces |
| [**sportsdataverse-R**](https://r.sportsdataverse.org/) | Umbrella R metapackage |
| [**sportsdataverse-py**](https://py.sportsdataverse.org/) · [**sportsdataverse.js**](https://js.sportsdataverse.org/) | Python and Node.js |

See the full ecosystem at [sportsdataverse.org](https://sportsdataverse.org/).

## **Follow [wehoop](https://x.com/wehoop) and the [SportsDataverse](https://x.com/SportsDataverse) on X and star this repo**

[![X Follow](https://img.shields.io/twitter/follow/wehoop?color=blue&label=%40wehoop&logo=x&style=for-the-badge)](https://x.com/wehoop)
[![X Follow](https://img.shields.io/twitter/follow/SportsDataverse?color=blue&label=%40SportsDataverse&logo=x&style=for-the-badge)](https://x.com/SportsDataverse)

[![GitHub stars](https://img.shields.io/github/stars/sportsdataverse/wehoop-wnba-stats-raw.svg?color=eee&logo=github&style=for-the-badge&label=Star%20wehoop--wnba--stats--raw&maxAge=2592000)](https://github.com/sportsdataverse/wehoop-wnba-stats-raw)

## **Our Authors**

- [Saiem Gilani](https://x.com/saiemgilani)
  <a href="https://x.com/saiemgilani" target="blank"><img src="https://img.shields.io/twitter/follow/saiemgilani?color=blue&label=%40saiemgilani&logo=x&style=for-the-badge" alt="@saiemgilani" /></a>
  <a href="https://github.com/saiemgilani" target="blank"><img src="https://img.shields.io/github/followers/saiemgilani?color=eee&logo=Github&style=for-the-badge" alt="@saiemgilani" /></a>

- [Geoffery Hutchinson](https://x.com/hutchngo)
  <a href="https://x.com/hutchngo" target="blank"><img src="https://img.shields.io/twitter/follow/hutchngo?color=blue&label=%40hutchngo&logo=x&style=for-the-badge" alt="@hutchngo" /></a>
  <a href="https://github.com/hutchngo" target="blank"><img src="https://img.shields.io/github/followers/hutchngo?color=eee&logo=Github&style=for-the-badge" alt="@hutchngo" /></a>

## **Code of Conduct**

This project has a [Code of Conduct](CODE_OF_CONDUCT.md). By contributing, you agree to follow it.

## **Citations**

To cite this data in publications, please use:

```bibtex
@misc{wehoop_wnba_stats_raw,
  author = {Gilani, Saiem and Hutchinson, Geoffery},
  title = {wehoop-wnba-stats-raw: raw WNBA Stats data for the SportsDataverse},
  url = {https://github.com/sportsdataverse/wehoop-wnba-stats-raw},
  year = {2023}
}
```

## **License**

The data in this repository and its releases is licensed under the [Creative Commons Attribution 4.0 International license (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/); see [LICENSE](LICENSE). You may share and adapt SportsDataverse's part of it for any purpose, including commercially, as long as you give credit. Suggested credit: "Data: SportsDataverse (sportsdataverse.org), CC BY 4.0."

The license covers SportsDataverse's rights in the data: how it was collected, cleaned, joined and modeled. It doesn't grant rights a source holds itself, such as league or team names and logos or a provider's own terms, and it doesn't cover betting lines or odds that appear in the data.

How this applies to private research, commercial use and upstream providers' terms: see [DATA-USE.md](https://github.com/sportsdataverse/sportsdataverse-data/blob/main/DATA-USE.md).

### Tracking retries

Stage 02 checks the two team IDs, players and minutes before filling a missing or empty tracking file. Failed retries leave the old file intact. The first anomalous player sample for a game stays locally under the endpoint's `.tracking-review/` directory, outside season bundles. Check the log for its path. A provider clock such as `5:60` requires review. The scraper does not normalize it. As with the rest of the store, run only one writer per game.

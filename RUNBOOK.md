# RUNBOOK — WNBA stats raw pipeline

Every operation on this repo is a numbered stage under `scripts/pipeline/`,
sequenced by the single orchestrator `scripts/run_pipeline.sh`. A daily refresh
and a cold backfill are **the same stages with different env**, not two
scripts — that separation is what let the two drivers drift apart previously,
one growing a census gate and a commit loop while the other grew the
schedule-master rebuild, and neither having the other's.

## Stages

| # | Stage | Does | Idempotent? | Needs network |
|---|---|---|---|---|
| 00 | `00_preflight.sh` | Import preflight, proxy env, and a `--check` on each capture stage that sizes the work without fetching | yes | no |
| 10 | `10_season_endpoints.sh` | Season-level payloads. Persists `leaguegamelog`, the game index 11 and 12 read back | yes | **yes** |
| 11 | `11_game_endpoints.sh` | Per-game whole-game payloads | yes | **yes** |
| 12 | `12_period_boxscores.sh` | Per-period boxscores (the four quarters from 2006 on), sized from each game's persisted play-by-play | yes | **yes** |
| 16 | `16_referee_assignments.sh` | The WNBA's referee crews for the last 7 days, from `official.nba.com` | yes | **yes** |
| 20 | `20_refill_empty.sh` | Deletes payloads persisted as empty and refetches them | yes | **yes** |
| 30 | `30_schedule_master.sh` | Rebuilds the schedule master + coverage index | yes | no |
| 40 | `40_commit.sh` | Commit + push, one commit per season | yes | no |
| 50 | `50_publish_bundles.sh` | Refreshes the per-season tarballs on `wnba-stats-raw-json` | yes | no |

Stage 30 is **advisory**: the master is a claim *about* the payloads, so a
failure there does not stop stage 40 from committing the payloads themselves.
Stage 16 is advisory too: it is a separate site, and the next run asks for the same
days again. For a range, set `REFEREE_DATES=2026-05-01:2026-10-31`.
Every other stage stops the chain on failure.

The capture stages 10 → 11 → 12 are ordered by a DATA dependency through the
store, not by shared memory: 10 persists the game index, 11 and 12 read it
back. Each can be run, resumed, re-run or skipped on its own.


### Python stages (`python/`)

One scope per stage — the directory listing IS the enumeration, same
convention as the `-data` siblings' `wnba_stats_NN_*_creation.py`.

| # | Module | Scope | Reads | Invoked by |
|---|---|---|---|---|
| 01 | `wnba_stats_01_season_endpoints.py` | season-level payloads | — | `10_season_endpoints.sh` |
| 02 | `wnba_stats_02_game_endpoints.py` | one payload per game per endpoint | `leaguegamelog` on disk | `11_game_endpoints.sh` |
| 03 | `wnba_stats_03_period_boxscores.py` | per-period boxscores | `leaguegamelog` + each game's `playbyplayv3` on disk | `12_period_boxscores.sh` |
| 04 | `wnba_stats_04_injury_report.py` | the official injury report, one file per date | the league's PDFs, not `stats.wnba.com` | `.github/workflows/injury_report.yml` |
| 05 | `wnba_stats_05_referee_assignments.py` | referee crews, one file per game date | `official.nba.com`, not `stats.wnba.com` | `16_referee_assignments.sh` |
| 10 | `wnba_stats_10_leaguegamelog_player_topup.py` | PLAYER variant of `leaguegamelog` | — | **no mode** — run manually |
| 20 | `wnba_stats_20_refill_empty.py` | repair: empty `{}` payloads | the store | `20_refill_empty.sh` |
| 99 | `wnba_stats_99_schedule_master_creation.py` | schedule master + coverage index | the whole store | `30_schedule_master.sh` |

Bands, so a new stage never renumbers its neighbours: **01-09** capture scopes,
**10-19** additive top-ups, **20-29** repair, **99** index rebuild. A retired
stage leaves a HOLE — the numbers must mean the same thing in the WWNBA twin.

Stages 01 to 03 take the same CLI: `[--check] [--game-ids=FILE] LO:HI`.
`--check` sizes the work and verifies the proxy pool without fetching.

Unnumbered modules are **import seams**, not stages — no `main()`, they capture
nothing:

- `_capture_runtime.py` — the plumbing every capture stage shares: league
  binding, per-endpoint season floors, proxy pool + sticky transport, progress
  heartbeat, health summary, and the game-index read. Kept in one place rather
  than duplicated three ways.
- `endpoints.py`, `period_capture.py`, `season_capture.py` — re-export the
  shared sdv-py engine.
- `schedule_master.py` — the logic stage 99 is a thin entry point over.

## Modes

| Mode | Seasons default | Stages | Workers |
|---|---|---|---|
| `daily` | current season (the calendar year) | `10,11,12,30,40` | 4 |
| `backfill` | `1997:current` | `00,10,11,12,20,30,40,50` | 6 |
| `repair` | current season | `20,30,40` | inherited |

```sh
bash scripts/run_pipeline.sh                        # daily, current season
bash scripts/run_pipeline.sh -m backfill            # cold backfill
bash scripts/run_pipeline.sh -m backfill -s 2015:2020
bash scripts/run_pipeline.sh -m repair -s 2019
bash scripts/run_pipeline.sh -k 11,12 -s 2026       # only these stages
DRY_RUN=1 bash scripts/run_pipeline.sh -m backfill  # print the plan, run nothing
```

Watch a run:

```sh
tail -f logs/pipeline_<mode>_<stamp>.log
```

Every run ends with a grep-able `[run] EXIT=<rc>` line. Do not trust an earlier
"complete" message — stages can print one before a later stage fails.

## Season convention

**Season = END year**, on disk, in CLI args and in commit labels: 1995-96 is
`1997`, and `2026` means 2025-26. October rolls the current season
forward, so for three months of the year the current season is not the calendar
year — `current_season()` in the orchestrator owns that math.

## Where it runs

Droplet cron, **not** GitHub Actions: `stats.wnba.com` hangs rather than
errors on a datacenter IP, so no hosted runner can do the scrape. The only
in-repo workflow is offline tests. A cold backfill should be run by hand from a
residential IP, under tmux, with `ops/supervise_sweep.sh` as the
crash-restart wrapper and `ops/commit_loop.sh` committing finished seasons
on a timer so a crashed box cannot lose gigabytes of captured work.

The one exception is the injury report (stage 04, next section).

## Injury report (GitHub Actions, nightly)

`.github/workflows/injury_report.yml` runs stage 04 every night after midnight ET, all year. It
saves the last 7 finished days that are not saved yet:

- `wnba_stats/json/injury_report/{YYYY}/{date}.json`: the parsed rows of every report that changed,
  plus every time asked and every time published.
- `wnba_stats/pdf/injury_report/{YYYY}/{date}.tar.xz`: the PDFs of those same reports.

The source is `ak-static.cms.nba.com`, not `stats.wnba.com`. It refuses the droplet's IP,
and the droplet cron stops from November to April, so this runs on GitHub. The archive starts
2026-05-07. A date without a file had no report (the off-season, the All-Star break).

- **By hand:** run the workflow with a `dates` range, or
  `python python/wnba_stats_04_injury_report.py 2026-05-07:2026-05-31` (`--check` sizes it).
- **Red run:** a date that failed is not saved and is asked again for 7 nights; after that, give
  its range by hand. In June to September the run also fails after 21 days without a report,
  since a moved archive looks the same as a quiet day.
- **Pushes:** the workflow pushes to `main`, so `ops/commit_raw_json.sh` rebases when it is behind.
  The data-repo trigger ignores the injury report files.

## Rate tuning is env-only

Never hardcode pace — every knob is an environment variable so it can be
re-tuned without a code change:

| Env | Default | Meaning |
|---|---|---|
| `SEASONS` | per mode | Season or `LO:HI` range |
| `SCRAPE_WORKERS` | 4 daily / 6 backfill | Per-game fetch threads |
| `SEASON_REFRESH` | 1 daily / unset backfill | Stage 10 re-fetches season-level payloads that already exist (current-season index, aggregates, rosters), and keeps `coachingstafflog/{season}/{team}.json`: every coach the rosters have listed, with the first capture to list the coach (`FIRST_SEEN`, null for a coach already in the season's first one) and the first one without them (`GONE_BY`), so these are capture dates, not hiring dates. The 2026 log starts July 23, the first capture |
| `SDV_PY_NBA_STATS_TIMEOUT` | 90 | Per-request timeout (s) |
| `REFILL_APPLY` | 1 | `0` = stage 20 censuses only, refetches nothing |
| `DRY_RUN` | 0 | `1` = print the stage plan and exit |
| `STATS_RATE_HITS` / `STATS_RATE_WINDOW` | unset | Stage 01 makes at most HITS calls per WINDOW seconds; unset = no pacing |

## Layout — drivers vs operational tools

`scripts/` holds **drivers only**, so what is on the daily path is obvious:

| Path | Role |
|---|---|
| `scripts/run_pipeline.sh` | the one orchestrator |
| `scripts/daily_refresh.sh` | shim → `-m daily` (the droplet cron entry) |
| `scripts/backfill.sh` | shim → `-m backfill` |
| `scripts/pipeline/NN_*.sh` | the numbered stages |
| `scripts/_venv.sh` | sourced interpreter resolver |

`ops/` holds recurring operational tools that are **not** pipeline stages and
are run by hand: `supervise_sweep.sh` (crash-restart wrapper),
`commit_loop.sh` (commits a long sweep as it runs), `commit_raw_json.sh`,
`refill_empty_payloads.sh`, `publish_season_bundles.sh` (or, with no checkout of the
store, the `Publish season bundles` workflow: it builds with the same script, compares each
bundle with git through `python/check_season_bundle.py`, and uploads only when every season
passed), and
`run_inside_the_game.sh` (the Inside the Game season endpoints, stage 01 narrowed
with `--endpoints`; its header has the run and watch commands).

## Legacy entry points

`daily_refresh.sh` and `run_backfill.sh` are kept as thin shims that
delegate to the orchestrator, so the droplet cron entry and any muscle memory
keep working. New work goes in a stage, never in a shim.

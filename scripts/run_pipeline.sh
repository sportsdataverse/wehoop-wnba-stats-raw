#!/usr/bin/env bash
# One orchestrator for the WNBA stats raw pipeline.
#
# The stages under scripts/pipeline/ are the ONLY implementation. A daily
# refresh and a cold backfill are the same stages with different env and a
# different stage list -- deliberately not two parallel scripts, which is how
# `daily_refresh.sh` and the backfill driver drifted apart in the first place
# (one grew a census gate and a commit loop, the other grew the schedule-master
# rebuild; neither had the other's).
#
#   bash scripts/run_pipeline.sh                       # daily, current season
#   bash scripts/run_pipeline.sh -m backfill           # cold backfill, 1997:current
#   bash scripts/run_pipeline.sh -m backfill -s 2015:2020
#   bash scripts/run_pipeline.sh -m repair -s 2019
#   bash scripts/run_pipeline.sh -k 10,40 -s 2026      # only these stages
#   DRY_RUN=1 bash scripts/run_pipeline.sh -m backfill # print the plan, run nothing
#
# Watch a run:  tail -f logs/pipeline_<mode>_<stamp>.log
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO" || exit 1

# Proxy credentials live in ~/.Renviron, which only R loads -- cron and plain
# shells do not. Lift them here at call time so every entry point (cron shim,
# backfill, manual) gets them; the daily cron failed on "no proxies" every day
# from 2026-08-18 to 09-01 for want of this block. Values are never echoed.
for f in "${HOME}/.Renviron" "${HOME}/Documents/.Renviron"; do
  [ -f "${f}" ] || continue
  for v in PROXY_ENDPOINT PROXY_KEY PROXY_PKG; do
    if [ -z "${!v:-}" ]; then
      val="$(sed -nE "s/^[[:space:]]*${v}[[:space:]]*=[[:space:]]*//p" "${f}"              | head -1 | tr -d "\"'" | tr -d '\r')"
      [ -n "${val}" ] && export "${v}=${val}"
    fi
  done
done

MODE="daily"; SEASONS=""; ONLY=""
while getopts m:s:k:h flag; do
  case "$flag" in
    m) MODE=$OPTARG;;
    s) SEASONS=$OPTARG;;
    k) ONLY=$OPTARG;;
    h) sed -n '2,20p' "${BASH_SOURCE[0]}"; exit 0;;
    *) echo "usage: $0 [-m daily|backfill|repair] [-s SEASONS] [-k 10,40]" >&2; exit 2;;
  esac
done

# Season = the calendar year the WNBA plays in (May to October). Nothing rolls
# forward in October: the playoffs and the Finals belong to the season that
# tipped off in May. This function came from the NBA twin with the NBA's rule
# (October starts the next season), and from 2026-10-01 the daily captured a
# "2027" that does not exist, 0 games and exit 0, while the 2026 playoffs went
# uncaptured. tests/test_current_season.py runs it with `date` stubbed.
current_season() {
  date -u +%Y
}

case "$MODE" in
  daily)
    SEASONS="${SEASONS:-$(current_season)}"
    STAGES="${ONLY:-10,11,12,16,30,40}"
    export SCRAPE_WORKERS="${SCRAPE_WORKERS:-4}"
    # Re-fetch season-level payloads that already exist. Resume-on-presence froze
    # the current season's leaguegamelog (the game index stages 11/12 read) at
    # 2026-08-30 for 24 days while every run exited 0. Backfill keeps resume.
    export SEASON_REFRESH="${SEASON_REFRESH:-1}"
    ;;
  backfill)
    SEASONS="${SEASONS:-1997:$(current_season)}"
    # 00 gates on a census before spending a single request; 50 refreshes the
    # release tarballs, which only a backfill has a reason to do.
    STAGES="${ONLY:-00,10,11,12,20,30,40,50}"
    export SCRAPE_WORKERS="${SCRAPE_WORKERS:-6}"
    ;;
  repair)
    SEASONS="${SEASONS:-$(current_season)}"
    STAGES="${ONLY:-20,30,40}"
    ;;
  *) echo "unknown mode '$MODE' (expected daily|backfill|repair)" >&2; exit 2;;
esac
export SEASONS

mkdir -p logs
LOG="logs/pipeline_${MODE}_$(date -u +%Y%m%d_%H%M%S).log"

# Stage 30 is advisory: the schedule master is a claim ABOUT the payloads, so a
# failure there must not stop stage 40 from committing the payloads themselves.
# So is stage 16: official.nba.com is a separate source, and it asks for the same
# 7 days again tomorrow.
NON_FATAL="16,30"

{
  echo "[run] mode=$MODE seasons=$SEASONS stages=$STAGES"
  echo "[run] log=$LOG"
  if [ "${DRY_RUN:-0}" = "1" ]; then
    echo "[run] DRY_RUN=1 -- plan only:"
    IFS=',' read -ra want <<< "$STAGES"
    for n in "${want[@]}"; do
      f=$(ls "scripts/pipeline/${n}_"*.sh 2>/dev/null | head -1)
      echo "  would run: ${f:-<no stage $n>}"
    done
    exit 0
  fi

  RC=0
  IFS=',' read -ra want <<< "$STAGES"
  for n in "${want[@]}"; do
    f=$(ls "scripts/pipeline/${n}_"*.sh 2>/dev/null | head -1)
    if [ -z "$f" ]; then
      echo "[run] ::error ::no stage numbered $n under scripts/pipeline/"; RC=1; continue
    fi
    echo "[run] ---- $(basename "$f") ----"
    bash "$f"
    rc=$?
    if [ "$rc" -ne 0 ]; then
      case ",$NON_FATAL," in
        *",$n,"*) echo "[run] $(basename "$f") failed (rc=$rc) -- advisory, continuing";;
        *) echo "[run] ::error ::$(basename "$f") failed (rc=$rc) -- stopping the chain"
           RC=$rc; break;;
      esac
    fi
  done
  echo "[run] EXIT=$RC"
  exit "$RC"
} 2>&1 | tee -a "$LOG"
exit "${PIPESTATUS[0]}"

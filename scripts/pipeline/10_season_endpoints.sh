#!/usr/bin/env bash
# Season-level payloads. Persists leaguegamelog, which stages 11 and 12 read
# back as their game index -- so this runs first.
#
# Stage 10 of the WNBA stats raw pipeline. Every stage is independently
# runnable and idempotent -- run it directly, or let scripts/run_pipeline.sh
# sequence it. See RUNBOOK.md for the stage table.
#
# Contract shared by every stage:
#   * reads SEASONS (e.g. "2026" or "1996:2026") from the environment
#   * resolves its interpreter through scripts/_venv.sh -- never `uv run`,
#     which would resync the venv under a running multi-hour sweep
#   * exits non-zero on failure so the orchestrator can stop the chain
set -uo pipefail

STAGE="10_season_endpoints"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO" || exit 1

# shellcheck source=scripts/_venv.sh
. "$REPO/scripts/_venv.sh"
PY="$SDV_PY"
SEASONS="${SEASONS:-}"

: "${SEASONS:?[$STAGE] SEASONS is required}"

# Rate tuning is ENV-ONLY by convention -- never hardcode pace, so it can be
# re-tuned without a code change. Daily uses a gentler default than a backfill.
export SCRAPE_WORKERS="${SCRAPE_WORKERS:-4}"
export SDV_PY_WNBA_STATS_TIMEOUT="${SDV_PY_WNBA_STATS_TIMEOUT:-90}"

echo "[$STAGE] $SEASONS (workers=$SCRAPE_WORKERS timeout=${SDV_PY_WNBA_STATS_TIMEOUT}s)"
# Resume is presence-on-disk, so Ctrl-C + rerun is always safe.
PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 "$PY" python/wnba_stats_01_season_endpoints.py "$SEASONS"
rc=$?

# Player-mode leaguegamelog ({season_type}_p.json): stage 01 captures only the team
# variant. One call per season type; wehoop-wnba-stats-data builds player game logs
# and the box prior from it. Daily mode (SEASON_REFRESH=1) re-fetches the current
# season's capture, which otherwise froze at its first write (2026 stopped at Jul 22).
if [ "$rc" -eq 0 ]; then
  refresh=""; [ "${SEASON_REFRESH:-0}" = 1 ] && refresh="--refresh"
  PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 "$PY" python/wnba_stats_10_leaguegamelog_player_topup.py ${refresh:+"$refresh"} "$SEASONS" || rc=$?
fi
exit "$rc"

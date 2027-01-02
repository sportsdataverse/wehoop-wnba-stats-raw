#!/usr/bin/env bash
# Save the WNBA's referee assignments for the last 7 days (official.nba.com).
#
# Stage 16 of the WNBA stats raw pipeline (the NBA twin's number for the same
# source). Every stage is independently runnable and idempotent -- run it
# directly, or let scripts/run_pipeline.sh sequence it. See RUNBOOK.md for the
# stage table. Source is official.nba.com, NOT stats.wnba.com: 7 requests, under
# a minute. REFEREE_DATES=2026-05-01:2026-10-31 asks for a range instead.
#
# Contract shared by every stage:
#   * resolves its interpreter through scripts/_venv.sh -- never `uv run`
#   * exits non-zero on failure so the orchestrator can stop the chain
set -uo pipefail

STAGE="16_referee_assignments"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO" || exit 1

# shellcheck source=scripts/_venv.sh
. "$REPO/scripts/_venv.sh"
PY="$SDV_PY"

# A blocked or dead proxy is answered by the next one, not by retrying it for minutes.
export SDV_PY_HTTP_RETRIES="${SDV_PY_HTTP_RETRIES:-2}"
echo "[$STAGE] ${REFEREE_DATES:-last 7 days}"
PYTHONUNBUFFERED=1 timeout "${REFEREE_MAX_SECS:-600}" \
  "$PY" python/wnba_stats_05_referee_assignments.py ${REFEREE_DATES:+"$REFEREE_DATES"}

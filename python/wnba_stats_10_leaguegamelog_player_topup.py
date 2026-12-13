"""Top-up: capture player-variant leaguegamelog into the raw store.

The season sweep captured leaguegamelog with the default player_or_team="T"
(``{season_type}.json``); the player variant lands additively beside it as
``{season_type}_p.json`` — same convention as hoopR-nba-stats-raw. Skips
files that already exist, never writes an empty payload. ``--refresh``
re-fetches captures that exist (meant for the current season, which changes
daily; stage 10 passes it in daily mode, as the NBA twin does). A refresh
makes one attempt (no retry loop on the daily path); when it fails, answers no
rows or answers fewer rows than the file holds, the file is kept and the run
goes on. A capture that does not exist yet still retries and raises. Every
write is atomic (a temp file, then ``os.replace``).

Run from a residential IP, or with PROXY_ENDPOINT/PROXY_KEY/PROXY_PKG set
(stats.wnba.com hangs, rather than errors, on a datacenter IP -- see
``_proxy_provider``)::

    python python/wnba_stats_10_leaguegamelog_player_topup.py [start_year] [end_year]
    python python/wnba_stats_10_leaguegamelog_player_topup.py --refresh 2026
    python python/wnba_stats_10_leaguegamelog_player_topup.py 2020:2026

Note: the private ``STATS_RATE_DELAY_S`` / ``STATS_RATE_RETRIES`` /
``STATS_RATE_RETRY_PAUSE_S`` env names below predate the repo convention
(the ``SCRAPE_WORKERS`` / ``SDV_PY_NBA_STATS_TIMEOUT`` family used by the
other scrapers). Kept as-is for compatibility with existing run recipes.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from sportsdataverse.scrape.stats.proxy import ProxyHealth, RoundRobin, load_proxies
from sportsdataverse.scrape.stats.session_transport import SessionTransport
from sportsdataverse.wnba.wnba_stats import wnba_stats_leaguegamelog

STORE = Path(__file__).resolve().parents[1] / "wnba_stats" / "json" / "leaguegamelog"
SEASON_TYPES = {"Regular Season": "regular-season_p", "Playoffs": "playoffs_p"}
# Rate tuning is env-only so a throttled run can be re-paced without edits.
DELAY_S = float(os.environ.get("STATS_RATE_DELAY_S", "2.0"))
RETRIES = int(os.environ.get("STATS_RATE_RETRIES", "3"))
RETRY_PAUSE_S = float(os.environ.get("STATS_RATE_RETRY_PAUSE_S", "60"))


def _proxy_provider() -> SessionTransport | None:
    """A SessionTransport over the shared proxy pool when PROXY_* env is set, else None.

    Routes through the same ``sportsdataverse.scrape.stats`` machinery
    ``_capture_runtime.py`` uses -- never ``proxy_url=`` directly -- so a
    faulted/blocked proxy is recorded into ``ProxyHealth`` and the session
    rotates itself, instead of this script's own retry loop silently eating it.

    A previous version of this function imported the nonexistent
    ``wnba_data_build.scrape.proxy`` (the -data repo's package -- not
    importable from -raw) and swallowed the resulting ``ImportError``, so this
    always returned ``None`` and every run was silently proxy-less no matter
    the PROXY_* environment. If PROXY_ENDPOINT/KEY/PKG are all set but
    ``load_proxies()`` still comes back empty, that is a real misconfiguration
    (bad credentials, unreachable endpoint, malformed payload) and must raise
    rather than repeat that mistake.
    """
    proxies = load_proxies()
    if not proxies:
        if all(os.environ.get(v) for v in ("PROXY_ENDPOINT", "PROXY_KEY", "PROXY_PKG")):
            raise RuntimeError(
                "PROXY_ENDPOINT/PROXY_KEY/PROXY_PKG are all set but load_proxies() "
                "returned no proxies -- fix the proxy config rather than run "
                "proxy-less against stats.wnba.com (which hangs, not errors, from a "
                "datacenter IP)."
            )
        return None
    print(f"rotating through {len(proxies)} proxies")
    health = ProxyHealth(error_log=os.environ.get("STATS_ERROR_LOG", "logs/errors.jsonl"))
    return SessionTransport(RoundRobin(proxies, health=health), health)


def _seasons(args: list[str]) -> range:
    """``[]`` -> 1997 through this year; ``["a:b"]`` / ``["a"]`` (stage 01's SEASONS spec); ``["a", "b"]`` -> a-b."""
    if not args:
        return range(1997, time.gmtime().tm_year + 1)
    if len(args) == 1:
        lo, _, hi = args[0].partition(":")
        return range(int(lo), int(hi or lo) + 1)
    return range(int(args[0]), int(args[1]) + 1)


# a coding or contract error (a renamed sdv-py argument, say) is raised, never kept as a stale capture
_BUG = (TypeError, AttributeError, KeyError, ImportError, NameError)


def _games(payload: object) -> dict[str, str]:
    """``{GAME_ID: GAME_DATE}`` of a leaguegamelog payload; ValueError on any other shape (stats.wnba.com changed it)."""
    sets = payload.get("resultSets") if isinstance(payload, dict) else None
    if not isinstance(sets, list) or not all(
        isinstance(rs, dict)
        and isinstance(rs.get("headers"), list)
        and isinstance(rs.get("rowSet"), list)
        for rs in sets
    ):
        raise ValueError("leaguegamelog payload has no resultSets[].headers/rowSet")
    out: dict[str, str] = {}
    for rs in sets:
        h = rs["headers"]
        if rs["rowSet"] and not {"GAME_ID", "GAME_DATE"} <= set(h):
            raise ValueError(f"leaguegamelog rows lack GAME_ID/GAME_DATE: {h}")
        for r in rs["rowSet"]:
            out[str(r[h.index("GAME_ID")])] = str(r[h.index("GAME_DATE")])[:10]
    return out


def _held_games(out: Path) -> dict[str, str]:
    """The capture on disk's games; an unreadable file holds none (a refresh overwrites it)."""
    try:
        return _games(json.loads(out.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        print(f"::warning::{out}: unreadable ({exc}); a refresh overwrites it")
        return {}


def _write(out: Path, payload: dict) -> None:
    """Atomic: a crash mid-write leaves the previous capture, never a truncated one or a stray temp file."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    try:
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)


def _staler(new: dict[str, str], old: dict[str, str]) -> str | None:
    """Why the answer is staler than the file (it drops a game or ends earlier), or None. A correction that changes
    rows within the same games is written."""
    if missing := sorted(set(old) - set(new)):
        return f"{len(missing)} games on disk are missing from the answer (e.g. {missing[0]})"
    if old and max(new.values(), default="") < max(old.values()):
        return f"the answer ends {max(new.values(), default='-')}, the file {max(old.values())}"
    return None


def main() -> int:
    refresh = "--refresh" in sys.argv[1:]
    seasons = _seasons([a for a in sys.argv[1:] if a != "--refresh"])
    provider = _proxy_provider()
    for year in seasons:
        for stype, slug in SEASON_TYPES.items():
            out = STORE / str(year) / f"{slug}.json"
            if out.exists() and not refresh:
                print(f"skip {year} {stype}: exists")
                continue
            payload = None
            kept = (
                out.exists()
            )  # a refresh: the capture on disk stands unless a fresher one replaces it
            tries = 1 if kept else RETRIES
            for attempt in range(1, tries + 1):
                try:
                    payload = wnba_stats_leaguegamelog(
                        player_or_team_abbreviation="P",
                        season=str(year),
                        season_type_all_star=stype,
                        league_id="10",
                        return_parsed=False,
                        transport=provider,
                    )
                    break
                except _BUG:
                    raise
                except Exception as exc:  # network: a timeout is throttling; pause and retry
                    print(f"retry {attempt}/{tries} {year} {stype}: {exc}")
                    if attempt == tries:
                        if kept:
                            print(
                                f"::warning::KEPT {year} {stype}: refresh failed ({exc}); the capture stands"
                            )
                            break
                        raise
                    time.sleep(RETRY_PAUSE_S)
            if payload is None:
                time.sleep(DELAY_S)
                continue
            new = _games(payload)  # raises on a changed shape
            why = _staler(new, _held_games(out)) if kept else None
            if not new:
                print(f"EMPTY {year} {stype}: not written")
            elif why:
                print(f"::warning::KEPT {year} {stype}: {why}")
            else:
                try:
                    _write(out, payload)
                except OSError as exc:  # Windows: a scanner holding the target
                    if not kept:
                        raise
                    print(f"::warning::KEPT {year} {stype}: write failed ({exc})")
                else:
                    print(f"wrote {year} {stype}: {len(new)} games")
            time.sleep(DELAY_S)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python
"""Save the official WNBA injury report, one JSON and one PDF archive per report date.

Source: ``ak-static.cms.nba.com/referee/wnba_injury/Injury-Report_{date}_{slot}.pdf`` (static
S3 behind Akamai), every 15 minutes in US Eastern time since 2026-05-07. The fetch and the
parser live in sdv-py (``sportsdataverse.wnba.wnba_official_injury``); this stage decides which
slots to ask for and what to keep. The league publishes no promise to keep the files.

Layout (season = the calendar year)::

    wnba_stats/json/injury_report/{YYYY}/{YYYY-MM-DD}.json
    {"date": "2026-06-24", "probed": ["2026-06-24T00:00", ...],    # every slot asked
     "published": ["2026-06-24T00:00", ...],                       # the ones that had a report
     "slots": [{"report_time": "...", "url": "...", "rows": [...]}, ...]}

    wnba_stats/pdf/injury_report/{YYYY}/{YYYY-MM-DD}.tar.xz        # the kept slots' own PDFs

The report is reprinted every 15 minutes, mostly unchanged, so only a slot whose rows differ
from the previous kept slot is stored: about 11 of a game day's 96. ``date`` / ``probed`` /
``slots`` are the shape of the NBA twin's files (hoopR-nba-stats-raw ``injury_report``).

A date is saved once, whole, after it is over in US Eastern time, and is never asked again. A
failed request saves nothing for its date, so the next run asks for all of it. A date with no
report at all (the off-season, the All-Star break) gets no file.

    python python/wnba_stats_04_injury_report.py                          # the last 7 full days
    python python/wnba_stats_04_injury_report.py 2026-05-07:2026-05-31
    python python/wnba_stats_04_injury_report.py --check 2026-05-07:2026-10-31   # size it only

Env: ``INJ_RATE_DELAY`` seconds between requests (default 0.1); the store root follows the
repo's ``resolve_store()``.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import sys
import tarfile
import time
from collections.abc import Callable
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wnba_stats_raw_scrape._capture_runtime import resolve_store  # noqa: E402

LOOKBACK_DAYS = 7
# The longest silence inside the 2026 season was 16 days (the September World Cup break).
STALE_DAYS = 21


def _today_et() -> dt.date:
    return dt.datetime.now(ZoneInfo("America/New_York")).date()


def _dates(spec: str | None, today: dt.date) -> list[dt.date]:
    """The full days to save, oldest first: today is not over, so it is never one of them."""
    if spec:
        lo, _, hi = spec.partition(":")
        a, b = dt.date.fromisoformat(lo), dt.date.fromisoformat(hi or lo)
        if b < a:
            raise SystemExit(f"{spec}: the range ends before it starts")
    else:
        a, b = today - dt.timedelta(days=LOOKBACK_DAYS), today
    b = min(b, today - dt.timedelta(days=1))
    return [a + dt.timedelta(days=i) for i in range((b - a).days + 1)]


def paths(day: dt.date, store: Path) -> tuple[Path, Path]:
    """The date's JSON and PDF archive. The PDFs sit beside ``json/``, not in it: every reader of
    the store expects JSON there."""
    rel = Path("injury_report") / str(day.year) / day.isoformat()
    return store / f"{rel}.json", store.parent / "pdf" / f"{rel}.tar.xz"


def _write_atomic(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(body)
    os.replace(tmp, path)


def _rows(df) -> list[dict]:
    return [
        {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()}
        for r in df.iter_rows(named=True)
    ]


def _content(rows: list[dict]) -> list[dict]:
    """Rows minus the per-slot timestamp, so a reprinted report compares equal."""
    return [{k: v for k, v in r.items() if k != "report_datetime"} for r in rows]


def _tar_xz(pdfs: list[tuple[str, bytes]]) -> bytes:
    """The PDFs as one .tar.xz: they share their fonts, so a day's 11 take about the room of 3.
    No clock or user goes in, so the same PDFs always give the same bytes."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz", preset=9, format=tarfile.USTAR_FORMAT) as tar:
        for name, body in pdfs:
            info = tarfile.TarInfo(name)
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    return buf.getvalue()


def capture_date(
    day: dt.date,
    store: Path,
    *,
    fetch: Callable[[dt.datetime], object],
    fetch_pdf: Callable[[str], bytes],
    delay: float,
) -> dict[str, int]:
    """Ask for every slot of a finished ``day`` and save it; returns counts."""
    from sportsdataverse.errors import NoDataError
    from sportsdataverse.wnba import (
        parse_wnba_injury_report,
        wnba_injury_report_slots,
        wnba_injury_report_url,
    )

    json_path, pdf_path = paths(day, store)
    counts = {"asked": 0, "published": 0, "kept": 0}
    if json_path.exists() and pdf_path.exists():
        return counts
    doc: dict = {"date": day.isoformat(), "probed": [], "published": [], "slots": []}
    pdfs: list[tuple[str, bytes]] = []
    for slot in wnba_injury_report_slots(day):
        key, url = slot.isoformat(timespec="minutes"), wnba_injury_report_url(slot)
        counts["asked"] += 1
        doc["probed"].append(key)
        try:
            rows = _rows(fetch(slot))
        except NoDataError:
            # only S3's "no such file"; a block or an outage raises and saves nothing
            time.sleep(delay)
            continue
        counts["published"] += 1
        doc["published"].append(key)
        if not doc["slots"] or _content(rows) != _content(doc["slots"][-1]["rows"]):
            body = fetch_pdf(url)
            if _rows(parse_wnba_injury_report(body)) != rows:
                raise RuntimeError(f"{url}: the PDF to keep does not read as the rows to keep")
            pdfs.append((url.rsplit("/", 1)[-1], body))
            doc["slots"].append({"report_time": key, "url": url, "rows": rows})
            counts["kept"] += 1
        time.sleep(delay)
    if doc["slots"]:
        # the JSON last: it is what marks the date as saved
        _write_atomic(pdf_path, _tar_xz(pdfs))
        _write_atomic(json_path, json.dumps(doc, separators=(",", ":")).encode())
    return counts


def stale(store: Path, today: dt.date) -> str | None:
    """Why the archive looks stuck, or None. In June to September three silent weeks mean the
    league moved the files: a moved archive answers "no such file" exactly like a quiet day."""
    if not 6 <= today.month <= 9:
        return None
    saved = sorted(p.stem for p in (store / "injury_report").glob("*/*.json"))
    if saved and (today - dt.date.fromisoformat(saved[-1])).days <= STALE_DAYS:
        return None
    return f"no injury report saved since {saved[-1] if saved else 'ever'}: has the URL changed?"


def _fetch_pdf(url: str) -> bytes:
    from sportsdataverse.dl_utils import download

    resp = download(url)  # retries, then hands back its last answer whatever the status
    if resp.status_code != 200 or not resp.content.startswith(b"%PDF"):
        raise RuntimeError(f"{url} answered HTTP {resp.status_code} without a PDF")
    return resp.content


def main(argv: list[str]) -> int:
    from sportsdataverse.wnba import wnba_injury_report, wnba_injury_report_slots

    store = Path(resolve_store())
    delay = float(os.environ.get("INJ_RATE_DELAY", "0.1"))
    today = _today_et()
    args = [a for a in argv[1:] if a != "--check"]
    days = _dates(args[0] if args else None, today)
    if "--check" in argv:
        todo = [d for d in days if not all(p.exists() for p in paths(d, store))]
        slots = sum(len(wnba_injury_report_slots(d)) for d in todo)
        print(f"[check] {len(days)} dates, {len(todo)} not saved, {slots} slots to ask")
        return 0
    failed: list[str] = []
    total = {"asked": 0, "published": 0, "kept": 0}
    for day in days:
        stamp = time.strftime("%H:%M:%S")
        try:
            got = capture_date(
                day,
                store,
                fetch=lambda s: wnba_injury_report(report_time=s),
                fetch_pdf=_fetch_pdf,
                delay=delay,
            )
        except Exception as exc:  # one bad date must not cost the others; the exit code says so
            failed.append(day.isoformat())
            print(f"[{stamp}] {day} FAILED, nothing saved: {type(exc).__name__}: {exc}", flush=True)
            if len(failed) == 3:
                print("three dates failed: stopping", flush=True)
                break
            continue
        for k in total:
            total[k] += got[k]
        if got["asked"]:
            print(f"[{stamp}] {day} {got}", flush=True)
    print(f"done {len(days)} dates {total} failed={failed}", flush=True)
    problem = stale(store, today)
    if problem:
        print(f"::error::{problem}", flush=True)
    return 1 if failed or problem else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

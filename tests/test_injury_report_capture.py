"""Offline tests of the injury-report stage (python/wnba_stats_04_injury_report.py).

The reports are four real PDFs (tests/fixtures/injury_report); only the network is replaced.
"""

from __future__ import annotations

import datetime as dt
import json
import tarfile
from pathlib import Path

import pytest
import wnba_stats_04_injury_report as inj
from sportsdataverse.errors import AssetFetchError, NoDataError
from sportsdataverse.wnba import parse_wnba_injury_report, wnba_injury_report_url

DAY = dt.date(2026, 6, 24)
FIXTURES = Path(__file__).parent / "fixtures" / "injury_report"
PDFS = {
    dt.datetime.strptime(p.stem, "%Y-%m-%d_%H%M"): p.read_bytes()
    for p in sorted(FIXTURES.glob("*.pdf"))
}
BY_URL = {wnba_injury_report_url(slot): body for slot, body in PDFS.items()}


def _capture(store: Path, fetch=None, fetch_pdf=BY_URL.__getitem__) -> tuple[dict, list]:
    calls: list = []

    def published(slot: dt.datetime):
        calls.append(slot)
        if slot not in PDFS:
            raise NoDataError(str(slot))
        return parse_wnba_injury_report(PDFS[slot])

    counts = inj.capture_date(DAY, store, fetch=fetch or published, fetch_pdf=fetch_pdf, delay=0)
    return counts, calls


def _files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file()]


def test_a_day_is_saved_with_its_changed_reports_and_their_pdfs(tmp_path: Path) -> None:
    store = tmp_path / "json"
    counts, _ = _capture(store)
    assert counts == {"asked": 96, "published": 4, "kept": 3}
    json_path, pdf_path = inj.paths(DAY, store)
    assert json_path == store / "injury_report" / "2026" / "2026-06-24.json"
    assert pdf_path == tmp_path / "pdf" / "injury_report" / "2026" / "2026-06-24.tar.xz"
    doc = json.loads(json_path.read_text())
    assert len(doc["probed"]) == 96
    assert [t[-5:] for t in doc["published"]] == ["11:00", "11:15", "11:30", "11:45"]
    assert [s["report_time"][-5:] for s in doc["slots"]] == ["11:00", "11:15", "11:45"]
    with tarfile.open(pdf_path) as tar:
        saved = {m.name: tar.extractfile(m).read() for m in tar.getmembers()}
    # each kept slot's rows come back out of the PDF saved for it
    assert list(saved) == [s["url"].rsplit("/", 1)[-1] for s in doc["slots"]]
    for slot in doc["slots"]:
        body = saved[slot["url"].rsplit("/", 1)[-1]]
        assert body == BY_URL[slot["url"]]
        assert inj._rows(parse_wnba_injury_report(body)) == slot["rows"] and slot["rows"]


def test_a_saved_day_is_never_asked_again(tmp_path: Path) -> None:
    _capture(tmp_path / "json")
    before = {p: p.stat().st_mtime_ns for p in _files(tmp_path)}
    counts, calls = _capture(tmp_path / "json")
    assert counts["asked"] == 0 and not calls
    assert {p: p.stat().st_mtime_ns for p in _files(tmp_path)} == before


def test_a_day_missing_its_pdfs_is_saved_again(tmp_path: Path) -> None:
    _capture(tmp_path / "json")
    _, pdf_path = inj.paths(DAY, tmp_path / "json")
    first = pdf_path.read_bytes()
    pdf_path.unlink()
    assert _capture(tmp_path / "json")[0]["kept"] == 3
    assert pdf_path.read_bytes() == first  # the same PDFs give the same bytes


def test_a_day_without_reports_gets_no_file(tmp_path: Path) -> None:
    def nothing(slot: dt.datetime):
        raise NoDataError(str(slot))

    counts, _ = _capture(tmp_path / "json", fetch=nothing)
    assert counts == {"asked": 96, "published": 0, "kept": 0} and not _files(tmp_path)


def test_a_failed_request_saves_nothing_for_its_day(tmp_path: Path) -> None:
    """A block is not "no report": half a day on disk would never be completed."""

    def blocked_at_half_past(slot: dt.datetime):
        if slot.time() == dt.time(11, 30):
            raise AssetFetchError("HTTP 403 from the CDN")
        if slot not in PDFS:
            raise NoDataError(str(slot))
        return parse_wnba_injury_report(PDFS[slot])

    with pytest.raises(AssetFetchError):
        _capture(tmp_path / "json", fetch=blocked_at_half_past)
    assert not _files(tmp_path)


def test_a_pdf_that_does_not_match_its_rows_is_refused(tmp_path: Path) -> None:
    other = PDFS[dt.datetime(2026, 6, 24, 11, 45)]
    with pytest.raises(RuntimeError, match="does not read as the rows"):
        _capture(tmp_path / "json", fetch_pdf=lambda url: other)
    assert not _files(tmp_path)


def test_only_finished_days_are_asked_for() -> None:
    today = dt.date(2026, 6, 24)
    assert inj._dates(None, today) == [dt.date(2026, 6, d) for d in range(17, 24)]
    assert inj._dates("2026-06-22:2026-06-30", today) == [
        dt.date(2026, 6, 22),
        dt.date(2026, 6, 23),
    ]
    assert inj._dates("2026-06-20", today) == [dt.date(2026, 6, 20)]
    with pytest.raises(SystemExit):
        inj._dates("2026-06-22:2026-06-20", today)


@pytest.mark.parametrize(
    ("today", "problem"),
    [
        (dt.date(2026, 7, 15), False),  # 21 days after the saved one
        (dt.date(2026, 7, 16), True),
        (dt.date(2026, 12, 22), False),  # off-season
        (dt.date(2027, 6, 1), True),  # a new season with nothing saved
    ],
)
def test_three_silent_weeks_in_season_are_an_error(
    tmp_path: Path, today: dt.date, problem: bool
) -> None:
    _capture(tmp_path / "json")
    assert bool(inj.stale(tmp_path / "json", today)) is problem


def test_one_failed_day_does_not_cost_the_others(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(inj, "resolve_store", lambda: str(tmp_path / "json"))
    monkeypatch.setattr(inj, "_today_et", lambda: dt.date(2026, 6, 27))
    asked: list[dt.date] = []

    def capture(day, store, **_):
        asked.append(day)
        if day == DAY:
            raise AssetFetchError("HTTP 503")
        return {"asked": 96, "published": 0, "kept": 0}

    monkeypatch.setattr(inj, "capture_date", capture)
    assert inj.main(["x", "2026-06-23:2026-06-25"]) == 1
    assert [d.day for d in asked] == [23, 24, 25]

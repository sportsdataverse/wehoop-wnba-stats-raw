"""WNBA binding for the shared per-period window math.

The arithmetic lives in :mod:`sportsdataverse.scrape.stats.periods` (sdv-py
#327), which is league- and era-parameterized. This module binds the WNBA
league id so callers keep the one-league signatures: ``period_start_range(
period, season)``, ``regulation_shape(season)``, ``season_of(game_id)``.

The era rules the engine applies for ``"10"``: two 20-minute halves through
2005, four 10-minute quarters from 2006, 5-minute overtime throughout.
Regulation totals 2400s in BOTH eras, so only the period boundaries reveal a
mix-up -- do not substitute the NBA helper here.
"""

import json
from functools import partial
from pathlib import Path

from sportsdataverse.scrape.stats.periods import (  # noqa: F401
    _REGULATION_ERAS,
    MAX_PERIODS,
    OT_PERIOD_SECONDS,
    QUARTER_BOX_RANGE_TYPE,
    WINDOW_WIDTH_TENTHS,
    periods_in_game,
)
from sportsdataverse.scrape.stats.periods import period_elapsed_seconds as _period_elapsed_seconds
from sportsdataverse.scrape.stats.periods import period_start_range as _period_start_range
from sportsdataverse.scrape.stats.periods import regulation_shape as _regulation_shape
from sportsdataverse.scrape.stats.periods import season_of as _season_of
from sportsdataverse.scrape.stats.periods import window_is_corrected as _window_is_corrected

#: This repo's league. The engine keys every era rule off it.
LEAGUE_ID = "10"

#: First season of the four-10-minute-quarters era. DERIVED from the engine's
#: era table rather than restated, so the two cannot drift.
QUARTERS_FROM_SEASON = _REGULATION_ERAS[LEAGUE_ID][0][0]

period_start_range = partial(_period_start_range, league_id=LEAGUE_ID)
period_elapsed_seconds = partial(_period_elapsed_seconds, league_id=LEAGUE_ID)
regulation_shape = partial(_regulation_shape, league_id=LEAGUE_ID)
season_of = partial(_season_of, league_id=LEAGUE_ID)


def periods_to_capture(periods: int, season: int) -> int:
    """How many of a game's ``periods`` to ask for: regulation only from 2006 on.

    A quarter's opening window lists exactly the five on court (96 of 96 lineups
    checked against gamerotation, 2026-12-24). An overtime window also lists
    players from the end of the fourth quarter (6 of 8), so it is left out.
    """
    return min(periods, regulation_shape(season)[0]) if season >= QUARTERS_FROM_SEASON else periods


def needs_capture(path: Path, season: int) -> bool:
    """True without a file, or with one from before the windows were right.

    The two-halves era has no window for the second half's opening tick, so its
    old files stay as they are.
    """
    if not path.exists():
        return True
    if season < QUARTERS_FROM_SEASON:
        return False
    try:
        game = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return True
    return not game or not all(_window_is_corrected(p, LEAGUE_ID) for p in game.values())

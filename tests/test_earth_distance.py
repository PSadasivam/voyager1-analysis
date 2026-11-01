"""Earth-relative range in the shared position model, checked against JPL Horizons."""

import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from voyager1_position_model import (  # noqa: E402
    LIGHT_DAY_AU,
    ONE_LIGHT_DAY_UTC,
    earth_range_au,
    voyager1_distance_au,
    voyager1_earth_distance_au,
)

# JPL Horizons (Voyager_1_ST+refit2022_m, geocentric, retrieved 2026-11-01): date, r (Sun), delta (Earth), AU.
HORIZONS = [
    ("2026-11-01", 172.2096130164, 172.845826198563),
    ("2027-01-15", 172.9408134327, 173.581144195773),
    ("2027-04-30", 173.9645361061, 173.315321899061),
    ("2027-09-12", 175.2805380950, 175.309043199733),
]


@pytest.mark.parametrize("date, r, delta", HORIZONS)
def test_earth_offset_matches_horizons(date, r, delta):
    when = dt.datetime.fromisoformat(date).replace(tzinfo=dt.timezone.utc)
    assert earth_range_au(r, when) == pytest.approx(delta, abs=0.02)


def test_light_day_matches_nasa_definition():
    assert LIGHT_DAY_AU * 149_597_870.7 == pytest.approx(25_902_068_356, rel=1e-8)


def test_model_puts_milestone_within_a_light_hour_of_nasa_date():
    gap_au = voyager1_earth_distance_au(ONE_LIGHT_DAY_UTC.date()) - LIGHT_DAY_AU
    assert abs(gap_au) < LIGHT_DAY_AU / 24


def test_earth_range_differs_from_heliocentric_by_at_most_about_one_au():
    for month in range(1, 13):
        day = dt.date(2027, month, 1)
        assert abs(voyager1_earth_distance_au(day) - voyager1_distance_au(day)) < 1.05

"""
voyager1_position_model.py
--------------------------
Single source of truth for Voyager 1's synthetic heliocentric position.

Per ADR-002 in `deep_space_portal/docs/facts-dynamic-ticket.md`: every page in
the portal that quotes a Voyager 1 distance must route through this module so
`/facts`, `/trajectory`, and analytical scripts can never disagree.

Validation cadence (annual reconciliation against JPL Horizons) updates the
constants in this file — and only this file.

References
----------
- Heliopause crossing: 2012-08-25 at ~121 AU (NASA/JPL announcement).
- Post-heliopause heliocentric outbound rate: ~3.6 AU/yr.
- 1 AU = 149_597_870.7 km (IAU 2012).
- Speed of light in vacuum: light traverses 1 AU in ~499.004784 s.
"""

from __future__ import annotations

import datetime as _dt
import math as _math

# ---------------------------------------------------------------------------
# Physical / unit constants
# ---------------------------------------------------------------------------
AU_KM: float = 149_597_870.7
KM_MILES: float = 0.621371
LIGHT_SECONDS_PER_AU: float = 499.004784

# ---------------------------------------------------------------------------
# Voyager 1 mission constants
# ---------------------------------------------------------------------------
VOYAGER1_LAUNCH: _dt.date = _dt.date(1977, 9, 5)

# Anchor point: heliopause crossing (well-known mission milestone, NASA-confirmed).
# Distances after this anchor are extrapolated linearly at RATE_AU_PER_YR.
HELIOPAUSE_DATE: _dt.date = _dt.date(2012, 8, 25)
HELIOPAUSE_AU: float = 121.0
RATE_AU_PER_YR: float = 3.6

# Pointing direction (J2000): roughly toward the constellation Ophiuchus.
# Used by trajectory visualizations; not needed for scalar distance.
DIRECTION_RA_HOURS: float = 17.22
DIRECTION_DEC_DEGREES: float = 12.08


def voyager1_distance_au(today: _dt.date | None = None) -> float:
    """Synthetic heliocentric distance of Voyager 1, in AU.

    Linear extrapolation from the heliopause crossing anchor. Pure arithmetic,
    no I/O. See module docstring and ADR-002 for rationale.
    """
    if today is None:
        today = _dt.datetime.now(_dt.timezone.utc).date()
    years_since_anchor = (today - HELIOPAUSE_DATE).days / 365.25
    if years_since_anchor < 0:
        # Date before heliopause crossing — caller almost certainly wants the
        # anchor value rather than a negative extrapolation.
        return HELIOPAUSE_AU
    return HELIOPAUSE_AU + years_since_anchor * RATE_AU_PER_YR


# One light-day (NASA): 25,902,068,356 km.
LIGHT_DAY_AU: float = 86_400 / LIGHT_SECONDS_PER_AU

# NASA: Voyager 1 is one light-day from Earth on Nov 18, 2026, at 5:16:07 a.m. EST.
ONE_LIGHT_DAY_UTC: _dt.datetime = _dt.datetime(2026, 11, 18, 10, 16, 7, tzinfo=_dt.timezone.utc)


def _earth_heliocentric_equatorial_au(when: _dt.datetime) -> tuple[float, float, float]:
    """Earth's position from the Sun (J2000 equatorial, AU), to about 0.01 deg.

    Low-precision solar coordinates from the Astronomical Almanac, negated.
    """
    j2000 = _dt.datetime(2000, 1, 1, 12, tzinfo=_dt.timezone.utc)
    n = (when - j2000).total_seconds() / 86_400
    g = _math.radians((357.528 + 0.9856003 * n) % 360)
    lam = _math.radians((280.460 + 0.9856474 * n) % 360 + 1.915 * _math.sin(g) + 0.020 * _math.sin(2 * g))
    r = 1.00014 - 0.01671 * _math.cos(g) - 0.00014 * _math.cos(2 * g)
    eps = _math.radians(23.439 - 0.0000004 * n)
    return (-r * _math.cos(lam), -r * _math.cos(eps) * _math.sin(lam), -r * _math.sin(eps) * _math.sin(lam))


def earth_range_au(heliocentric_au: float, when: _dt.datetime) -> float:
    """Distance from Earth to a point at `heliocentric_au` along Voyager 1's direction."""
    ra = _math.radians(DIRECTION_RA_HOURS * 15.0)
    dec = _math.radians(DIRECTION_DEC_DEGREES)
    v = (heliocentric_au * _math.cos(dec) * _math.cos(ra),
         heliocentric_au * _math.cos(dec) * _math.sin(ra),
         heliocentric_au * _math.sin(dec))
    e = _earth_heliocentric_equatorial_au(when)
    return _math.dist(v, e)


def voyager1_earth_distance_au(today: _dt.date | None = None) -> float:
    """Synthetic Earth-to-Voyager 1 distance in AU (what radio signals actually cross)."""
    if today is None:
        today = _dt.datetime.now(_dt.timezone.utc).date()
    midnight = _dt.datetime(today.year, today.month, today.day, tzinfo=_dt.timezone.utc)
    return earth_range_au(voyager1_distance_au(today), midnight)

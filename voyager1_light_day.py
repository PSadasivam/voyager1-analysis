"""
voyager1_light_day.py
---------------------
How far Voyager 1 is from Earth in light-time, around its one light-day milestone.

Fetches daily JPL Horizons ephemerides (Earth-centered), caches them as CSV, and
plots one-way light-time from Earth alongside the Sun-centered distance in the
same units. Reports when each crosses one light-day and how close Earth's
orbit brings the light-time back toward 24 hours afterwards.

Example:
    python voyager1_light_day.py --out ../deep_space_portal/Images/voyager1_light_day.png
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

import requests

from voyager1_position_model import LIGHT_DAY_AU, LIGHT_SECONDS_PER_AU, ONE_LIGHT_DAY_UTC

HERE = Path(__file__).resolve().parent
CACHE = HERE / "data" / "voyager1_horizons_2026_2028.csv"
HORIZONS_API = "https://ssd.jpl.nasa.gov/api/horizons.api"
START, STOP = "2026-01-01", "2028-01-01"
LIGHT_DAY_MIN = 1440.0


def fetch_horizons() -> list[dict]:
    params = {
        "format": "text", "COMMAND": "'-31'", "OBJ_DATA": "'NO'", "MAKE_EPHEM": "'YES'",
        "EPHEM_TYPE": "'OBSERVER'", "CENTER": "'500@399'", "START_TIME": f"'{START}'",
        "STOP_TIME": f"'{STOP}'", "STEP_SIZE": "'1d'", "QUANTITIES": "'19,20,21'", "CSV_FORMAT": "'YES'",
    }
    text = requests.get(HORIZONS_API, params=params, timeout=60).text
    body = text.split("$$SOE", 1)[1].split("$$EOE", 1)[0]
    rows = []
    for line in body.strip().splitlines():
        cells = [c.strip() for c in line.split(",")]
        # Columns: date, (solar/lunar flags), r, rdot, delta, deldot, 1-way LT (minutes)
        nums = [c for c in cells[1:] if c and c.replace(".", "", 1).replace("-", "", 1).isdigit()]
        r, _, delta, _, lt = (float(x) for x in nums[:5])
        date = dt.datetime.strptime(cells[0], "%Y-%b-%d %H:%M").date()
        rows.append({"date": date.isoformat(), "r_au": r, "delta_au": delta, "light_time_min": lt})
    return rows


def load(refresh: bool) -> list[dict]:
    if refresh or not CACHE.exists():
        rows = fetch_horizons()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        with CACHE.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    with CACHE.open(encoding="utf-8") as f:
        return [{"date": r["date"], **{k: float(v) for k, v in r.items() if k != "date"}} for r in csv.DictReader(f)]


def first_crossing(dates, values, level):
    for i in range(1, len(values)):
        if values[i - 1] < level <= values[i]:
            frac = (level - values[i - 1]) / (values[i] - values[i - 1])
            return dates[i - 1] + dt.timedelta(days=frac)
    return None


def summarize(rows: list[dict]) -> dict:
    dates = [dt.datetime.fromisoformat(r["date"]).replace(tzinfo=dt.timezone.utc) for r in rows]
    earth = [r["light_time_min"] for r in rows]
    sun = [r["r_au"] * LIGHT_SECONDS_PER_AU / 60 for r in rows]
    crossed = first_crossing(dates, earth, LIGHT_DAY_MIN)
    after = [(d, v) for d, v in zip(dates, earth) if crossed and d > crossed + dt.timedelta(days=30)]
    low_date, low = min(after, key=lambda p: p[1])
    return {
        "source": "JPL Horizons, target -31 (Voyager 1), observer 500@399 (geocentre), daily",
        "light_day_au": LIGHT_DAY_AU,
        "nasa_milestone_utc": ONE_LIGHT_DAY_UTC.isoformat(),
        "earth_light_time_crosses_one_day": crossed.isoformat(timespec="minutes") if crossed else None,
        "sun_distance_crosses_one_light_day": first_crossing(dates, sun, LIGHT_DAY_MIN).isoformat(timespec="minutes"),
        "post_crossing_minimum": {"date": low_date.date().isoformat(), "light_time_min": round(low, 2),
                                  "margin_min": round(low - LIGHT_DAY_MIN, 2)},
    }


def plot(rows: list[dict], summary: dict, out: Path, dpi: int) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    dates = [dt.date.fromisoformat(r["date"]) for r in rows]
    earth_h = [r["light_time_min"] / 60 for r in rows]
    sun_h = [r["r_au"] * LIGHT_SECONDS_PER_AU / 3600 for r in rows]
    nasa = ONE_LIGHT_DAY_UTC.date()
    low = summary["post_crossing_minimum"]
    low_date = dt.date.fromisoformat(low["date"])

    fig, ax = plt.subplots(figsize=(10, 4.8), dpi=dpi)
    ax.plot(dates, earth_h, color="#2563eb", lw=2.2, label="Signal time from Earth (what the radio actually crosses)")
    ax.plot(dates, sun_h, color="#888", lw=1.4, ls="--", label="Distance from the Sun, in light-hours")
    ax.axhline(24, color="#c0392b", lw=1.2)
    ax.text(dates[8], 24.012, "One light-day (24 hours)", color="#c0392b", fontsize=9, va="bottom")
    ax.axvline(nasa, color="#111", lw=0.8, ls=":")
    ax.annotate("NASA milestone\n18 Nov 2026, 10:16 UTC", xy=(nasa, 24), xytext=(-150, 34),
                textcoords="offset points", fontsize=9, arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.annotate(f"Closest return: {low['margin_min']:.1f} min above a light-day\n({low_date:%d %b %Y})",
                xy=(low_date, low["light_time_min"] / 60), xytext=(10, -48), textcoords="offset points",
                fontsize=9, arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.set_ylabel("Hours at the speed of light")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 4, 7, 10)))
    ax.grid(alpha=0.25)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="upper left", fontsize=9, frameon=False)
    fig.text(0.5, -0.03, "Data: NASA/JPL Horizons ephemeris for Voyager 1, one point per day. "
             "Plot: Prabhu's Deep Space Labs.", ha="center", fontsize=8.5, color="#555")
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, bbox_inches="tight", facecolor="white", dpi=dpi)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--refresh", action="store_true", help="re-download from Horizons")
    args = parser.parse_args()
    rows = load(args.refresh)
    summary = summarize(rows)
    plot(rows, summary, args.out, args.dpi)
    (CACHE.with_suffix(".summary.json")).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

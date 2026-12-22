"""Hawa - what the air in Indian cities actually measures, hour by hour.

Pulls hourly PM2.5 from the Open-Meteo air quality API (CAMS model output, no
key needed), reduces it to the numbers the page shows, and writes api/v1/air.json.
Run: python3 pipeline.py .
"""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

API = "https://air-quality-api.open-meteo.com/v1/air-quality"
WHO_24H = 15.0   # WHO 2021 guideline, 24-hour mean, PM2.5, ug/m3
WHO_ANNUAL = 5.0 # WHO 2021 guideline, annual mean, PM2.5, ug/m3
PAST_DAYS = 29   # 29 past days plus today gives a 30-day window
IST = timezone(timedelta(hours=5, minutes=30))

CITIES = [
    ("bengaluru", "Bengaluru", 12.9716, 77.5946),
    ("delhi", "Delhi", 28.6139, 77.2090),
    ("mumbai", "Mumbai", 19.0760, 72.8777),
    ("kolkata", "Kolkata", 22.5726, 88.3639),
    ("chennai", "Chennai", 13.0827, 80.2707),
    ("hyderabad", "Hyderabad", 17.3850, 78.4867),
    ("pune", "Pune", 18.5204, 73.8567),
    ("ahmedabad", "Ahmedabad", 23.0225, 72.5714),
]


def fetch_city(city, past_days=PAST_DAYS, timeout=40):
    """One city's hourly series. Raises on a bad response so the run fails loudly."""
    slug, name, lat, lon = city
    query = urllib.parse.urlencode({
        "latitude": lat,
        "longitude": lon,
        "hourly": "pm2_5,pm10",
        "past_days": past_days,
        "forecast_days": 1,
        "timezone": "Asia/Kolkata",
    })
    with urllib.request.urlopen(f"{API}?{query}", timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not (payload.get("hourly") or {}).get("time"):
        raise ValueError(f"{name}: no hourly series in the response")
    return payload


def daily_means(times, values):
    """Mean PM2.5 per calendar day, ignoring missing hours.

    Days with no reading at all are dropped rather than shown as zero.
    """
    buckets = {}
    for stamp, value in zip(times, values):
        if value is None:
            continue
        buckets.setdefault(stamp[:10], []).append(float(value))
    return [
        {"date": day, "mean": round(sum(vals) / len(vals), 1), "hours": len(vals)}
        for day, vals in sorted(buckets.items())
    ]


def count_above(values, threshold):
    """Hours whose reading is strictly above the threshold. Missing hours never count."""
    return sum(1 for value in values if value is not None and float(value) > threshold)


def share_above(values, threshold):
    """Percent of known hours above the threshold, or None when nothing is known."""
    known = [value for value in values if value is not None]
    if not known:
        return None
    return round(100.0 * count_above(values, threshold) / len(known), 1)


def hour_profile(times, values):
    """Average by hour of the local day, across every day in the window."""
    total = [0.0] * 24
    seen = [0] * 24
    for stamp, value in zip(times, values):
        if value is None:
            continue
        hour = int(stamp[11:13])
        total[hour] += float(value)
        seen[hour] += 1
    return [round(total[h] / seen[h], 1) if seen[h] else None for h in range(24)]


def latest_reading(times, values, not_after=None):
    """The newest hour that has already happened and has a number.

    The API also returns forecast hours for the rest of today. Those are not
    measurements, so anything later than ``not_after`` (an ISO local timestamp)
    is skipped.
    """
    for stamp, value in reversed(list(zip(times, values))):
        if value is None:
            continue
        if not_after is not None and stamp > not_after:
            continue
        return {"time": stamp, "value": round(float(value), 1)}
    return None


def city_summary(city, payload, now=None):
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    pm25 = hourly.get("pm2_5") or []
    pm10 = hourly.get("pm10") or []

    now = now or datetime.now(IST)
    stamp = now.strftime("%Y-%m-%dT%H:%M")
    daily = daily_means(times, pm25)
    profile = hour_profile(times, pm25)
    latest = latest_reading(times, pm25, not_after=stamp)
    known = [(hour, value) for hour, value in enumerate(profile) if value is not None]

    return {
        "slug": city[0],
        "name": city[1],
        "lat": city[2],
        "lon": city[3],
        "latest": latest,
        "multiple_of_who": round(latest["value"] / WHO_24H, 1) if latest else None,
        "daily": daily,
        "days": len(daily),
        "days_above": sum(1 for day in daily if day["mean"] > WHO_24H),
        "mean_30d": round(sum(day["mean"] for day in daily) / len(daily), 1) if daily else None,
        "worst_day": max(daily, key=lambda day: day["mean"]) if daily else None,
        "hours_above": count_above(pm25, WHO_24H),
        "hours_known": sum(1 for value in pm25 if value is not None),
        "share_above": share_above(pm25, WHO_24H),
        "hour_profile": profile,
        "worst_hour": {"hour": max(known, key=lambda pair: pair[1])[0],
                       "mean": max(known, key=lambda pair: pair[1])[1]} if known else None,
        "best_hour": {"hour": min(known, key=lambda pair: pair[1])[0],
                      "mean": min(known, key=lambda pair: pair[1])[1]} if known else None,
        "pm10_latest": latest_reading(times, pm10, not_after=stamp),
    }


def build(summaries, now=None):
    """The JSON the page reads. Cities with no reading are left out of the ranking."""
    now = now or datetime.now(IST)
    ranked = [city for city in summaries if city.get("latest")]
    ranked.sort(key=lambda city: city["latest"]["value"], reverse=True)
    for position, city in enumerate(ranked, start=1):
        city["rank"] = position
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "generated_date": now.strftime("%Y-%m-%d"),
        "source": "Open-Meteo air quality API (CAMS global atmospheric composition, hourly)",
        "source_url": "https://open-meteo.com/en/docs/air-quality-api",
        "licence": "Open-Meteo data is CC BY 4.0; CAMS/ECMWF attribution required",
        "units": "ug/m3",
        "who_24h": WHO_24H,
        "who_annual": WHO_ANNUAL,
        "window_days": PAST_DAYS + 1,
        "cities": ranked,
    }


def main(argv):
    target = argv[1] if len(argv) > 1 else "."
    summaries = []
    for city in CITIES:
        try:
            payload = fetch_city(city)
        except Exception as error:  # one dead city should not sink the run
            print(f"skip {city[1]}: {error}", file=sys.stderr)
            continue
        summaries.append(city_summary(city, payload))
        print(f"{city[1]}: {summaries[-1]['latest']['value'] if summaries[-1]['latest'] else 'no data'} ug/m3")
    if not summaries:
        raise SystemExit("no city returned data")
    model = build(summaries)
    out_dir = os.path.join(target, "api", "v1")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "air.json"), "w", encoding="utf-8") as handle:
        json.dump(model, handle, ensure_ascii=False, indent=1)
    print(f"wrote {out_dir}/air.json with {len(model['cities'])} cities")


if __name__ == "__main__":
    main(sys.argv)

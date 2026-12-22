# Hawa

What the air in eight Indian cities actually measures, hour by hour. Hawa pulls
the last 30 days of hourly PM2.5, compares each city against the World Health
Organization's 24-hour guideline, and shows when in the day the air is worst.

Live: https://sandeep-136.github.io/hawa/

## How it works

```
Open-Meteo air quality API ──► pipeline.py ──► api/v1/air.json ──► app.js (static)
        (hourly, no key)        (daily, GitHub Actions)
```

A scheduled GitHub Action runs the pipeline once a day and commits the JSON it
writes. The page is static: it reads that file and draws the charts itself, so
there is no server to keep alive and nothing to pay for.

## What it computes

For each city, from the hourly series:

- **the latest hour** that has already happened and has a reading, and how many
  times the guideline that is (the API also returns forecast hours for the rest
  of today, which are skipped);
- **daily means** over the 30-day window, and how many days went above 15 µg/m³;
- **the share of hours** above the guideline, counted against hours that
  actually have a reading, never against missing ones;
- **an hour-of-day profile** (the mean for each of the 24 hours across the whole
  window), which is what makes "worst around 8 am" a claim rather than a guess;
- **a ranking** of the cities by their latest reading.

Cities are ranked by the newest hour, so the ranking moves during the day. Days
with no readings at all are dropped rather than drawn as zero.

## The numbers, and what they do not mean

The values come from the Open-Meteo air quality API, which serves CAMS global
atmospheric composition model output interpolated to a grid cell over each city.
They are **model values, not a sensor on your street**: a monitor beside a busy
road can read higher than the cell average, and a park can read lower.

The threshold used throughout is the WHO 2021 guideline for a 24-hour mean of
PM2.5, **15 µg/m³** (the annual guideline, 5 µg/m³, is stricter). That is not the
Indian CPCB air quality index, which uses its own bands and categories, and
nothing here is medical advice.

Open-Meteo data is published under CC BY 4.0 and carries a CAMS/ECMWF
attribution requirement; the page states the source and the pull date, and the
JSON carries both.

## Tests

```
python3 -m unittest test_pipeline -v
```

17 tests, no network: daily aggregation with missing hours, strict threshold
counting, the share-of-known-hours rule, the hour-of-day profile across days, the
latest-reading search (including skipping the forecast hours the API returns for
the rest of today), the per-city summary, and the ranking (including a city with
no reading being left out).

## Run it locally

```
python3 pipeline.py .          # about 8 seconds, writes api/v1/air.json
python3 -m http.server 8080    # open http://localhost:8080
```

A project by Sandeep Sagar

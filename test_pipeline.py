"""Tests for the Hawa pipeline. No network: every payload here is hand-made."""
import unittest

import pipeline as P


def payload(times, pm25, pm10=None):
    return {"hourly": {"time": times, "pm2_5": pm25, "pm10": pm10 or [None] * len(times)}}


class DailyMeans(unittest.TestCase):
    def test_averages_each_day_and_keeps_hour_counts(self):
        times = ["2026-12-01T00:00", "2026-12-01T01:00", "2026-12-02T00:00"]
        values = [10.0, 20.0, 30.0]
        self.assertEqual(
            P.daily_means(times, values),
            [{"date": "2026-12-01", "mean": 15.0, "hours": 2},
             {"date": "2026-12-02", "mean": 30.0, "hours": 1}],
        )

    def test_missing_hours_are_ignored_not_counted_as_zero(self):
        times = ["2026-12-01T00:00", "2026-12-01T01:00"]
        self.assertEqual(P.daily_means(times, [12.0, None])[0]["mean"], 12.0)

    def test_a_day_with_no_readings_is_dropped(self):
        times = ["2026-12-01T00:00", "2026-12-02T00:00"]
        self.assertEqual([day["date"] for day in P.daily_means(times, [8.0, None])],
                         ["2026-12-01"])


class HourProfile(unittest.TestCase):
    def test_averages_the_same_hour_across_days(self):
        times = ["2026-12-01T08:00", "2026-12-02T08:00", "2026-12-01T09:00"]
        profile = P.hour_profile(times, [10.0, 20.0, 30.0])
        self.assertEqual(profile[8], 15.0)
        self.assertEqual(profile[9], 30.0)
        self.assertIsNone(profile[10])

    def test_hours_without_readings_stay_none(self):
        self.assertEqual(P.hour_profile(["2026-12-01T05:00"], [None]).count(None), 24)


class LatestReading(unittest.TestCase):
    def test_takes_the_newest_hour_that_has_a_number(self):
        times = ["2026-12-01T00:00", "2026-12-01T01:00", "2026-12-01T02:00"]
        self.assertEqual(P.latest_reading(times, [10.0, 22.5, None]),
                         {"time": "2026-12-01T01:00", "value": 22.5})

    def test_none_when_the_series_is_empty_of_numbers(self):
        self.assertIsNone(P.latest_reading(["2026-12-01T00:00"], [None]))

    def test_forecast_hours_later_than_now_are_skipped(self):
        times = ["2026-12-01T09:00", "2026-12-01T10:00", "2026-12-01T23:00"]
        self.assertEqual(P.latest_reading(times, [11.0, 19.0, 30.0], not_after="2026-12-01T10:30"),
                         {"time": "2026-12-01T10:00", "value": 19.0})


class CitySummary(unittest.TestCase):
    def setUp(self):
        self.times = [f"2026-12-{day:02d}T{hour:02d}:00" for day in (1, 2) for hour in (0, 8, 20)]
        self.values = [10.0, 20.0, 40.0, 5.0, 30.0, 60.0]
        self.summary = P.city_summary(("pune", "Pune", 18.5, 73.8), payload(self.times, self.values))

    def test_the_guideline_multiple_is_taken_on_the_30_day_mean(self):
        # the latest hour is 60, but the guideline is a 24-hour mean, so the
        # comparison uses the mean of the daily means: 27.5 ug/m3
        self.assertEqual(self.summary["latest"]["value"], 60.0)
        self.assertEqual(self.summary["mean_30d"], 27.5)
        self.assertEqual(self.summary["times_guideline_30d"], 1.8)

    def test_no_hours_above_statistic_is_published(self):
        self.assertNotIn("hours_above", self.summary)
        self.assertNotIn("share_above", self.summary)
        self.assertNotIn("multiple_of_who", self.summary)

    def test_days_above_counts_daily_means_over_the_guideline(self):
        # day 1 mean 23.3, day 2 mean 31.7: both above 15
        self.assertEqual(self.summary["days_above"], 2)
        self.assertEqual(self.summary["days"], 2)

    def test_worst_and_best_hour_come_from_the_profile(self):
        self.assertEqual(self.summary["worst_hour"], {"hour": 20, "mean": 50.0})
        self.assertEqual(self.summary["best_hour"], {"hour": 0, "mean": 7.5})


class Build(unittest.TestCase):
    def _summary(self, slug, mean_30d):
        return {"slug": slug, "name": slug.title(), "mean_30d": mean_30d,
                "latest": {"time": "2026-12-02T10:00", "value": 1.0}}

    def test_cities_are_ranked_by_the_30_day_mean(self):
        model = P.build([self._summary("a", 10.0), self._summary("b", 90.0), self._summary("c", 40.0)])
        self.assertEqual([city["slug"] for city in model["cities"]], ["b", "c", "a"])
        self.assertEqual([city["rank"] for city in model["cities"]], [1, 2, 3])

    def test_a_city_without_a_daily_mean_is_left_out_of_the_ranking(self):
        model = P.build([self._summary("a", 10.0), {"slug": "z", "name": "Z", "mean_30d": None, "latest": None}])
        self.assertEqual([city["slug"] for city in model["cities"]], ["a"])

    def test_the_model_carries_its_source_and_thresholds(self):
        model = P.build([self._summary("a", 10.0)])
        self.assertEqual(model["who_24h"], 15.0)
        self.assertIn("Open-Meteo", model["source"])
        self.assertIn("generated_at", model)


if __name__ == "__main__":
    unittest.main()

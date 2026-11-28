"""Tests for hour-aware correction, safer promotion, wake-up, and local-server protection."""

from datetime import datetime, timedelta
import json
from math import cos, pi, sin
from pathlib import Path
import random
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import desktop_app
from chatbot.engine import WeatherChatbot
from chatbot.memory import ConversationMemory
from chatbot.service import WeatherChatService
from weather.data_collector import WeatherDataCollector, WeatherDataStore
from weather.learning import ScheduledWeatherLearner, match_temperature_pairs
from weather.predictor import (
    apply_temperature_bias,
    correct_daily_rows,
    correct_hourly_rows,
    load_temperature_model,
    nearby_temperature_model,
    temperature_model_path,
)
from weather.trainer import BiasCorrectionTrainer

KEY = "31.2018,29.9158"


def diurnal_pairs(days=21, seed=1):
    """Forecast too warm in the afternoon and too cold at night, plus small noise."""
    rng = random.Random(seed)
    start = datetime(2025, 1, 1)
    pairs = []
    for hour_index in range(days * 24):
        moment = start + timedelta(hours=hour_index)
        actual = 20 + 5 * sin(2 * pi * (moment.hour - 9) / 24)
        error = 2.0 * cos(2 * pi * (moment.hour - 15) / 24) + rng.uniform(-0.2, 0.2)
        pairs.append(
            {
                "location_key": KEY,
                "valid_time": moment.isoformat(),
                "chronology_time": moment.isoformat(),
                "actual": actual,
                "predicted": actual + error,
            }
        )
    return pairs


class HourAwareTrainingTests(unittest.TestCase):
    def test_hourly_correction_beats_a_constant_bias_when_error_depends_on_hour(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            hourly = BiasCorrectionTrainer(a, minimum_distinct_days=7).train_and_promote(
                diurnal_pairs(), location_key=KEY
            )
            scalar = BiasCorrectionTrainer(
                b, minimum_distinct_days=7, minimum_days_for_hourly=999
            ).train_and_promote(diurnal_pairs(), location_key=KEY)
        self.assertTrue(hourly["promoted"])
        self.assertIsNotNone(hourly["model"]["hourly_bias"])
        self.assertIn("hour-of-day", hourly["model"]["method"])
        # A day-night error averages out, so a constant bias cannot help and is refused.
        self.assertFalse(scalar["promoted"])
        self.assertLess(hourly["candidate"]["mae"], scalar["candidate"]["mae"] / 2)

    def test_one_day_of_data_is_not_enough_to_promote(self):
        pairs = diurnal_pairs(days=1)
        for _ in range(2):  # 72 hourly pairs, still a single weather day's worth
            pairs += diurnal_pairs(days=1)
        with tempfile.TemporaryDirectory() as folder:
            result = BiasCorrectionTrainer(folder, minimum_distinct_days=7).train_and_promote(
                pairs, location_key=KEY
            )
        self.assertFalse(result["promoted"])
        self.assertEqual(result["reason"], "insufficient distinct days")

    def test_candidate_that_fails_on_the_newest_period_is_rejected(self):
        start = datetime(2025, 1, 1)
        pairs = []
        for index in range(50):
            moment = start + timedelta(days=index)
            drift = 2.0 if index < 40 else -2.0  # the regime flips in the last 20%
            pairs.append(
                {
                    "location_key": KEY,
                    "valid_time": moment.isoformat(),
                    "chronology_time": moment.isoformat(),
                    "actual": 10.0,
                    "predicted": 10.0 + drift,
                }
            )
        with tempfile.TemporaryDirectory() as folder:
            result = BiasCorrectionTrainer(folder).train_and_promote(pairs, location_key=KEY)
        self.assertFalse(result["promoted"])
        self.assertIn("held-out", result["reason"])


class ApplyCorrectionTests(unittest.TestCase):
    def setUp(self):
        hourly = [0.0] * 24
        for hour in (3, 4, 5, 6, 7):
            hourly[hour] = -1.0
        for hour in (12, 13, 14, 15, 16):
            hourly[hour] = 3.0
        self.model = {
            "variable": "temperature",
            "bias": 1.0,
            "hourly_bias": hourly,
            "model_version": "v-hourly",
        }

    def test_daily_extremes_use_night_and_afternoon_bias(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            path.write_text(json.dumps(self.model), encoding="utf-8")
            summary = {"kind": "provider forecast", "temperature_min": 10, "temperature_max": 30}
            corrected = apply_temperature_bias(summary, path)
        self.assertEqual(corrected["temperature_min"], 11)
        self.assertEqual(corrected["temperature_max"], 27)
        self.assertEqual(corrected["model_version"], "v-hourly")

    def test_hourly_rows_use_their_own_hour(self):
        rows = [
            {"time": "2025-01-01T05:00", "temperature_2m": 10.0},
            {"time": "2025-01-01T14:00", "temperature_2m": 30.0},
            {"time": "2025-01-01T20:00", "temperature_2m": None},
        ]
        corrected = correct_hourly_rows(rows, self.model)
        self.assertEqual([r["temperature_2m"] for r in corrected], [11.0, 27.0, None])
        self.assertEqual(rows[0]["temperature_2m"], 10.0)  # input is not mutated

    def test_daily_rows_are_corrected_and_malformed_hourly_bias_is_rejected(self):
        corrected = correct_daily_rows(
            [{"temperature_2m_min": 10, "temperature_2m_max": 30}], self.model
        )
        self.assertEqual(corrected[0]["temperature_2m_min"], 11)
        self.assertEqual(corrected[0]["temperature_2m_max"], 27)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text(json.dumps({**self.model, "hourly_bias": [1, 2]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_temperature_model(path)

    def test_damaged_active_model_is_restored_from_latest_valid_checkpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "temperature_bias_city.json"
            backup = Path(folder) / "temperature_bias_city.20250101T000000Z.backup.json"
            model = {
                "variable": "temperature",
                "bias": 1.5,
                "model_version": "saved-model",
            }
            backup.write_text(json.dumps(model), encoding="utf-8")
            path.write_text("{damaged", encoding="utf-8")

            with self.assertLogs("weather.predictor", level="WARNING"):
                recovered = load_temperature_model(path)

            self.assertEqual(recovered, model)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), model)
            self.assertTrue(backup.exists())

    def test_nearby_validated_model_is_used_only_within_regional_radius(self):
        cairo = {"name": "Cairo", "latitude": 30.0444, "longitude": 31.2357}
        alexandria = {"name": "Alexandria", "latitude": 31.20176, "longitude": 29.91582}
        with tempfile.TemporaryDirectory() as folder:
            for location, bias in ((cairo, 2.0), (alexandria, 4.0)):
                path = temperature_model_path(folder, location)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    json.dumps(
                        {
                            "variable": "temperature",
                            "bias": bias,
                            "model_version": location["name"],
                        }
                    ),
                    encoding="utf-8",
                )

            model = nearby_temperature_model(
                folder,
                {"name": "Giza", "latitude": 29.9870, "longitude": 31.2118},
                [cairo, alexandria],
            )
            too_far = nearby_temperature_model(
                folder,
                {"name": "Dakhla", "latitude": 25.4897, "longitude": 29.0000},
                [cairo, alexandria],
            )

        self.assertEqual(model["training_location"], "Cairo")
        self.assertAlmostEqual(model["bias"], 2.0)
        self.assertLessEqual(model["training_distance_km"], 50)
        self.assertIsNone(too_far)


class LearningPlumbingTests(unittest.TestCase):
    def test_nearly_identical_coordinates_still_match(self):
        forecast = {
            "location": {"name": "A", "latitude": 31.20176, "longitude": 29.91582},
            "retrieved_at": "2025-01-01T00:00:00+00:00",
            "hourly": {"time": ["2025-01-01T01:00"], "temperature_2m": [10]},
        }
        archive = {
            "location": {"latitude": 31.2018, "longitude": 29.9158},
            "hourly": {"time": ["2025-01-01T01:00"], "temperature_2m": [8]},
        }
        pairs = match_temperature_pairs([forecast], [archive])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["location_key"], KEY)

    def _learner(self, folder, collector):
        class Pipeline:
            def evaluate_available(self):
                return {"matched_pairs": 0, "evaluated_pairs": 0}

        return ScheduledWeatherLearner(folder, collector=collector, pipeline=Pipeline())

    def test_days_with_only_missing_archive_values_are_requested_again(self):
        location = {"name": "T", "latitude": 1.0, "longitude": 2.0}
        for temperature, expected_calls in ((None, 1), (12.0, 0)):
            with self.subTest(temperature=temperature), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "forecasts").mkdir()
                (root / "historical").mkdir()
                hourly = {"time": ["2024-01-01T00:00"]}
                (root / "forecasts" / "forecasts.jsonl").write_text(
                    json.dumps({"location": location, "hourly": hourly, "utc_offset_seconds": 0}) + "\n",
                    encoding="utf-8",
                )
                (root / "historical" / "historical.jsonl").write_text(
                    json.dumps(
                        {"location": location, "hourly": {**hourly, "temperature_2m": [temperature]}}
                    )
                    + "\n",
                    encoding="utf-8",
                )
                collector = Mock()
                count, errors = self._learner(folder, collector)._collect_completed_archives()
                self.assertEqual(collector.collect_historical_at.call_count, expected_calls)
                self.assertEqual(errors, [])

    def test_empty_archive_days_are_not_persisted(self):
        client = Mock()
        client.historical.return_value = {
            "hourly": {"time": ["2024-01-01T00:00"], "temperature_2m": [None]},
        }
        with tempfile.TemporaryDirectory() as folder:
            collector = WeatherDataCollector(client=client, store=WeatherDataStore(folder))
            collector.collect_historical_at(
                {"name": "T", "latitude": 1.0, "longitude": 2.0}, "2024-01-01", "2024-01-01"
            )
            self.assertFalse((Path(folder) / "historical").exists())

    def test_request_run_starts_a_cycle_without_waiting_for_the_schedule(self):
        class Store:
            def registered_locations(self):
                return []

        class Collector:
            store = Store()

        runs = []

        class Pipeline:
            def evaluate_available(self):
                runs.append(time.monotonic())
                return {"matched_pairs": 0, "evaluated_pairs": 0}

        with tempfile.TemporaryDirectory() as folder:
            learner = ScheduledWeatherLearner(
                folder, collector=Collector(), pipeline=Pipeline(), interval_seconds=3600
            )
            learner.start()
            self._wait(lambda: len(runs) >= 1)
            learner.request_run()
            self._wait(lambda: len(runs) >= 2)
            learner.stop()
        self.assertGreaterEqual(len(runs), 2)

    @staticmethod
    def _wait(condition, seconds=3.0):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not condition():
            time.sleep(0.01)


class ServerProtectionAndDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.woken = threading.Event()
        woken = self.woken

        class Learner:
            def read_status(self):
                return {"state": "running"}

            def run_once(self):
                return {}

            def stop(self, timeout=5.0):
                return None

            def request_run(self):
                woken.set()

        location = {"name": "Cairo", "latitude": 30.0, "longitude": 31.0}
        payload = {
            "current": {"temperature_2m": 22, "time": "2025-01-01T10:00"},
            "daily": {
                "time": ["2025-01-01", "2025-01-02"],
                "temperature_2m_min": [10, 11],
                "temperature_2m_max": [25, 26],
                "precipitation_probability_max": [75, 50],
            },
            "hourly": {
                "time": [f"2025-01-01T{hour:02}:00" for hour in range(30)],
                "temperature_2m": [24] * 30,
            },
            "source": "Mock provider",
            "retrieved_at": "2025-01-01T00:00:00+00:00",
        }
        model_path = self.root / "model.json"
        model_path.write_text(
            json.dumps({"variable": "temperature", "bias": 2, "model_version": "t1"}),
            encoding="utf-8",
        )
        collector = MagicMock()
        collector.collect_forecast.return_value = (location, payload)
        collector.store.registered_locations.side_effect = [[], [location], [location]]
        rain_model = {
            "model_version": "rain1",
            "calibrated_probability": [
                0.02, 0.08, 0.15, 0.25, 0.35,
                0.45, 0.55, 0.65, 0.75, 0.9,
            ],
        }
        patches = [
            patch("desktop_app.WeatherDataCollector", return_value=collector),
            patch("desktop_app.temperature_model_path", return_value=model_path),
            patch("desktop_app.nearby_precipitation_model", return_value=rain_model),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        service = WeatherChatService(
            WeatherChatbot(collector=Mock()), ConversationMemory(self.root / "m.sqlite3")
        )
        self.server = desktop_app.create_server(service, Learner())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temporary.cleanup()

    def test_dashboard_forecast_uses_the_promoted_model_and_wakes_the_learner(self):
        with urlopen(self.base + "/api/weather?location=Cairo&days=16", timeout=3) as response:
            result = json.loads(response.read())
        self.assertEqual(result["model_version"], "t1")
        self.assertEqual(result["daily"][1]["temperature_2m_max"], 24)
        self.assertEqual(result["daily"][1]["temperature_2m_min"], 9)
        self.assertEqual(result["daily"][1]["provider_temperature_2m_max"], 26)
        self.assertEqual(result["daily"][1]["provider_temperature_2m_min"], 11)
        self.assertEqual(result["daily"][0]["precipitation_probability_max"], 65)
        self.assertEqual(result["daily"][0]["provider_precipitation_probability_max"], 75)
        self.assertEqual(result["precipitation_model_version"], "rain1")
        self.assertEqual(result["hourly"][0]["temperature_2m"], 22)
        self.assertEqual(result["hourly"][0]["provider_temperature_2m"], 24)
        self.assertEqual(len(result["hourly"]), 30)
        self.assertEqual(result["current"]["temperature_2m"], 22)  # current is never corrected
        self.assertTrue(self.woken.wait(timeout=1))

    def test_requests_from_other_hostnames_or_origins_are_refused(self):
        request = Request(self.base + "/api/chat/state", headers={"Host": "evil.example"})
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=3)
        self.assertEqual(raised.exception.code, 403)
        raised.exception.close()

        post = Request(
            self.base + "/api/quit",
            data=b"{}",
            headers={"Origin": "http://evil.example", "Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(post, timeout=3)
        self.assertEqual(raised.exception.code, 403)
        raised.exception.close()
        with urlopen(self.base + "/api/health", timeout=3) as response:  # server still up
            self.assertTrue(json.loads(response.read())["ok"])


if __name__ == "__main__":
    unittest.main()

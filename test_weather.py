"""Provider validation, storage, feature, evaluation, and learning tests."""

import json
from datetime import datetime, timedelta
from pathlib import Path
import ssl
import tempfile
import unittest
from urllib.error import URLError
from unittest.mock import patch

from weather.api import OpenMeteoClient, WeatherAPIError
from weather.data_collector import WeatherDataStore
from weather.evaluator import precipitation_metrics, regression_metrics
from weather.features import add_time_features
from weather.learning import (
    ScheduledWeatherLearner,
    WeatherLearningPipeline,
    match_daily_precipitation_pairs,
    match_precipitation_pairs,
    match_temperature_pairs,
)
from weather.preprocessing import chronological_split, hourly_rows
from weather.predictor import (
    apply_precipitation_calibration,
    apply_temperature_bias,
    calibrate_precipitation_probability,
    load_precipitation_model,
    summarize,
    temperature_model_path,
)
from weather.trainer import BiasCorrectionTrainer, PrecipitationCalibrationTrainer


class APIValidationTests(unittest.TestCase):
    def test_geocoding_validates_result_coordinates(self):
        client = OpenMeteoClient()
        with patch.object(
            client,
            "_get_json",
            return_value={"results": [{"name": "Cairo", "latitude": 30.0, "longitude": 31.0}]},
        ):
            place = client.geocode("القاهرة")
        self.assertEqual(place["name"], "Cairo")
        self.assertEqual(place["latitude"], 30.0)

    def test_geocoding_rejects_missing_result(self):
        client = OpenMeteoClient()
        with patch.object(client, "_get_json", return_value={"results": []}):
            with self.assertRaises(WeatherAPIError):
                client.geocode("Nowhere")

    def test_forecast_requires_provider_sections(self):
        client = OpenMeteoClient()
        with patch.object(client, "_get_json", return_value={"current": {}, "hourly": {}}):
            with self.assertRaisesRegex(WeatherAPIError, "daily"):
                client.forecast(30, 31)

    def test_forecast_accepts_validated_payload_and_adds_provenance(self):
        client = OpenMeteoClient()
        payload = {
            "current": {"time": "2025-01-01T10:00", "temperature_2m": 10},
            "hourly": {"time": ["2025-01-01T10:00"], "temperature_2m": [10]},
            "daily": {"time": ["2025-01-01"], "temperature_2m_min": [5]},
        }
        with patch.object(client, "_get_json", return_value=payload):
            result = client.forecast(30, 31)
        self.assertEqual(result["record_type"], "provider_forecast")
        self.assertEqual(result["source"], "Open-Meteo Forecast API")
        self.assertTrue(result["retrieved_at"])

    def test_forecast_rejects_non_numeric_provider_values(self):
        client = OpenMeteoClient()
        payload = {
            "current": {"time": "2025-01-01T10:00", "temperature_2m": 10},
            "hourly": {"time": ["2025-01-01T10:00"], "temperature_2m": ["warm"]},
            "daily": {"time": ["2025-01-01"]},
        }
        with patch.object(client, "_get_json", return_value=payload):
            with self.assertRaisesRegex(WeatherAPIError, "non-numeric"):
                client.forecast(30, 31)

    def test_coordinates_are_checked_before_request(self):
        client = OpenMeteoClient()
        with self.assertRaises(ValueError):
            client.forecast(91, 0)

    def test_historical_forecast_is_validated_and_tagged(self):
        client = OpenMeteoClient()
        payload = {
            "hourly": {
                "time": ["2025-01-01T00:00"],
                "temperature_2m": [12],
                "precipitation_probability": [30],
            }
        }
        with patch.object(client, "_get_json", return_value=payload):
            result = client.historical_forecast(31, 29, "2025-01-01", "2025-01-01")
        self.assertEqual(result["record_type"], "historical_provider_forecast")
        self.assertEqual(result["source"], "Open-Meteo Historical Forecast API")
        self.assertTrue(result["retrieved_at"])

    def test_verified_curl_fallback_is_limited_to_tls_verification_failures(self):
        client = OpenMeteoClient()
        cert_error = URLError(ssl.SSLCertVerificationError("untrusted issuer"))
        with patch("weather.api.urlopen", side_effect=cert_error), patch.object(
            client, "_get_with_system_tls", return_value=b'{"ok": true}'
        ) as fallback:
            self.assertEqual(client._get_json("https://example.test", {}), {"ok": True})
        fallback.assert_called_once()

        with patch("weather.api.urlopen", side_effect=URLError("offline")), patch.object(
            client, "_get_with_system_tls"
        ) as fallback:
            with self.assertRaises(WeatherAPIError):
                client._get_json("https://example.test", {})
        fallback.assert_not_called()

    def test_system_curl_keeps_certificate_verification_enabled(self):
        client = OpenMeteoClient()
        completed = type(
            "Completed", (), {"returncode": 0, "stdout": b"{}", "stderr": b""}
        )()
        with patch("weather.api.Path.is_file", return_value=True), patch(
            "weather.api.subprocess.run", return_value=completed
        ) as run:
            result = client._get_with_system_tls(
                "https://example.test", URLError(ssl.SSLCertVerificationError("test"))
            )
        self.assertEqual(result, b"{}")
        args = run.call_args.args[0]
        self.assertIn("--proto", args)
        self.assertNotIn("--insecure", args)
        self.assertNotIn("-k", args)


class DataAndFeaturesTests(unittest.TestCase):
    def test_store_separates_and_deduplicates_forecasts_and_conditions(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = WeatherDataStore(temporary)
            location = {"name": "Cairo", "latitude": 30, "longitude": 31}
            payload = {
                "retrieved_at": "2025-01-01T10:00:00+00:00",
                "current": {"temperature_2m": 20},
                "hourly": {"time": ["2025-01-01T10:00"], "temperature_2m": [21]},
            }
            self.assertTrue(store.save_forecast(payload, location))
            self.assertFalse(store.save_forecast(payload, location))
            self.assertTrue(
                store.save_observation(
                    {
                        "record_type": "provider_current_conditions",
                        "retrieved_at": "2025-01-01T10:00:00+00:00",
                        "current": {"temperature_2m": 20},
                    },
                    location,
                )
            )
            forecast_file = Path(temporary) / "forecasts" / "forecasts.jsonl"
            observations_file = Path(temporary) / "observations" / "observations.jsonl"
            forecast_record = json.loads(forecast_file.read_text(encoding="utf-8").splitlines()[0])
            self.assertNotIn("current", forecast_record)
            self.assertTrue(observations_file.exists())

    def test_historical_forecasts_have_a_separate_deduplicated_store(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = WeatherDataStore(temporary)
            location = {"name": "Alexandria", "latitude": 31.20176, "longitude": 29.91582}
            payload = {
                "record_type": "historical_provider_forecast",
                "hourly": {"time": ["2025-01-01T00:00"], "temperature_2m": [15]},
            }
            self.assertTrue(store.save_historical_forecast(payload, location))
            self.assertFalse(store.save_historical_forecast(payload, location))
            archive = Path(temporary) / "historical_forecasts" / "historical_forecasts.jsonl"
            self.assertTrue(archive.exists())
            self.assertFalse((Path(temporary) / "historical" / "historical.jsonl").exists())

    def test_user_claims_remain_unverified_candidates(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = WeatherDataStore(temporary)
            candidate_id = store.add_unverified_candidate("It rained in Cairo")
            entries = json.loads((Path(temporary) / "pending.json").read_text(encoding="utf-8"))
            self.assertEqual(entries[0]["id"], candidate_id)
            self.assertEqual(entries[0]["status"], "unverified")

    def test_registered_locations_are_deduplicated(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = WeatherDataStore(temporary)
            location = {"name": "Cairo", "latitude": 30, "longitude": 31}
            store.register_location(location)
            store.register_location({**location, "name": "Al Qahirah"})
            locations = store.registered_locations()
            self.assertEqual(len(locations), 1)
            self.assertEqual(locations[0]["name"], "Al Qahirah")

    def test_hourly_validation_and_feature_processing(self):
        payload = {
            "hourly": {
                "time": ["2025-01-01T00:00", "2025-01-01T01:00"],
                "temperature_2m": [10, 11],
                "wind_speed_10m": [2, None],
            }
        }
        rows = hourly_rows(payload)
        self.assertEqual(rows[1]["temperature_2m"], 11)
        self.assertIsNone(rows[1]["wind_speed_10m"])
        features = add_time_features(rows[0])
        self.assertIn("hour_sin", features)
        self.assertEqual(len(chronological_split(rows)[0]), 1)

    def test_hourly_rejects_misaligned_series(self):
        with self.assertRaisesRegex(ValueError, "length"):
            hourly_rows({"hourly": {"time": ["2025-01-01T00:00"], "temperature_2m": []}})


class EvaluationAndLearningTests(unittest.TestCase):
    def test_regression_and_precipitation_metrics(self):
        self.assertEqual(regression_metrics([1, 3], [2, 2])["mae"], 1.0)
        scores = precipitation_metrics([0, 1, 1], [0.1, 0.8, 0.4])
        self.assertAlmostEqual(scores["brier_score"], (0.01 + 0.04 + 0.36) / 3)
        self.assertAlmostEqual(scores["precision"], 1.0)

    def test_precipitation_calibration_promotes_only_a_validated_brier_gain(self):
        location_key = "30.0000,31.0000"
        probabilities = [0.1, 0.3, 0.5, 0.7, 0.9]
        event_counts = [1, 2, 4, 8, 14]
        pairs = []
        start = datetime(2024, 1, 1)
        for day_index in range(500):
            bucket = day_index % len(probabilities)
            cycle = day_index // len(probabilities)
            pairs.append(
                {
                    "location_key": location_key,
                    "valid_time": (start + timedelta(days=day_index)).date().isoformat(),
                    "chronology_time": (start + timedelta(days=day_index)).isoformat(),
                    "actual": float(cycle % 20 < event_counts[bucket]),
                    "probability": probabilities[bucket],
                }
            )
        with tempfile.TemporaryDirectory() as temporary:
            trainer = PrecipitationCalibrationTrainer(temporary)
            result = trainer.train_and_promote(pairs, location_key)
            model_path = Path(temporary) / "precipitation_probability_30p0000_31p0000.json"
            model = load_precipitation_model(model_path)

        self.assertTrue(result["promoted"])
        self.assertLess(
            result["candidate"]["brier_score"],
            result["baseline"]["brier_score"],
        )
        self.assertEqual(len(model["calibrated_probability"]), 10)
        self.assertEqual(model["variable"], "precipitation_probability")

    def test_damaged_precipitation_model_recovers_from_checkpoint(self):
        model = {
            "model_version": "rain-v1",
            "variable": "precipitation_probability",
            "calibrated_probability": [index / 10 for index in range(10)],
        }
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "precipitation_probability_city.json"
            backup = Path(temporary) / (
                "precipitation_probability_city.20250101T000000Z.backup.json"
            )
            path.write_text("{damaged", encoding="utf-8")
            backup.write_text(json.dumps(model), encoding="utf-8")

            recovered = load_precipitation_model(path)

            self.assertEqual(recovered, model)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), model)
            self.assertTrue(backup.exists())

    def test_matching_requires_exact_location_and_valid_time(self):
        forecast = {
            "location": {"name": "Test", "latitude": 1.0, "longitude": 2.0},
            "retrieved_at": "2025-01-01T00:00:00+00:00",
            "hourly": {"time": ["2025-01-01T01:00"], "temperature_2m": [10]},
        }
        archive = {
            "location": {"latitude": 1.0, "longitude": 2.0},
            "hourly": {"time": ["2025-01-01T01:00"], "temperature_2m": [8]},
        }
        self.assertEqual(match_temperature_pairs([forecast], [archive])[0]["actual"], 8)
        archive["location"]["latitude"] = 3.0
        self.assertEqual(match_temperature_pairs([forecast], [archive]), [])

    def test_precipitation_match_converts_provider_percent_to_probability(self):
        forecast = {
            "location": {"name": "Test", "latitude": 1.0, "longitude": 2.0},
            "retrieved_at": "2025-01-01T00:00:00+00:00",
            "hourly": {
                "time": ["2025-01-01T01:00"],
                "precipitation_probability": [75],
            },
        }
        archive = {
            "location": {"latitude": 1.0, "longitude": 2.0},
            "hourly": {"time": ["2025-01-01T01:00"], "precipitation": [1.2]},
        }
        pair = match_precipitation_pairs([forecast], [archive])[0]
        self.assertEqual(pair["actual"], 1.2)
        self.assertEqual(pair["probability"], 0.75)

    def test_promoted_rain_calibration_corrects_forecast_probability(self):
        model = {
            "model_version": "rain-v1",
            "variable": "precipitation_probability",
            "calibrated_probability": [0.02, 0.08, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.9],
        }
        summary = {
            "kind": "provider forecast",
            "precipitation_probability": 75,
        }
        corrected = apply_precipitation_calibration(summary, model)
        self.assertEqual(corrected["precipitation_probability"], 65)
        self.assertEqual(corrected["provider_precipitation_probability"], 75)
        self.assertEqual(corrected["precipitation_model_version"], "rain-v1")
        self.assertEqual(summary["precipitation_probability"], 75)
        self.assertEqual(calibrate_precipitation_probability(45, model), 35)

    def test_daily_rain_pairs_match_daily_max_chance_to_any_rain(self):
        location = {"name": "Test", "latitude": 1.0, "longitude": 2.0}
        times = [
            f"2025-01-{day:02d}T{hour:02d}:00"
            for day in (1, 2)
            for hour in range(24)
        ]
        probabilities = [30] * 24 + [20] * 24
        probabilities[2] = 75
        rainfall = [0] * 24 + [0] * 24
        rainfall[2] = 1.2
        forecast = {
            "location": location,
            "retrieved_at": "2025-01-01T00:00:00+00:00",
            "hourly": {
                "time": times,
                "precipitation_probability": probabilities,
            },
        }
        archive = {
            "location": location,
            "hourly": {"time": times, "precipitation": rainfall},
        }
        pairs = match_daily_precipitation_pairs([forecast], [archive])
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs[0]["variable"], "precipitation_daily")
        self.assertEqual(pairs[0]["probability"], 0.75)
        self.assertEqual(pairs[0]["actual"], 1.0)
        self.assertEqual(pairs[1]["actual"], 0.0)

    def test_learning_pipeline_does_not_evaluate_the_same_pair_twice(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary)
            (data_dir / "forecasts").mkdir()
            (data_dir / "historical").mkdir()
            location = {"name": "Test", "latitude": 1.0, "longitude": 2.0}
            forecast = {
                "location": location,
                "retrieved_at": "2025-01-01T00:00:00+00:00",
                "hourly": {
                    "time": ["2025-01-01T01:00"],
                    "temperature_2m": [10],
                    "precipitation_probability": [75],
                },
            }
            historical = {
                "location": location,
                "hourly": {
                    "time": ["2025-01-01T01:00"],
                    "temperature_2m": [8],
                    "precipitation": [1],
                },
            }
            (data_dir / "forecasts" / "forecasts.jsonl").write_text(
                json.dumps(forecast) + "\n", encoding="utf-8"
            )
            (data_dir / "historical" / "historical.jsonl").write_text(
                json.dumps(historical) + "\n", encoding="utf-8"
            )
            trainer = BiasCorrectionTrainer(data_dir / "models", minimum_samples=30)
            pipeline = WeatherLearningPipeline(data_dir, trainer)
            first = pipeline.evaluate_available()
            second = pipeline.evaluate_available()
            self.assertEqual(first["matched_pairs"], 2)
            self.assertEqual(second["matched_pairs"], 0)
            ledger = (data_dir / "evaluated_pairs.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(ledger), 2)

    def test_historical_archive_backfill_trains_a_location_specific_candidate(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary)
            location = {"name": "Alexandria", "latitude": 31.20176, "longitude": 29.91582}
            start = datetime(2025, 1, 1)
            times = [
                (start + timedelta(hours=hour)).isoformat() for hour in range(60)
            ]
            forecast = {
                "location": location,
                "record_type": "historical_provider_forecast",
                "hourly": {
                    "time": times,
                    "temperature_2m": [float(day + 2) for day in range(60)],
                    "precipitation_probability": [20] * 60,
                },
            }
            archive = {
                "location": location,
                "record_type": "historical_observation",
                "hourly": {
                    "time": times,
                    "temperature_2m": [float(day) for day in range(60)],
                    "precipitation": [0] * 60,
                },
            }
            forecast_path = data_dir / "historical_forecasts" / "historical_forecasts.jsonl"
            archive_path = data_dir / "historical" / "historical.jsonl"
            forecast_path.parent.mkdir(parents=True)
            archive_path.parent.mkdir(parents=True)
            forecast_path.write_text(json.dumps(forecast) + "\n", encoding="utf-8")
            archive_path.write_text(json.dumps(archive) + "\n", encoding="utf-8")
            trainer = BiasCorrectionTrainer(data_dir / "models", minimum_samples=30)
            result = WeatherLearningPipeline(data_dir, trainer).evaluate_available()
            local_model = temperature_model_path(data_dir / "models", location)
            self.assertTrue(result["training"][0]["promoted"])
            self.assertTrue(local_model.exists())
            model = json.loads(local_model.read_text(encoding="utf-8"))
            self.assertEqual(model["location_key"], "31.2018,29.9158")
            self.assertEqual(model["bias"], 2.0)
            self.assertFalse(temperature_model_path(
                data_dir / "models", {"latitude": 30, "longitude": 31}
            ).exists())

    def test_scheduled_learner_backfills_a_location_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            location = {"name": "Alexandria", "latitude": 31.20176, "longitude": 29.91582}

            class FakeStore:
                def registered_locations(self):
                    return [location]

            class FakeCollector:
                store = FakeStore()

                def __init__(self):
                    self.forecast_locations = []
                    self.historical_forecasts = []
                    self.historical_observations = []

                def collect_forecast_at(self, place, days):
                    self.forecast_locations.append((place, days))

                def collect_historical_forecast_at(self, place, start, end):
                    self.historical_forecasts.append((place, start, end))
                    return place, {"hourly": {"time": ["2025-01-01T00:00"]}}

                def collect_historical_at(self, place, start, end):
                    self.historical_observations.append((place, start, end))
                    return place, {}

            class FakePipeline:
                def evaluate_available(self):
                    return {"matched_pairs": 0, "evaluated_pairs": 0}

            collector = FakeCollector()
            learner = ScheduledWeatherLearner(
                temporary,
                collector=collector,
                pipeline=FakePipeline(),
            )
            status = learner.run_once()
            self.assertEqual(collector.forecast_locations, [(location, 7)])
            self.assertEqual(len(collector.historical_forecasts), 1)
            self.assertEqual(len(collector.historical_observations), 1)
            self.assertEqual(status["historical_bootstraps"], 1)
            learner.run_once()
            self.assertEqual(len(collector.historical_forecasts), 1)
            self.assertEqual(status["monitored_locations"], 1)
            self.assertTrue((Path(temporary) / "learning_status.json").exists())

    def test_promoted_bias_is_applied_only_to_provider_forecasts(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "model.json"
            path.write_text(
                json.dumps({"variable": "temperature", "bias": 2, "model_version": "v1"}),
                encoding="utf-8",
            )
            forecast = {"kind": "provider forecast", "temperature_min": 4, "temperature_max": 8}
            corrected = apply_temperature_bias(forecast, path)
            self.assertEqual(corrected["temperature_min"], 2)
            self.assertEqual(corrected["temperature_max"], 6)
            self.assertEqual(corrected["provider_temperature_min"], 4)
            self.assertEqual(corrected["provider_temperature_max"], 8)
            current = {"kind": "provider current conditions", "temperature": 4}
            self.assertEqual(apply_temperature_bias(current, path), current)

    def test_weekly_summary_aggregates_all_daily_values(self):
        payload = {
            "daily": {
                "time": [f"2025-01-0{day}" for day in range(1, 8)],
                "temperature_2m_min": [10, 9, 8, 7, 6, 5, 4],
                "temperature_2m_max": [20, 21, 22, 23, 24, 25, 26],
                "precipitation_probability_max": [0, 10, 20, 30, 40, 50, 60],
                "precipitation_sum": [0, 1, 0, 2, 0, 1, 3],
                "wind_speed_10m_max": [10, 11, 12, 13, 14, 15, 16],
                "weather_code": [0] * 7,
            },
            "source": "Mock provider",
            "retrieved_at": "2025-01-01T00:00:00+00:00",
        }
        summary = summarize(payload, "week")
        self.assertEqual(summary["temperature_min"], 4)
        self.assertEqual(summary["temperature_max"], 26)
        self.assertEqual(summary["precipitation_sum"], 7)
        self.assertEqual(summary["wind_speed_max"], 16)

    def test_bias_candidate_promotes_only_after_validation_gain(self):
        with tempfile.TemporaryDirectory() as temporary:
            trainer = BiasCorrectionTrainer(temporary, minimum_samples=30)
            pairs = [
                {
                    "issue_time": f"2025-01-{index + 1:02d}T00:00:00",
                    "actual": float(index),
                    "predicted": float(index + 2),
                }
                for index in range(30)
            ]
            result = trainer.train_and_promote(pairs)
            self.assertTrue(result["promoted"])
            model = json.loads((Path(temporary) / "temperature_bias.json").read_text(encoding="utf-8"))
            self.assertEqual(model["bias"], 2.0)

    def test_non_improving_candidate_does_not_replace_existing_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "temperature_bias.json"
            original = {"variable": "temperature", "bias": 0, "model_version": "existing"}
            model_path.write_text(json.dumps(original), encoding="utf-8")
            trainer = BiasCorrectionTrainer(temporary, minimum_samples=30)
            pairs = [
                {
                    "issue_time": f"2025-01-{index + 1:02d}T00:00:00",
                    "actual": float(index),
                    "predicted": float(index),
                }
                for index in range(30)
            ]
            result = trainer.train_and_promote(pairs)
            self.assertFalse(result["promoted"])
            self.assertEqual(json.loads(model_path.read_text(encoding="utf-8")), original)


if __name__ == "__main__":
    unittest.main()
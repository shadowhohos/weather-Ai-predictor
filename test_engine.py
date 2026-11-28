"""Tests for bilingual NLP, strict domain behavior, and chatbot responses."""

import unittest
from datetime import date, timedelta
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from chatbot.domain_guard import DomainGuard
from chatbot.engine import WeatherChatbot
from chatbot.nlp import detect_language, extract_locations, interpret
from weather.api import WeatherAPIError
from weather.predictor import temperature_model_path


class NLPTests(unittest.TestCase):
    def test_detects_arabic_and_english(self):
        self.assertEqual(detect_language("الطقس في القاهرة"), "ar")
        self.assertEqual(detect_language("Weather in Cairo"), "en")

    def test_extracts_english_and_arabic_locations(self):
        self.assertEqual(extract_locations("What is the temperature in London?"), ["London"])
        self.assertEqual(
            extract_locations("الطقس في الإسكندرية النهارده عامل إيه؟"),
            ["الإسكندرية"],
        )

    def test_extracts_two_comparison_locations(self):
        request = interpret("Compare the weather in Cairo and Alexandria")
        self.assertTrue(request.is_comparison)
        self.assertEqual(request.locations, ("Cairo", "Alexandria"))
        between = interpret("Compare weather between Cairo and Alexandria")
        self.assertEqual(between.locations, ("Cairo", "Alexandria"))
        arabic = interpret("قارن الطقس بين القاهرة والإسكندرية")
        self.assertEqual(arabic.locations, ("القاهرة", "الإسكندرية"))

    def test_understands_horizon_and_precipitation_intent(self):
        request = interpret("Will it rain tomorrow in Cairo?")
        self.assertEqual(request.horizon, "tomorrow")
        self.assertEqual(request.metric, "precipitation")
        self.assertEqual(request.locations, ("Cairo",))

    def test_understands_weekend_and_explicit_future_dates(self):
        weekend = interpret("Weather in Cairo this weekend")
        self.assertEqual(weekend.horizon, "period")
        self.assertEqual(weekend.locations, ("Cairo",))
        future = (date.today() + timedelta(days=5)).isoformat()
        request = interpret(f"Forecast for Cairo on {future}")
        self.assertEqual(request.horizon, "forecast_date")
        self.assertEqual(request.forecast_dates, (future, future))

    def test_extracts_historical_date_and_location(self):
        request = interpret("Historical weather in Cairo on 2025-01-01")
        self.assertEqual(request.horizon, "historical")
        self.assertEqual(request.history_dates, ("2025-01-01", "2025-01-01"))
        self.assertEqual(request.locations, ("Cairo",))


class DomainAndEngineTests(unittest.TestCase):
    def test_domain_guard_rejects_non_weather(self):
        guard = DomainGuard()
        self.assertFalse(guard.is_allowed("Tell me a joke"))
        self.assertTrue(guard.is_allowed("Will it rain tomorrow?"))
        self.assertTrue(guard.is_allowed("هل ستمطر غدا؟"))

    def test_unrelated_questions_do_not_call_weather_provider(self):
        collector = unittest.mock.Mock()
        answer = WeatherChatbot(collector=collector).respond("Who won the game?")
        self.assertIn("exclusively", answer)
        collector.collect_forecast.assert_not_called()

    def test_api_failure_is_explicit(self):
        collector = unittest.mock.Mock()
        collector.collect_forecast.side_effect = WeatherAPIError("offline")
        answer = WeatherChatbot(collector=collector).respond("Weather in Cairo?")
        self.assertIn("couldn't retrieve", answer)
        self.assertIn("offline", answer)

    def test_longer_forecast_request_uses_requested_days_and_summarizes_period(self):
        today = date.today()
        dates = [(today + timedelta(days=offset)).isoformat() for offset in range(10)]
        payload = {
            "current": {"temperature_2m": 20, "time": f"{dates[0]}T10:00"},
            "daily": {
                "time": dates,
                "temperature_2m_min": list(range(5, 15)),
                "temperature_2m_max": list(range(15, 25)),
                "precipitation_probability_max": [10] * 10,
                "precipitation_sum": [0] * 10,
                "wind_speed_10m_max": [5] * 10,
                "weather_code": [0] * 10,
            },
            "source": "Mock provider",
            "retrieved_at": f"{dates[0]}T10:00:00+00:00",
            "timezone": "UTC",
        }
        collector = unittest.mock.Mock()
        collector.collect_forecast.return_value = (
            {"name": "Cairo", "latitude": 30.0, "longitude": 31.0},
            payload,
        )

        answer = WeatherChatbot(collector=collector).respond(
            "Weather in Cairo for the next 10 days"
        )

        collector.collect_forecast.assert_called_once_with("Cairo", days=10)
        self.assertIn(f"{dates[0]} through {dates[-1]}", answer)
        self.assertIn("Temperature: 5 to 24", answer)

    def test_beyond_sixteen_days_gets_a_clear_limit_without_provider_lookup(self):
        collector = unittest.mock.Mock()
        answer = WeatherChatbot(collector=collector).respond(
            "Weather in Cairo for the next 30 days"
        )
        self.assertIn("up to 16 days", answer)
        collector.collect_forecast.assert_not_called()

    def test_historical_request_uses_archive_data(self):
        collector = unittest.mock.Mock()
        collector.collect_historical.return_value = (
            {"name": "Cairo"},
            {
                "hourly": {
                    "time": ["2025-01-01T00:00", "2025-01-01T01:00"],
                    "temperature_2m": [10, 12],
                    "relative_humidity_2m": [50, 60],
                    "precipitation": [0, 1],
                    "wind_speed_10m": [3, 5],
                },
                "source": "Mock archive",
                "retrieved_at": "2025-01-02T00:00:00+00:00",
            },
        )
        answer = WeatherChatbot(collector=collector).respond(
            "Historical weather in Cairo on 2025-01-01"
        )
        collector.collect_historical.assert_called_once_with("Cairo", "2025-01-01", "2025-01-01")
        self.assertIn("not station observations", answer)
        self.assertIn("10.0 to 12.0", answer)

    def test_forecast_answer_discloses_source_and_not_station_observation(self):
        payload = {
            "current": {
                "temperature_2m": 22,
                "relative_humidity_2m": 60,
                "precipitation": 0,
                "weather_code": 1,
                "wind_speed_10m": 12,
                "wind_direction_10m": 180,
                "time": "2025-01-01T10:00",
            },
            "hourly": {"time": ["2025-01-01T10:00"]},
            "daily": {"time": ["2025-01-01"]},
            "source": "Mock provider",
            "retrieved_at": "2025-01-01T10:00:00+00:00",
            "current_units": {},
            "timezone": "UTC",
        }
        collector = unittest.mock.Mock()
        collector.collect_forecast.return_value = (
            {"name": "Cairo", "latitude": 30.0, "longitude": 31.0},
            payload,
        )
        answer = WeatherChatbot(collector=collector).respond("Weather in Cairo?")
        self.assertIn("provider current conditions", answer.casefold())
        self.assertIn("not a station observation", answer)
        self.assertIn("Mock provider", answer)
        collector.collect_forecast.assert_called_once_with("Cairo", days=3)

    def test_promoted_local_model_corrects_future_temperature_answer(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        payload = {
            "current": {"temperature_2m": 22, "time": f"{tomorrow}T10:00"},
            "daily": {
                "time": [date.today().isoformat(), tomorrow],
                "temperature_2m_min": [15, 16],
                "temperature_2m_max": [25, 26],
            },
            "source": "Mock provider",
            "retrieved_at": f"{date.today().isoformat()}T00:00:00+00:00",
        }
        collector = unittest.mock.Mock()
        collector.collect_forecast.return_value = (
            {"name": "Cairo", "latitude": 30.0, "longitude": 31.0},
            payload,
        )
        with tempfile.TemporaryDirectory() as temporary:
            model_path = Path(temporary) / "model.json"
            model_path.write_text(
                json.dumps(
                    {
                        "variable": "temperature",
                        "bias": 2,
                        "model_version": "test-v1",
                    }
                ),
                encoding="utf-8",
            )
            with patch("chatbot.engine.temperature_model_path", return_value=model_path):
                answer = WeatherChatbot(collector=collector).respond(
                    "What will the temperature be tomorrow in Cairo?"
                )

        self.assertIn("Temperature: 14.0 to 24.0", answer)
        self.assertIn("Provider baseline: high 26 / low 16", answer)
        self.assertIn("WeatherMind-adjusted forecast: high 24.0 / low 14.0", answer)
        self.assertIn("local model test-v1", answer)

    def test_chat_uses_and_discloses_nearby_egyptian_city_model(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        cairo = {"name": "Cairo", "latitude": 30.0444, "longitude": 31.2357}
        giza = {"name": "Giza", "latitude": 29.9870, "longitude": 31.2118}
        payload = {
            "current": {"temperature_2m": 22, "time": f"{tomorrow}T10:00"},
            "daily": {
                "time": [date.today().isoformat(), tomorrow],
                "temperature_2m_min": [15, 16],
                "temperature_2m_max": [25, 26],
            },
            "source": "Mock provider",
            "retrieved_at": f"{date.today().isoformat()}T00:00:00+00:00",
        }
        collector = unittest.mock.Mock()
        collector.collect_forecast.return_value = (giza, payload)
        collector.store.registered_locations.return_value = [cairo]
        with tempfile.TemporaryDirectory() as temporary:
            path = temperature_model_path(temporary, cairo)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(
                    {
                        "variable": "temperature",
                        "bias": 2,
                        "model_version": "cairo-v1",
                    }
                ),
                encoding="utf-8",
            )
            with patch("chatbot.engine.MODEL_DIR", Path(temporary)):
                answer = WeatherChatbot(collector=collector).respond(
                    "What will the temperature be tomorrow in Giza?"
                )

        self.assertIn("Temperature: 14.0 to 24.0", answer)
        self.assertIn("from Cairo", answer)
        self.assertIn("km away", answer)


if __name__ == "__main__":
    unittest.main()
"""Tests for local conversational memory and chat service behavior."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from chatbot.domain_guard import DomainGuard
from chatbot.engine import WeatherChatbot
from chatbot.memory import ConversationMemory
from chatbot.service import WeatherChatService
from weather.data_collector import WeatherDataCollector, WeatherDataStore


class StubChatbot:
    def __init__(self):
        self.domain_guard = DomainGuard()
        self.calls = []

    def respond(self, text, unit="C"):
        self.calls.append((text, unit))
        return "Weather answer from the provider."


class ConversationMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.memory = ConversationMemory(Path(self.temporary.name) / "memory.sqlite3")

    def tearDown(self):
        self.temporary.cleanup()

    def test_remembers_city_and_uses_it_for_weather_follow_up(self):
        chatbot = StubChatbot()
        service = WeatherChatService(chatbot, self.memory)

        first = service.send("Weather in Cairo?")
        follow_up = service.send("Will it rain tomorrow?")

        self.assertEqual(first["weather_location"], "Cairo")
        self.assertEqual(follow_up["weather_location"], "Cairo")
        self.assertIn("weather in cairo", chatbot.calls[-1][0].casefold())
        self.assertEqual(follow_up["memory"]["preferred_location"], "Cairo")
        self.assertEqual(follow_up["memory"]["turns"], 2)

    def test_learns_explicit_home_city_and_temperature_unit(self):
        service = WeatherChatService(StubChatbot(), self.memory)

        home = service.send("I live in Alexandria")
        preference = service.send("Please use Fahrenheit from now on")

        self.assertEqual(home["memory"]["preferred_location"], "Alexandria")
        self.assertEqual(home["weather_location"], "Alexandria")
        self.assertEqual(preference["memory"]["unit"], "F")
        self.assertEqual(preference["answer"], "Got it. I'll use Fahrenheit.")

    def test_unrelated_question_is_rejected_without_weather_lookup(self):
        collector = Mock()
        service = WeatherChatService(
            WeatherChatbot(collector=collector),
            self.memory,
        )

        result = service.send("Tell me a joke")

        self.assertIn("exclusively", result["answer"])
        self.assertIsNone(result["weather_location"])
        collector.collect_forecast.assert_not_called()

    def test_clearing_history_preserves_preferences(self):
        service = WeatherChatService(StubChatbot(), self.memory)
        service.send("I live in Alexandria")
        service.set_preferences(language="ar", unit="F")

        result = service.clear_history()

        self.assertEqual(result["history"], [])
        self.assertEqual(result["memory"]["turns"], 0)
        self.assertEqual(result["memory"]["preferred_location"], "Alexandria")
        self.assertEqual(result["memory"]["language"], "ar")
        self.assertEqual(result["memory"]["unit"], "F")


class NonPersistentCollectorTests(unittest.TestCase):
    def test_non_persistent_forecast_does_not_create_weather_storage(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary) / "weather-data"
            client = Mock()
            client.forecast.return_value = {
                "current": {"temperature_2m": 20},
                "source": "Mock provider",
                "retrieved_at": "2025-01-01T00:00:00+00:00",
                "timezone": "UTC",
            }
            store = WeatherDataStore(data_dir)
            collector = WeatherDataCollector(client=client, store=store, persist=False)

            collector.collect_forecast_at(
                {"name": "Alexandria", "latitude": 31.2, "longitude": 29.9},
                days=7,
            )

            self.assertFalse(data_dir.exists())
            client.forecast.assert_called_once_with(31.2, 29.9, 7)


if __name__ == "__main__":
    unittest.main()

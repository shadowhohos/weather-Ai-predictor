"""Regression tests: weather-only guard and place parsing."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import Mock

from chatbot.engine import WeatherChatbot
from chatbot.memory import ConversationMemory
from chatbot.nlp import interpret
from chatbot.service import WeatherChatService


class GuardBypassTests(unittest.TestCase):
    def test_off_topic_text_with_filler_words_never_reaches_weather_lookup(self):
        for message in (
            "Tell me a joke and make it funny",
            "Who won the game today?",
            "Write me a poem about the sea there",
        ):
            with self.subTest(message=message), tempfile.TemporaryDirectory() as d:
                collector = Mock()
                service = WeatherChatService(
                    WeatherChatbot(collector=collector),
                    ConversationMemory(Path(d) / "m.sqlite3"),
                )
                result = service.send(message)
                self.assertIn("exclusively", result["answer"])
                collector.collect_forecast.assert_not_called()

    def test_genuine_follow_ups_still_use_remembered_city(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []
            class Stub:
                domain_guard = WeatherChatbot(collector=Mock()).domain_guard
                def respond(self, text, unit="C"):
                    calls.append(text); return "ok"
            service = WeatherChatService(Stub(), ConversationMemory(Path(d) / "m.sqlite3"))
            service.send("Weather in Cairo?")
            service.send("and tomorrow?")
            service.send("What about London?")
            self.assertIn("cairo", calls[1].casefold())
            self.assertEqual(calls[2], "weather in London")

    def test_longer_period_follow_up_uses_remembered_city(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []

            class Stub:
                domain_guard = WeatherChatbot(collector=Mock()).domain_guard

                def respond(self, text, unit="C"):
                    calls.append(text)
                    return "ok"

            service = WeatherChatService(Stub(), ConversationMemory(Path(d) / "m.sqlite3"))
            service.send("Weather in Cairo?")
            service.send("and the next 10 days?")
            self.assertIn("weather in cairo", calls[-1].casefold())
            self.assertIn("next 10 days", calls[-1].casefold())


class PlaceParsingTests(unittest.TestCase):
    def test_city_with_country_is_not_a_comparison(self):
        request = interpret("Weather in Cairo, Egypt")
        self.assertEqual(request.locations, ("Cairo",))
        self.assertFalse(request.is_comparison)

    def test_comma_lists_still_work_when_comparing(self):
        request = interpret("Compare weather in Cairo, Alexandria")
        self.assertEqual(request.locations, ("Cairo", "Alexandria"))
        self.assertTrue(request.is_comparison)

    def test_understands_natural_forecast_periods_and_arabic_numbers(self):
        request = interpret("Weather in Cairo for the next 10 days")
        self.assertEqual(request.horizon, "period")
        self.assertEqual(request.forecast_days, 10)
        self.assertEqual(request.locations, ("Cairo",))

        arabic = interpret("الطقس في القاهرة خلال ١٠ أيام")
        self.assertEqual(arabic.horizon, "period")
        self.assertEqual(arabic.forecast_days, 10)
        self.assertEqual(arabic.locations, ("القاهرة",))

    def test_rejects_long_range_forecasts_instead_of_guessing(self):
        request = interpret("Weather in Cairo for the next 30 days")
        self.assertEqual(request.horizon, "beyond")
        self.assertEqual(request.forecast_days, 30)
        self.assertEqual(request.locations, ("Cairo",))


if __name__ == "__main__":
    unittest.main()

"""Weather-only conversational engine backed by real provider data."""

from __future__ import annotations

from pathlib import Path

from chatbot.domain_guard import DomainGuard
from chatbot.nlp import WeatherRequest, interpret
from weather.api import WeatherAPIError
from weather.data_collector import WeatherDataCollector
from weather.predictor import (
    display_units,
    apply_precipitation_calibration,
    apply_temperature_bias,
    load_precipitation_model,
    load_temperature_model,
    nearby_precipitation_model,
    nearby_temperature_model,
    precipitation_model_path,
    summarize,
    summarize_historical,
    temperature_model_path,
)

MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / "weather_model"


class WeatherChatbot:
    """Interpret bilingual weather questions and format verified API responses."""

    def __init__(
        self,
        collector: WeatherDataCollector | None = None,
        domain_guard: DomainGuard | None = None,
    ) -> None:
        self.collector = collector or WeatherDataCollector()
        self.domain_guard = domain_guard or DomainGuard()

    def respond(self, text: str, unit: str = "C") -> str:
        """Return a weather answer or a clear prompt/error without inventing data."""
        if unit not in {"C", "F"}:
            raise ValueError("unit must be 'C' or 'F'")
        request = interpret(text)
        if not self.domain_guard.is_allowed(text):
            return self.domain_guard.rejection(request.language)
        if not request.locations:
            return (
                "من فضلك اذكر اسم المدينة." if request.language == "ar"
                else "Please include a city or location in your weather question."
            )
        if request.horizon == "beyond":
            return (
                "أستطيع تقديم توقعات موثوقة حتى ١٦ يومًا فقط. لا يمكن توقع الطقس بدقة بعد ذلك؛ "
                "اسألني عن فترة أقصر."
                if request.language == "ar"
                else "I can provide forecasts up to 16 days ahead. Weather beyond that cannot "
                "be predicted reliably; please ask about a shorter period."
            )
        if request.horizon == "historical" and request.history_dates is None:
            return (
                "من فضلك حدد تاريخًا بصيغة YYYY-MM-DD أو نطاقًا زمنيًا."
                if request.language == "ar"
                else "Please provide a date (YYYY-MM-DD) or date range for historical weather."
            )
        if request.is_comparison and len(request.locations) < 2:
            return (
                "من فضلك اذكر مدينتين للمقارنة." if request.language == "ar"
                else "Please name two locations to compare."
            )
        selected = request.locations[:2] if request.is_comparison else request.locations[:1]
        try:
            answers = [self._answer_location(place, request, unit) for place in selected]
        except (WeatherAPIError, ValueError) as exc:
            if request.language == "ar":
                return f"تعذر الحصول على بيانات الطقس الآن: {exc}"
            return f"I couldn't retrieve verified weather data right now: {exc}"
        if request.is_comparison:
            separator = "\n\n"
            prefix = "مقارنة الطقس:\n" if request.language == "ar" else "Weather comparison:\n"
            return prefix + separator.join(answers)
        return answers[0]

    def _answer_location(self, place: str, request: WeatherRequest, unit: str) -> str:
        """Retrieve and format one city; place-specific failures remain explicit."""
        if request.horizon == "historical":
            if request.history_dates is None:
                raise ValueError("A historical date or date range is required")
            location, payload = self.collector.collect_historical(
                place, request.history_dates[0], request.history_dates[1]
            )
            return self._format_historical(
                location["name"], summarize_historical(payload), request, unit
            )
        days = 8 if request.horizon == "week" else (
            request.forecast_days if request.horizon in {"period", "forecast_date", "tomorrow"} else 3
        )
        location, payload = self.collector.collect_forecast(place, days=days)
        summary = summarize(
            payload,
            request.horizon,
            forecast_dates=request.forecast_dates,
            period_days=request.forecast_days,
        )
        model_path = temperature_model_path(MODEL_DIR, location)
        model = load_temperature_model(model_path)
        store = getattr(self.collector, "store", None)
        trained_locations = []
        if store is not None:
            registered = store.registered_locations()
            if isinstance(registered, list):
                trained_locations = registered
        if not any(
            item.get("latitude") == location.get("latitude")
            and item.get("longitude") == location.get("longitude")
            for item in trained_locations
            if isinstance(item, dict)
        ):
            trained_locations.append(location)
        if model is None:
            model = nearby_temperature_model(MODEL_DIR, location, trained_locations)
        precipitation_model = load_precipitation_model(
            precipitation_model_path(MODEL_DIR, location)
        )
        if precipitation_model is None:
            precipitation_model = nearby_precipitation_model(
                MODEL_DIR, location, trained_locations
            )
        summary = apply_precipitation_calibration(summary, precipitation_model)
        if (
            summary["kind"] == "provider forecast"
            and location.get("latitude") is not None
            and location.get("longitude") is not None
            and model is not None
        ):
            summary = apply_temperature_bias(summary, model_path, model)
            if model.get("training_distance_km", 0) > 0:
                summary["model_source"] = model.get("training_location")
                summary["model_distance_km"] = model.get("training_distance_km")
        language = request.language
        metric = request.metric
        fields = display_units(summary, metric, unit)
        if language == "ar":
            condition_translations = {
                "Clear sky": "سماء صافية",
                "Mainly clear": "صحو غالبًا",
                "Partly cloudy": "غائم جزئيًا",
                "Overcast": "غائم",
                "Light drizzle": "رذاذ خفيف",
                "Moderate drizzle": "رذاذ متوسط",
                "Dense drizzle": "رذاذ كثيف",
                "Slight rain": "أمطار خفيفة",
                "Moderate rain": "أمطار متوسطة",
                "Heavy rain": "أمطار غزيرة",
                "Rain showers": "زخات مطر",
                "Thunderstorm": "عاصفة رعدية",
                "Fog": "ضباب",
            }
            if summary.get("condition"):
                summary["condition"] = ", ".join(
                    condition_translations.get(part, part)
                    for part in summary["condition"].split(", ")
                )
                fields = display_units(summary, metric, unit)
            translated = {
                "Temperature:": "درجة الحرارة:",
                "Humidity:": "الرطوبة:",
                "Precipitation chance:": "احتمال هطول الأمطار:",
                "Precipitation:": "الهطول:",
                "Expected precipitation:": "الأمطار المتوقعة:",
                "Wind:": "سرعة الرياح:",
                "Maximum wind:": "أقصى سرعة للرياح:",
                "Provider baseline:": "خط أساس المزود:",
                "WeatherMind-adjusted forecast:": "توقع WeatherMind المعدل:",
                "Provider rain chance:": "احتمال المطر حسب المزود:",
                "WeatherMind-calibrated rain chance:": "احتمال المطر بعد معايرة WeatherMind:",
            }
            fields = [
                next((arabic + line[len(english):] for english, arabic in translated.items()
                      if line.startswith(english)), line)
                for line in fields
            ]
            label = (
                "الحالة الحالية حسب مزود التوقعات (وليست رصدًا من محطة)"
                if summary["kind"].startswith("provider current")
                else "توقعات المزود"
            )
            if summary.get("model_version"):
                label += f" · النموذج المحلي {summary['model_version']}"
                if summary.get("model_source"):
                    label += f" (من {summary['model_source']}، على بُعد {summary['model_distance_km']} كم)"
            if summary.get("precipitation_model_version"):
                label += " · معايرة احتمال المطر"
                if summary.get("precipitation_model_source"):
                    label += f" من {summary['precipitation_model_source']}"
            valid_time = summary["valid_time"].replace(" through ", " حتى ")
            title = f"{location['name']} — {valid_time}"
            source = f"المصدر: {summary['source']}، وقت الإصدار: {summary['issued_at']}"
        else:
            label = summary["kind"].capitalize()
            if summary.get("model_version"):
                label += f" · local model {summary['model_version']}"
                if summary.get("model_source"):
                    label += f" (from {summary['model_source']}, {summary['model_distance_km']} km away)"
            if summary.get("precipitation_model_version"):
                label += " · rain probability calibrated"
                if summary.get("precipitation_model_source"):
                    label += f" from {summary['precipitation_model_source']}"
            title = f"{location['name']} — {summary['valid_time']}"
            source = f"Source: {summary['source']}; retrieved: {summary['issued_at']}"
        detail = "\n".join(fields) if fields else (
            "لا تتوفر قيم لهذه البيانات." if language == "ar" else "No values are available for this request."
        )
        return f"{title}\n{label}\n{detail}\n{source}"

    @staticmethod
    def _format_historical(
        name: str, summary: dict[str, object], request: WeatherRequest, unit: str = "C"
    ) -> str:
        """Format archive-derived values and label them as historical estimates."""
        fields: list[str] = []
        if request.metric in ("weather", "temperature"):
            low, high = summary.get("temperature_min"), summary.get("temperature_max")
            if low is not None and high is not None:
                if unit == "F":
                    low, high = round(float(low) * 9 / 5 + 32, 1), round(float(high) * 9 / 5 + 32, 1)
                degree = "°F" if unit == "F" else "°C"
                fields.append(f"Temperature range: {low} to {high} {degree}")
        if request.metric in ("weather", "humidity") and summary.get("humidity_average") is not None:
            fields.append(f"Average humidity: {summary['humidity_average']:.1f}%")
        if request.metric in ("weather", "precipitation") and summary.get("precipitation_total") is not None:
            fields.append(f"Total precipitation: {summary['precipitation_total']} mm")
        if request.metric in ("weather", "wind") and summary.get("wind_speed_max") is not None:
            fields.append(f"Maximum wind: {summary['wind_speed_max']} km/h")
        if request.language == "ar":
            translations = {
                "Temperature range:": "نطاق درجة الحرارة:",
                "Average humidity:": "متوسط الرطوبة:",
                "Total precipitation:": "إجمالي الهطول:",
                "Maximum wind:": "أقصى سرعة للرياح:",
            }
            fields = [
                next((arabic + line[len(english):] for english, arabic in translations.items()
                      if line.startswith(english)), line)
                for line in fields
            ]
            title = f"{name} — {summary['valid_time']}"
            label = "تقديرات أرشيفية تاريخية (وليست رصدًا من محطة)"
            source = f"المصدر: {summary['source']}، وقت الاسترجاع: {summary['retrieved_at']}"
            unavailable = "لا تتوفر قيم لهذا المتغير في البيانات التاريخية."
        else:
            title = f"{name} — {summary['valid_time']}"
            label = "Historical archive estimates (not station observations)"
            source = f"Source: {summary['source']}; retrieved: {summary['retrieved_at']}"
            unavailable = "No historical values are available for this variable."
        detail = "\n".join(fields) if fields else unavailable
        return f"{title}\n{label}\n{detail}\n{source}"
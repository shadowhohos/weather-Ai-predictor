"""Serve WeatherMind's local desktop chat and weather dashboard."""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
import webbrowser

from chatbot.engine import WeatherChatbot
from chatbot.memory import ConversationMemory
from chatbot.service import WeatherChatService
from weather.api import WeatherAPIError
from weather.data_collector import WeatherDataCollector, WeatherDataStore
from weather.learning import ScheduledWeatherLearner
from weather.predictor import (
    coordinate_key,
    correct_daily_rows,
    correct_hourly_rows,
    load_precipitation_model,
    load_temperature_model,
    nearby_precipitation_model,
    nearby_temperature_model,
    precipitation_model_path,
    temperature_model_path,
)


ROOT = Path(__file__).resolve().parent
UI_ROOT = ROOT / "ui"
DATA_ROOT = ROOT / "data"
MODEL_DIR = ROOT / "models" / "weather_model"
# Registered at start-up so the first learning cycle has a city to learn from.
DEFAULT_LOCATION = {
    "name": "Alexandria",
    "latitude": 31.20176,
    "longitude": 29.91582,
    "country": "Egypt",
    "timezone": "Africa/Cairo",
}
EGYPT_TRAINING_LOCATIONS = (
    DEFAULT_LOCATION,
    {"name": "Cairo", "latitude": 30.0444, "longitude": 31.2357, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Port Said", "latitude": 31.2653, "longitude": 32.3019, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Marsa Matruh", "latitude": 31.3543, "longitude": 27.2373, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Siwa", "latitude": 29.2032, "longitude": 25.5195, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "El Arish", "latitude": 31.1316, "longitude": 33.7984, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Sharm El Sheikh", "latitude": 27.9158, "longitude": 34.3300, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Hurghada", "latitude": 27.2579, "longitude": 33.8116, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Luxor", "latitude": 25.6872, "longitude": 32.6396, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Aswan", "latitude": 24.0889, "longitude": 32.8998, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Asyut", "latitude": 27.1809, "longitude": 31.1837, "country": "Egypt", "timezone": "Africa/Cairo"},
    {"name": "Suez", "latitude": 29.9668, "longitude": 32.5498, "country": "Egypt", "timezone": "Africa/Cairo"},
)


def _daily_rows(payload: dict) -> list[dict]:
    daily = payload.get("daily", {})
    times = daily.get("time", [])
    fields = (
        "weather_code",
        "temperature_2m_max",
        "temperature_2m_min",
        "precipitation_probability_max",
        "precipitation_sum",
        "wind_speed_10m_max",
    )
    return [
        {
            "date": day,
            **{
                field: daily[field][index]
                for field in fields
                if isinstance(daily.get(field), list) and index < len(daily[field])
            },
        }
        for index, day in enumerate(times)
    ]


def _hourly_rows(payload: dict, count: int = 24 * 16) -> list[dict]:
    hourly = payload.get("hourly", {})
    times = hourly.get("time", [])
    fields = (
        "temperature_2m",
        "precipitation_probability",
        "precipitation",
        "wind_speed_10m",
    )
    return [
        {
            "time": hour,
            **{
                field: hourly[field][index]
                for field in fields
                if isinstance(hourly.get(field), list) and index < len(hourly[field])
            },
        }
        for index, hour in enumerate(times[:count])
    ]


def create_server(
    chat_service: WeatherChatService | None = None,
    learner: ScheduledWeatherLearner | None = None,
) -> ThreadingHTTPServer:
    """Create a loopback-only server for chat, learning, weather, and static UI."""
    collector = WeatherDataCollector(store=WeatherDataStore(DATA_ROOT))
    service = chat_service or WeatherChatService(
        WeatherChatbot(collector=collector),
        ConversationMemory(DATA_ROOT / "chat_memory.sqlite3"),
    )
    weather_learner = learner or ScheduledWeatherLearner(
        DATA_ROOT, collector=collector
    )

    class Handler(BaseHTTPRequestHandler):
        server_version = "WeatherMindLocal/1.0"

        def log_message(self, _format: str, *args: object) -> None:
            return

        def _request_allowed(self) -> bool:
            """Reject other sites (CSRF) and rebinding hostnames from reaching the API."""
            port = self.server.server_port
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if self.headers.get("Host", "") not in hosts:
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin in {f"http://{host}" for host in hosts}

        def _temperature_model(self, location: dict):
            """Promoted correction for this place, or None (never breaks the dashboard)."""
            try:
                return load_temperature_model(temperature_model_path(MODEL_DIR, location))
            except (KeyError, TypeError, ValueError, OSError):
                return None

        def _forecast_temperature_model(self, location: dict):
            model = self._temperature_model(location)
            if model is not None:
                return {
                    **model,
                    "training_location": location.get("name"),
                    "training_distance_km": 0.0,
                }
            return nearby_temperature_model(
                MODEL_DIR, location, collector.store.registered_locations()
            )

        def _registered_keys(self) -> set[str]:
            try:
                return {
                    coordinate_key(place["latitude"], place["longitude"])
                    for place in collector.store.registered_locations()
                }
            except (KeyError, TypeError, ValueError, OSError):
                return set()

        def _json(self, status: int, content: dict) -> None:
            body = json.dumps(content, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if not self._request_allowed():
                self._json(403, {"error": "Forbidden"})
                return
            parsed = urlsplit(self.path)
            if parsed.path == "/api/weather":
                self._weather(parse_qs(parsed.query))
            elif parsed.path == "/api/chat/state":
                try:
                    self._json(200, service.state())
                except sqlite3.Error as exc:
                    self._json(500, {"error": f"Local chat memory failed: {exc}"})
            elif parsed.path == "/api/learning":
                try:
                    locations = collector.store.registered_locations()
                    models = []
                    precipitation_models = []
                    for location in locations:
                        model = self._temperature_model(location)
                        if model is not None:
                            models.append(
                                {
                                    "location": location.get("name"),
                                    **{
                                        key: model.get(key)
                                        for key in (
                                            "model_version",
                                            "method",
                                            "trained_at",
                                            "distinct_days",
                                            "validation_baseline_mae",
                                            "validation_candidate_mae",
                                            "test_baseline_mae",
                                            "test_candidate_mae",
                                        )
                                    },
                                }
                            )
                        precipitation_model = load_precipitation_model(
                            precipitation_model_path(MODEL_DIR, location)
                        )
                        if precipitation_model is not None:
                            precipitation_models.append(
                                {
                                    "location": location.get("name"),
                                    "model_version": precipitation_model["model_version"],
                                    "trained_at": precipitation_model.get("trained_at"),
                                    "distinct_days": precipitation_model.get("distinct_days"),
                                    "validation_baseline_brier_score": (
                                        precipitation_model.get("validation_baseline_brier_score")
                                    ),
                                    "validation_candidate_brier_score": (
                                        precipitation_model.get("validation_candidate_brier_score")
                                    ),
                                }
                            )
                    self._json(
                        200,
                        {
                            "status": weather_learner.read_status(),
                            "locations": locations,
                            "active_models": len(models),
                            "models": models,
                            "active_precipitation_models": len(precipitation_models),
                            "precipitation_models": precipitation_models,
                            "any_model_active": bool(models or precipitation_models),
                            "alexandria_model_active": any(
                                str(model["location"] or "").casefold() == "alexandria"
                                for model in models
                            ),
                        },
                    )
                except (OSError, ValueError) as exc:
                    self._json(500, {"error": f"Could not read local learning status: {exc}"})
            elif parsed.path == "/api/health":
                self._json(200, {"ok": True, "app": "WeatherMind AI"})
            else:
                self._static(parsed.path)

        def _read_json_body(self) -> dict:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ValueError("Invalid request body length") from exc
            if not 0 < length <= 8192:
                raise ValueError("Request body must be between 1 and 8192 bytes")
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Request body must be a UTF-8 JSON object") from exc
            if not isinstance(body, dict):
                raise ValueError("Request body must be a JSON object")
            return body

        def _weather(self, query: dict[str, list[str]]) -> None:
            try:
                days = int(query.get("days", ["7"])[0])
                if not 1 <= days <= 16:
                    raise ValueError("days must be between 1 and 16")
                if "latitude" in query or "longitude" in query:
                    latitude = float(query.get("latitude", [""])[0])
                    longitude = float(query.get("longitude", [""])[0])
                    location = {
                        "name": query.get("name", [f"{latitude:.3f}, {longitude:.3f}"])[0],
                        "latitude": latitude,
                        "longitude": longitude,
                        "country": None,
                        "timezone": None,
                    }
                    known = self._registered_keys()
                    _location, payload = collector.collect_forecast_at(location, days)
                else:
                    name = query.get("location", [""])[0].strip()
                    if not name:
                        raise ValueError("Enter a city or use your current location")
                    known = self._registered_keys()
                    _location, payload = collector.collect_forecast(name, days)
                if self._registered_keys() - known:
                    # A new city: start learning now instead of waiting for the next cycle.
                    wake = getattr(weather_learner, "request_run", None)
                    if wake:
                        wake()
                daily_rows, hourly_rows = _daily_rows(payload), _hourly_rows(payload)
                model = self._forecast_temperature_model(_location)
                trained_locations = collector.store.registered_locations()
                precipitation_model = nearby_precipitation_model(
                    MODEL_DIR, _location, trained_locations
                )
                if model or precipitation_model:
                    daily_rows = correct_daily_rows(
                        daily_rows, model, precipitation_model
                    )
                if model:
                    hourly_rows = correct_hourly_rows(hourly_rows, model)
                result = {
                    "location": _location,
                    "current": payload["current"],
                    "daily": daily_rows,
                    "hourly": hourly_rows,
                    "model_version": model["model_version"] if model else None,
                    "model_source": (
                        model.get("training_location")
                        if model and model.get("training_distance_km", 0) > 0
                        else None
                    ),
                    "model_distance_km": (
                        model.get("training_distance_km")
                        if model and model.get("training_distance_km", 0) > 0
                        else None
                    ),
                    "precipitation_model_version": (
                        precipitation_model["model_version"]
                        if precipitation_model
                        else None
                    ),
                    "precipitation_model_source": (
                        precipitation_model.get("training_location")
                        if precipitation_model
                        and precipitation_model.get("training_distance_km", 0) > 0
                        else None
                    ),
                    "precipitation_model_distance_km": (
                        precipitation_model.get("training_distance_km")
                        if precipitation_model
                        and precipitation_model.get("training_distance_km", 0) > 0
                        else None
                    ),
                    "timezone": payload.get("timezone"),
                    "utc_offset_seconds": payload.get("utc_offset_seconds", 0),
                    "units": {
                        "current": payload.get("current_units", {}),
                        "daily": payload.get("daily_units", {}),
                    },
                    "source": payload["source"],
                    "retrieved_at": payload["retrieved_at"],
                }
                self._json(200, result)
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            except WeatherAPIError as exc:
                self._json(502, {"error": str(exc)})
            except OSError as exc:
                self._json(500, {"error": f"Local weather storage failed: {exc}"})

        def do_POST(self) -> None:
            if not self._request_allowed():
                self._json(403, {"error": "Forbidden"})
                return
            parsed = urlsplit(self.path)
            if parsed.path in {
                "/api/chat/send",
                "/api/chat/preferences",
                "/api/chat/clear",
                "/api/chat/feedback",
            }:
                try:
                    body = self._read_json_body()
                    if parsed.path == "/api/chat/send":
                        message = body.get("message")
                        unit = body.get("unit")
                        if not isinstance(message, str):
                            raise ValueError("message must be a string")
                        if unit is not None and not isinstance(unit, str):
                            raise ValueError("unit must be a string")
                        result = service.send(message, unit)
                    elif parsed.path == "/api/chat/preferences":
                        language = body.get("language")
                        unit = body.get("unit")
                        if language is not None and not isinstance(language, str):
                            raise ValueError("language must be a string")
                        if unit is not None and not isinstance(unit, str):
                            raise ValueError("unit must be a string")
                        result = {"memory": service.set_preferences(language, unit)}
                    elif parsed.path == "/api/chat/clear":
                        result = service.clear_history()
                    else:
                        result = {
                            "memory": service.rate_reply(
                                int(body.get("message_id")),
                                int(body.get("rating")),
                            )
                        }
                    self._json(200, result)
                except (TypeError, ValueError) as exc:
                    self._json(400, {"error": str(exc)})
                except sqlite3.Error as exc:
                    self._json(500, {"error": f"Local chat memory failed: {exc}"})
            elif parsed.path == "/api/quit":
                weather_learner.stop(timeout=0)
                self._json(200, {"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            elif parsed.path == "/api/learning/run":
                threading.Thread(
                    target=weather_learner.run_once,
                    name="weathermind-manual-learning",
                    daemon=True,
                ).start()
                self._json(202, {"started": True})
            else:
                self._json(404, {"error": "Not found"})

        def _static(self, request_path: str) -> None:
            relative = unquote(request_path.lstrip("/")) or "index.html"
            target = (UI_ROOT / relative).resolve()
            try:
                target.relative_to(UI_ROOT.resolve())
            except ValueError:
                self.send_error(404)
                return
            if not target.is_file():
                self.send_error(404)
                return
            body = target.read_bytes()
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if content_type.startswith("text/") or content_type in ("application/javascript", "image/svg+xml"):
                content_type += "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

    class LocalServer(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    server = LocalServer(("127.0.0.1", 0), Handler)
    server.learning_learner = weather_learner
    return server


def main() -> None:
    """Start the local weather chat and open it in the default browser."""
    if not (UI_ROOT / "index.html").is_file():
        raise FileNotFoundError(f"Dashboard files are missing from {UI_ROOT}")
    server = create_server()
    store = server.learning_learner.collector.store
    for location in EGYPT_TRAINING_LOCATIONS:
        store.register_location(location)
    server.learning_learner.start()
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"WeatherMind desktop dashboard: {url}", flush=True)
    if not webbrowser.open_new(url):
        server.server_close()
        raise RuntimeError(f"Could not open the WeatherMind dashboard at {url}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.learning_learner.stop()
        server.server_close()


if __name__ == "__main__":
    main()

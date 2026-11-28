"""Open-Meteo geocoding, forecast, and historical API client."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from weather.preprocessing import hourly_rows, numeric


class WeatherAPIError(RuntimeError):
    """Raised when a provider request fails or returns invalid data."""


class OpenMeteoClient:
    """Small standard-library client for Open-Meteo's public endpoints."""

    GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
    FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
    ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
    HISTORICAL_FORECAST_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"

    def __init__(self, timeout: float = 10.0) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.timeout = timeout

    def _get_json(self, base_url: str, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{base_url}?{urlencode(params)}"
        request = Request(url, headers={"User-Agent": "WeatherMind-AI/1.0"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except HTTPError as exc:
            raise WeatherAPIError(f"Weather provider request failed: {exc}") from exc
        except URLError as exc:
            if not isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise WeatherAPIError(f"Weather provider request failed: {exc}") from exc
            body = self._get_with_system_tls(url, exc)
        except (TimeoutError, OSError) as exc:
            raise WeatherAPIError(f"Weather provider request failed: {exc}") from exc
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WeatherAPIError("Weather provider returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise WeatherAPIError("Weather provider response must be a JSON object")
        if "error" in payload:
            raise WeatherAPIError(str(payload.get("reason", "Weather provider error")))
        return payload

    def _get_with_system_tls(self, url: str, cause: URLError) -> bytes:
        """Use verified system curl when Python's OpenSSL trust store is stale."""
        system_curl = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
        executable = str(system_curl) if system_curl.is_file() else (
            shutil.which("curl.exe") or shutil.which("curl")
        )
        if not executable:
            raise WeatherAPIError(
                f"Weather provider TLS verification failed and curl is unavailable: {cause}"
            ) from cause
        try:
            result = subprocess.run(
                [
                    executable,
                    "--disable",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--proto",
                    "=https",
                    "--max-time",
                    str(self.timeout),
                    "--user-agent",
                    "WeatherMind-AI/1.0",
                    url,
                ],
                capture_output=True,
                check=False,
                timeout=self.timeout + 2,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise WeatherAPIError(f"Verified system curl request failed: {exc}") from exc
        if result.returncode != 0:
            message = result.stderr.decode("utf-8", errors="replace").strip()
            raise WeatherAPIError(
                f"Weather provider request failed with system TLS verification: {message or result.returncode}"
            ) from cause
        return result.stdout

    @staticmethod
    def _validate_numeric_series(series: dict[str, Any], name: str) -> None:
        for field, values in series.items():
            if field == "time":
                continue
            if not isinstance(values, list):
                raise WeatherAPIError(f"{name}.{field} must be a list")
            if any(value is not None and numeric(value) is None for value in values):
                raise WeatherAPIError(f"{name}.{field} contains a non-numeric value")

    def geocode(self, name: str) -> dict[str, Any]:
        """Find the best result for an English or Arabic place name."""
        query = name.strip()
        if not query:
            raise ValueError("location name cannot be empty")
        payload = self._get_json(
            self.GEOCODING_URL,
            {"name": query, "count": 1, "language": "en", "format": "json"},
        )
        results = payload.get("results")
        if not isinstance(results, list) or not results:
            raise WeatherAPIError(f"No location found for {query!r}")
        place = results[0]
        if not isinstance(place, dict):
            raise WeatherAPIError("Geocoding result has an invalid shape")
        try:
            latitude, longitude = float(place["latitude"]), float(place["longitude"])
        except (KeyError, TypeError, ValueError) as exc:
            raise WeatherAPIError("Geocoding result is missing valid coordinates") from exc
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise WeatherAPIError("Geocoding result contains out-of-range coordinates")
        return {
            "name": str(place.get("name", query)),
            "latitude": latitude,
            "longitude": longitude,
            "country": place.get("country"),
            "timezone": place.get("timezone"),
        }

    @staticmethod
    def _validate_coordinates(latitude: float, longitude: float) -> None:
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("coordinates are out of range")

    def forecast(self, latitude: float, longitude: float, days: int = 7) -> dict[str, Any]:
        """Fetch current conditions and provider forecasts; these are distinct series."""
        self._validate_coordinates(latitude, longitude)
        if not 1 <= days <= 16:
            raise ValueError("days must be between 1 and 16")
        payload = self._get_json(
            self.FORECAST_URL,
            {
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,wind_direction_10m",
                "hourly": "temperature_2m,relative_humidity_2m,precipitation_probability,precipitation,wind_speed_10m,weather_code",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max",
                "forecast_days": days,
                "timezone": "auto",
            },
        )
        if not isinstance(payload.get("current"), dict) or not isinstance(payload.get("hourly"), dict):
            raise WeatherAPIError("Forecast response is missing current or hourly data")
        if not isinstance(payload.get("daily"), dict):
            raise WeatherAPIError("Forecast response is missing daily data")
        try:
            hourly_rows(payload)
        except ValueError as exc:
            raise WeatherAPIError(f"Forecast hourly data is invalid: {exc}") from exc
        daily = payload["daily"]
        self._validate_numeric_series(payload["hourly"], "Forecast hourly data")
        self._validate_numeric_series(daily, "Forecast daily data")
        daily_times = daily.get("time")
        if not isinstance(daily_times, list) or not daily_times:
            raise WeatherAPIError("Forecast response contains no daily forecast dates")
        for field, values in daily.items():
            if field != "time" and (not isinstance(values, list) or len(values) != len(daily_times)):
                raise WeatherAPIError(f"Forecast daily field {field!r} is misaligned")
        if not isinstance(payload["current"].get("time"), str):
            raise WeatherAPIError("Forecast current conditions are missing a valid time")
        current = payload["current"]
        if numeric(current.get("temperature_2m")) is None:
            raise WeatherAPIError("Forecast current temperature is missing or invalid")
        for field, value in current.items():
            if field != "time" and value is not None and numeric(value) is None:
                raise WeatherAPIError(f"Forecast current field {field!r} is non-numeric")
        payload["source"] = "Open-Meteo Forecast API"
        payload["retrieved_at"] = datetime.now(timezone.utc).isoformat()
        payload["record_type"] = "provider_forecast"
        return payload

    def historical(
        self, latitude: float, longitude: float, start_date: str, end_date: str
    ) -> dict[str, Any]:
        """Fetch archive observations for an inclusive ISO date range."""
        self._validate_coordinates(latitude, longitude)
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d").date()
            end = datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError("dates must use YYYY-MM-DD format") from exc
        if end < start:
            raise ValueError("end_date must not precede start_date")
        payload = self._get_json(
            self.ARCHIVE_URL,
            {
                "latitude": latitude,
                "longitude": longitude,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "hourly": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m",
                "timezone": "auto",
            },
        )
        hourly = payload.get("hourly")
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
            raise WeatherAPIError("Historical response is missing hourly observations")
        try:
            rows = hourly_rows(payload)
        except ValueError as exc:
            raise WeatherAPIError(f"Historical hourly data is invalid: {exc}") from exc
        self._validate_numeric_series(hourly, "Historical hourly data")
        if not rows:
            raise WeatherAPIError("Historical response contains no hourly observations")
        payload["source"] = "Open-Meteo Historical Weather API"
        payload["retrieved_at"] = datetime.now(timezone.utc).isoformat()
        payload["record_type"] = "historical_observation"
        return payload

    def historical_forecast(
        self, latitude: float, longitude: float, start_date: str, end_date: str
    ) -> dict[str, Any]:
        """Fetch archived provider forecast output for validated backtesting."""
        self._validate_coordinates(latitude, longitude)
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d").date()
            end = datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError("dates must use YYYY-MM-DD format") from exc
        if end < start:
            raise ValueError("end_date must not precede start_date")
        payload = self._get_json(
            self.HISTORICAL_FORECAST_URL,
            {
                "latitude": latitude,
                "longitude": longitude,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "hourly": "temperature_2m,relative_humidity_2m,precipitation_probability,precipitation,wind_speed_10m,weather_code",
                "timezone": "auto",
            },
        )
        hourly = payload.get("hourly")
        if not isinstance(hourly, dict):
            raise WeatherAPIError("Historical forecast response is missing hourly data")
        try:
            rows = hourly_rows(payload)
        except ValueError as exc:
            raise WeatherAPIError(f"Historical forecast hourly data is invalid: {exc}") from exc
        self._validate_numeric_series(hourly, "Historical forecast hourly data")
        if not rows:
            raise WeatherAPIError("Historical forecast response contains no hourly values")
        payload["source"] = "Open-Meteo Historical Forecast API"
        payload["retrieved_at"] = datetime.now(timezone.utc).isoformat()
        payload["record_type"] = "historical_provider_forecast"
        return payload
"""Provider-forecast baseline and compact extraction of supported values."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import json
import logging
from math import asin, cos, isfinite, radians, sin, sqrt
from pathlib import Path
from typing import Any

from weather.preprocessing import hourly_rows


_WMO = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Thunderstorm with heavy hail",
}
_LOGGER = logging.getLogger(__name__)


def describe_code(value: Any) -> str | None:
    """Translate a known WMO weather code without guessing unknown codes."""
    try:
        return _WMO.get(int(value))
    except (TypeError, ValueError):
        return None


def coordinate_key(latitude: Any, longitude: Any) -> str:
    """Create a stable location identity for per-location model artifacts."""
    return f"{float(latitude):.4f},{float(longitude):.4f}"


def temperature_model_path(model_dir: Path | str, location: dict[str, Any]) -> Path:
    """Return the model artifact path for one geocoded location."""
    key = coordinate_key(location["latitude"], location["longitude"])
    return temperature_model_path_for_key(model_dir, key)


def temperature_model_path_for_key(model_dir: Path | str, key: str) -> Path:
    """Return a model artifact path from a canonical coordinate key."""
    slug = key.replace("-", "m").replace(".", "p").replace(",", "_")
    return Path(model_dir) / f"temperature_bias_{slug}.json"


def precipitation_model_path(model_dir: Path | str, location: dict[str, Any]) -> Path:
    key = coordinate_key(location["latitude"], location["longitude"])
    slug = key.replace("-", "m").replace(".", "p").replace(",", "_")
    return Path(model_dir) / f"precipitation_probability_{slug}.json"


def precipitation_model_path_for_key(model_dir: Path | str, key: str) -> Path:
    slug = key.replace("-", "m").replace(".", "p").replace(",", "_")
    return Path(model_dir) / f"precipitation_probability_{slug}.json"


def nearby_temperature_model(
    model_dir: Path | str,
    location: dict[str, Any],
    trained_locations: list[dict[str, Any]],
    max_distance_km: float = 50.0,
) -> dict[str, Any] | None:
    """Use the nearest validated city model only within a conservative local radius."""
    latitude, longitude = float(location["latitude"]), float(location["longitude"])
    candidates: list[tuple[float, dict[str, Any]]] = []
    for candidate in trained_locations:
        try:
            candidate_latitude = float(candidate["latitude"])
            candidate_longitude = float(candidate["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        lat1, lat2 = radians(latitude), radians(candidate_latitude)
        delta_lat = lat2 - lat1
        delta_lon = radians(candidate_longitude - longitude)
        haversine = (
            sin(delta_lat / 2) ** 2
            + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
        )
        distance = 6371 * 2 * asin(sqrt(min(1.0, haversine)))
        if distance <= max_distance_km:
            candidates.append((distance, candidate))

    for distance, candidate in sorted(candidates, key=lambda item: item[0]):
        try:
            model = load_temperature_model(temperature_model_path(model_dir, candidate))
        except (OSError, ValueError) as exc:
            _LOGGER.warning(
                "Skipping unusable temperature model for %s: %s",
                candidate.get("name", "location"),
                exc,
            )
            continue
        if model is not None:
            return {
                **model,
                "training_location": candidate.get("name"),
                "training_distance_km": round(distance, 1),
            }
    return None


def nearby_precipitation_model(
    model_dir: Path | str,
    location: dict[str, Any],
    trained_locations: list[dict[str, Any]],
    max_distance_km: float = 50.0,
) -> dict[str, Any] | None:
    """Use a nearby location's calibrated rain model within the local radius."""
    latitude, longitude = float(location["latitude"]), float(location["longitude"])
    candidates: list[tuple[float, dict[str, Any]]] = []
    for candidate in trained_locations:
        try:
            candidate_latitude = float(candidate["latitude"])
            candidate_longitude = float(candidate["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        lat1, lat2 = radians(latitude), radians(candidate_latitude)
        delta_lat = lat2 - lat1
        delta_lon = radians(candidate_longitude - longitude)
        haversine = (
            sin(delta_lat / 2) ** 2
            + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
        )
        distance = 6371 * 2 * asin(sqrt(min(1.0, haversine)))
        if distance <= max_distance_km:
            candidates.append((distance, candidate))

    for distance, candidate in sorted(candidates, key=lambda item: item[0]):
        try:
            model = load_precipitation_model(
                precipitation_model_path(model_dir, candidate)
            )
        except (OSError, ValueError) as exc:
            _LOGGER.warning(
                "Skipping unusable precipitation model for %s: %s",
                candidate.get("name", "location"),
                exc,
            )
            continue
        if model is not None:
            return {
                **model,
                "training_location": candidate.get("name"),
                "training_distance_km": round(distance, 1),
            }
    return None


def _value(series: dict[str, Any], key: str, index: int) -> Any:
    values = series.get(key)
    if isinstance(values, list) and index < len(values):
        return values[index]
    return None


def summarize(
    payload: dict[str, Any],
    horizon: str = "current",
    forecast_dates: tuple[str, str] | None = None,
    period_days: int = 7,
) -> dict[str, Any]:
    """Extract current or daily provider forecast values and their provenance."""
    retrieved_at = payload.get("retrieved_at")
    daily = payload.get("daily") if isinstance(payload.get("daily"), dict) else {}
    current = payload.get("current") if isinstance(payload.get("current"), dict) else {}
    if horizon == "current":
        values = {
            "temperature": current.get("temperature_2m"),
            "humidity": current.get("relative_humidity_2m"),
            "precipitation": current.get("precipitation"),
            "wind_speed": current.get("wind_speed_10m"),
            "wind_direction": current.get("wind_direction_10m"),
            "condition": describe_code(current.get("weather_code")),
            "valid_time": current.get("time"),
            "kind": "provider current conditions (not a station observation)",
        }
    else:
        times = daily.get("time", [])
        if not isinstance(times, list) or not times:
            raise ValueError("provider returned no daily forecast")
        try:
            today = date.fromisoformat(str(times[0]))
        except ValueError as exc:
            raise ValueError("provider returned an invalid daily forecast date") from exc
        if horizon in {"tomorrow", "forecast_date"}:
            target = (
                date.fromisoformat(forecast_dates[0])
                if forecast_dates
                else today + timedelta(days=1)
            )
            index = next(
                (i for i, value in enumerate(times) if str(value) == target.isoformat()),
                None,
            )
            if index is None:
                raise ValueError("provider did not return a forecast for tomorrow")
            label = str(times[index])
            values = {
                "temperature_min": _value(daily, "temperature_2m_min", index),
                "temperature_max": _value(daily, "temperature_2m_max", index),
                "precipitation_probability": _value(
                    daily, "precipitation_probability_max", index
                ),
                "precipitation_sum": _value(daily, "precipitation_sum", index),
                "wind_speed_max": _value(daily, "wind_speed_10m_max", index),
                "condition": describe_code(_value(daily, "weather_code", index)),
                "valid_time": label,
                "kind": "provider forecast",
            }
        elif horizon in {"week", "period"}:
            if forecast_dates:
                start_date, end_date = forecast_dates
                indices = [
                    index for index, value in enumerate(times)
                    if start_date <= str(value) <= end_date
                ]
            else:
                indices = list(range(min(period_days, len(times))))
            if not indices:
                raise ValueError("provider returned no forecast days in the requested period")
            label = f"{times[indices[0]]} through {times[indices[-1]]}"
            mins = [_value(daily, "temperature_2m_min", i) for i in indices]
            maxes = [_value(daily, "temperature_2m_max", i) for i in indices]
            probabilities = [
                _value(daily, "precipitation_probability_max", i) for i in indices
            ]
            rain_totals = [_value(daily, "precipitation_sum", i) for i in indices]
            winds = [_value(daily, "wind_speed_10m_max", i) for i in indices]
            conditions = list(
                dict.fromkeys(
                    condition
                    for condition in (describe_code(_value(daily, "weather_code", i)) for i in indices)
                    if condition
                )
            )
            values = {
                "temperature_min": min((v for v in mins if v is not None), default=None),
                "temperature_max": max((v for v in maxes if v is not None), default=None),
                "precipitation_probability": max(
                    (v for v in probabilities if v is not None), default=None
                ),
                "precipitation_sum": sum(v for v in rain_totals if v is not None)
                if any(v is not None for v in rain_totals)
                else None,
                "wind_speed_max": max((v for v in winds if v is not None), default=None),
                "condition": ", ".join(conditions) if conditions else None,
                "valid_time": label,
                "kind": "provider forecast",
            }
        else:
            index = 0
            label = str(times[index])
            values = {
                "temperature_min": _value(daily, "temperature_2m_min", index),
                "temperature_max": _value(daily, "temperature_2m_max", index),
                "precipitation_probability": _value(daily, "precipitation_probability_max", index),
                "precipitation_sum": _value(daily, "precipitation_sum", index),
                "wind_speed_max": _value(daily, "wind_speed_10m_max", index),
                "condition": describe_code(_value(daily, "weather_code", index)),
                "valid_time": label,
                "kind": "provider forecast",
            }
    return {
        **values,
        "source": payload.get("source", "Open-Meteo Forecast API"),
        "issued_at": retrieved_at,
        "timezone": payload.get("timezone"),
        "units": payload.get("current_units", {}),
    }


def display_units(
    summary: dict[str, Any], metric: str, unit: str = "C"
) -> list[str]:
    """Format only values relevant to the requested weather metric."""
    if unit not in {"C", "F"}:
        raise ValueError("unit must be 'C' or 'F'")

    def temperature(value: Any) -> Any:
        if unit == "F" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return round(float(value) * 9 / 5 + 32, 1)
        return value

    degree = "°F" if unit == "F" else "°C"
    lines: list[str] = []
    condition = summary.get("condition")
    if condition and metric in ("weather", "precipitation"):
        lines.append(str(condition))
    if metric in ("weather", "temperature"):
        if summary.get("temperature") is not None:
            lines.append(f"Temperature: {temperature(summary['temperature'])} {degree}")
        if summary.get("temperature_min") is not None and summary.get("temperature_max") is not None:
            lines.append(
                f"Temperature: {temperature(summary['temperature_min'])} to "
                f"{temperature(summary['temperature_max'])} {degree}"
            )
        if summary.get("model_version"):
            provider_min = summary.get("provider_temperature_min")
            provider_max = summary.get("provider_temperature_max")
            if provider_min is not None and provider_max is not None:
                lines.append(
                    f"Provider baseline: high {temperature(provider_max)} / "
                    f"low {temperature(provider_min)} {degree}"
                )
                lines.append(
                    f"WeatherMind-adjusted forecast: high "
                    f"{temperature(summary['temperature_max'])} / low "
                    f"{temperature(summary['temperature_min'])} {degree}"
                )
            elif summary.get("provider_temperature") is not None:
                lines.append(
                    f"Provider baseline: {temperature(summary['provider_temperature'])} {degree}"
                )
                lines.append(
                    f"WeatherMind-adjusted forecast: {temperature(summary['temperature'])} {degree}"
                )
    if metric in ("weather", "humidity") and summary.get("humidity") is not None:
        lines.append(f"Humidity: {summary['humidity']}%")
    if metric in ("weather", "precipitation"):
        if summary.get("precipitation_probability") is not None:
            lines.append(f"Precipitation chance: {summary['precipitation_probability']}%")
            if (
                summary.get("precipitation_model_version")
                and summary.get("provider_precipitation_probability") is not None
            ):
                lines.append(
                    "Provider rain chance: "
                    f"{summary['provider_precipitation_probability']}%"
                )
                lines.append(
                    "WeatherMind-calibrated rain chance: "
                    f"{summary['precipitation_probability']}%"
                )
        elif summary.get("precipitation") is not None:
            lines.append(f"Precipitation: {summary['precipitation']} mm")
        elif summary.get("precipitation_sum") is not None:
            lines.append(f"Expected precipitation: {summary['precipitation_sum']} mm")
    if metric in ("weather", "wind"):
        speed = summary.get("wind_speed", summary.get("wind_speed_max"))
        if speed is not None:
            label = "Wind" if "wind_speed" in summary else "Maximum wind"
            lines.append(f"{label}: {speed} km/h")
    return lines


MIN_TEMPERATURE_HOURS = (3, 4, 5, 6, 7)
MAX_TEMPERATURE_HOURS = (12, 13, 14, 15, 16)


def _validate_temperature_model(model: Any, path: Path) -> dict[str, Any]:
    if not isinstance(model, dict) or model.get("variable") != "temperature":
        raise ValueError(f"Invalid temperature bias model in {path}")
    try:
        bias = float(model["bias"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid temperature bias model in {path}") from exc
    if not isfinite(bias) or not isinstance(model.get("model_version"), str):
        raise ValueError(f"Invalid temperature bias model in {path}")
    hourly = model.get("hourly_bias")
    if hourly is not None:
        try:
            valid = isinstance(hourly, list) and len(hourly) == 24 and all(
                isfinite(float(value)) for value in hourly
            )
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise ValueError(f"Invalid hourly bias in {path}")
    return model


def load_temperature_model(path: Path | str) -> dict[str, Any] | None:
    """Load a promoted model, recovering its newest valid checkpoint if damaged."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as stream:
            return _validate_temperature_model(json.load(stream), path)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as active_error:
        backups = sorted(
            path.parent.glob(f"{path.stem}.*.backup.json"),
            key=lambda backup: backup.name,
            reverse=True,
        )
        for backup in backups:
            try:
                with backup.open("r", encoding="utf-8") as stream:
                    model = _validate_temperature_model(json.load(stream), backup)
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                continue
            temporary = path.with_suffix(".json.tmp")
            with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                json.dump(model, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            temporary.replace(path)
            _LOGGER.warning("Recovered damaged temperature model %s from %s", path, backup)
            return model
        raise ValueError(f"Invalid temperature bias model in {path}") from active_error


def _validate_precipitation_model(model: Any, path: Path) -> dict[str, Any]:
    values = model.get("calibrated_probability") if isinstance(model, dict) else None
    if (
        not isinstance(model, dict)
        or model.get("variable") != "precipitation_probability"
        or not isinstance(model.get("model_version"), str)
        or not isinstance(values, list)
        or len(values) != 10
    ):
        raise ValueError(f"Invalid precipitation probability model in {path}")
    try:
        valid = all(isfinite(float(value)) and 0 <= float(value) <= 1 for value in values)
    except (TypeError, ValueError):
        valid = False
    if not valid or any(float(left) > float(right) for left, right in zip(values, values[1:])):
        raise ValueError(f"Invalid precipitation calibration values in {path}")
    return model


def load_precipitation_model(path: Path | str) -> dict[str, Any] | None:
    """Load a promoted calibration, recovering its newest valid checkpoint if damaged."""
    path = Path(path)
    if not path.exists():
        active_error = None
    else:
        try:
            with path.open("r", encoding="utf-8") as stream:
                return _validate_precipitation_model(json.load(stream), path)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            active_error = exc

    backups = sorted(
        path.parent.glob(f"{path.stem}.*.backup.json"),
        key=lambda backup: backup.name,
        reverse=True,
    )
    for backup in backups:
        try:
            with backup.open("r", encoding="utf-8") as stream:
                model = _validate_precipitation_model(json.load(stream), backup)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(model, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(path)
        _LOGGER.warning("Recovered damaged precipitation model %s from %s", path, backup)
        return model
    if active_error is not None:
        raise ValueError(f"Invalid precipitation probability model in {path}") from active_error
    return None


def calibrate_precipitation_probability(probability: Any, model: dict[str, Any]) -> Any:
    """Map a provider probability through a validated ten-bin calibration."""
    if probability is None:
        return None
    value = float(probability)
    if not isfinite(value):
        return probability
    if not 0 <= value <= 100:
        return probability
    values = model["calibrated_probability"]
    return round(float(values[min(9, int(value / 10))]) * 100, 1)


def apply_precipitation_calibration(
    summary: dict[str, Any], model: dict[str, Any] | None
) -> dict[str, Any]:
    if model is None or summary.get("kind") != "provider forecast":
        return summary
    corrected = dict(summary)
    corrected["provider_precipitation_probability"] = corrected.get(
        "precipitation_probability"
    )
    corrected["precipitation_probability"] = calibrate_precipitation_probability(
        corrected.get("precipitation_probability"), model
    )
    corrected["precipitation_model_version"] = model["model_version"]
    if model.get("training_distance_km", 0) > 0:
        corrected["precipitation_model_source"] = model.get("training_location")
        corrected["precipitation_model_distance_km"] = model["training_distance_km"]
    return corrected


def hour_of_time(value: Any) -> int | None:
    """Local hour (0-23) of an ISO timestamp such as '2025-01-01T14:00'."""
    try:
        return datetime.fromisoformat(str(value)).hour
    except (TypeError, ValueError):
        return None


def bias_for_hour(model: dict[str, Any], hour: int | None = None) -> float:
    """Forecast bias (forecast minus actual) for an hour; global mean if unknown."""
    hourly = model.get("hourly_bias")
    if hour is not None and isinstance(hourly, list) and len(hourly) == 24:
        return float(hourly[hour % 24])
    return float(model["bias"])


def _mean_bias(model: dict[str, Any], hours: tuple[int, ...]) -> float:
    return sum(bias_for_hour(model, hour) for hour in hours) / len(hours)


def apply_temperature_bias(
    summary: dict[str, Any],
    model_path: Path | str,
    model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply a validated promoted forecast correction; leave current conditions alone.

    Daily minimums use the model's pre-dawn bias and maximums its afternoon bias,
    because forecast error is not the same at every hour of the day.
    """
    if summary.get("kind") != "provider forecast":
        return summary
    model = model or load_temperature_model(model_path)
    if model is None:
        return summary
    corrections = {
        "temperature": bias_for_hour(model),
        "temperature_min": _mean_bias(model, MIN_TEMPERATURE_HOURS),
        "temperature_max": _mean_bias(model, MAX_TEMPERATURE_HOURS),
    }
    corrected = dict(summary)
    for key in ("temperature", "temperature_min", "temperature_max"):
        if key in corrected:
            corrected[f"provider_{key}"] = corrected[key]
    for key, bias in corrections.items():
        value = corrected.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            corrected[key] = value - bias
    corrected["model_version"] = model["model_version"]
    return corrected


def correct_hourly_rows(rows: list[dict[str, Any]], model: dict[str, Any]) -> list[dict[str, Any]]:
    """Correct provider hourly temperatures using each row's local hour."""
    result = []
    for row in rows:
        row = dict(row)
        value = row.get("temperature_2m")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            row["provider_temperature_2m"] = value
            row["temperature_2m"] = value - bias_for_hour(model, hour_of_time(row.get("time")))
        result.append(row)
    return result


def correct_daily_rows(
    rows: list[dict[str, Any]],
    model: dict[str, Any] | None,
    precipitation_model: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Correct daily temperatures and, when validated, rain probabilities."""
    temperature_biases = (
        (_mean_bias(model, MIN_TEMPERATURE_HOURS), _mean_bias(model, MAX_TEMPERATURE_HOURS))
        if model is not None
        else None
    )
    result = []
    for row in rows:
        row = dict(row)
        if temperature_biases is not None:
            minimum, maximum = temperature_biases
            for key, bias in (("temperature_2m_min", minimum), ("temperature_2m_max", maximum)):
                value = row.get(key)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    row[f"provider_{key}"] = value
                    row[key] = value - bias
        if precipitation_model is not None:
            if "precipitation_probability_max" in row:
                row["provider_precipitation_probability_max"] = row[
                    "precipitation_probability_max"
                ]
            row["precipitation_probability_max"] = calibrate_precipitation_probability(
                row.get("precipitation_probability_max"), precipitation_model
            )
        result.append(row)
    return result


def summarize_historical(payload: dict[str, Any]) -> dict[str, Any]:
    """Aggregate archive data only from the provider's returned hourly values."""
    rows = hourly_rows(payload)
    if not rows:
        raise ValueError("provider returned no historical observations")

    def values(field: str) -> list[float]:
        return [
            float(row[field])
            for row in rows
            if isinstance(row.get(field), (int, float)) and not isinstance(row.get(field), bool)
        ]

    temperatures = values("temperature_2m")
    humidity = values("relative_humidity_2m")
    precipitation = values("precipitation")
    wind = values("wind_speed_10m")
    return {
        "temperature_min": min(temperatures) if temperatures else None,
        "temperature_max": max(temperatures) if temperatures else None,
        "humidity_average": sum(humidity) / len(humidity) if humidity else None,
        "precipitation_total": sum(precipitation) if precipitation else None,
        "wind_speed_max": max(wind) if wind else None,
        "valid_time": f"{rows[0]['time']} through {rows[-1]['time']}",
        "source": payload.get("source", "Open-Meteo Historical Weather API"),
        "retrieved_at": payload.get("retrieved_at"),
    }
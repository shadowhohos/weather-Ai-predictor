"""Controlled forecast-to-observation matching and model evaluation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import threading
from typing import Any

from weather.api import WeatherAPIError
from weather.data_collector import WeatherDataCollector, WeatherDataStore
from weather.evaluator import grouped_precipitation_metrics, grouped_regression_metrics
from weather.preprocessing import numeric
from weather.predictor import coordinate_key
from weather.trainer import BiasCorrectionTrainer, PrecipitationCalibrationTrainer


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if not path.exists():
        return records
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in {path} line {line_number}") from exc
            if isinstance(record, dict):
                records.append(record)
    return records


def _place_key(location: Any) -> str | None:
    """Coordinates rounded to 4 decimals, so 31.20176 and 31.2018 are one place."""
    if not isinstance(location, dict):
        return None
    try:
        return coordinate_key(location["latitude"], location["longitude"])
    except (KeyError, TypeError, ValueError):
        return None


def _index_observations(
    historical_records: list[dict[str, Any]], field: str
) -> dict[tuple[str, str], float]:
    """Map (place, valid time) to an archive value, skipping missing numbers."""
    observations: dict[tuple[str, str], float] = {}
    for record in historical_records:
        place = _place_key(record.get("location"))
        hourly = record.get("hourly", {})
        if place is None or not isinstance(hourly, dict):
            continue
        times, values = hourly.get("time", []), hourly.get(field, [])
        if not isinstance(times, list) or not isinstance(values, list):
            continue
        for valid_time, raw in zip(times, values):
            value = numeric(raw)
            if value is not None:
                observations[(place, str(valid_time))] = value
    return observations


def _forecast_series(record: dict[str, Any], field: str) -> tuple[Any, ...] | None:
    """Common unpacking of one stored forecast record, or None if unusable."""
    location, hourly = record.get("location", {}), record.get("hourly", {})
    place = _place_key(location)
    if place is None or not isinstance(hourly, dict):
        return None
    times, values = hourly.get("time", []), hourly.get(field, [])
    if not isinstance(times, list) or not isinstance(values, list):
        return None
    historical_series = record.get("record_type") == "historical_provider_forecast"
    issue_time = (
        record.get("issue_time")
        if historical_series
        else record.get("issue_time", record.get("retrieved_at"))
    )
    horizon_of = lambda valid_time: (  # noqa: E731
        "historical archive series"
        if historical_series
        else _hours_between(issue_time, valid_time, record.get("utc_offset_seconds", 0))
    )
    model_version = (
        "Open-Meteo historical forecast archive"
        if historical_series
        else "Open-Meteo provider forecast"
    )
    return location, place, times, values, issue_time, horizon_of, model_version


def match_temperature_pairs(
    forecast_records: list[dict[str, Any]], historical_records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Match only exact valid times and places against archive values."""
    observations = _index_observations(historical_records, "temperature_2m")
    pairs: list[dict[str, Any]] = []
    for record in forecast_records:
        series = _forecast_series(record, "temperature_2m")
        if series is None:
            continue
        location, place, times, temps, issue_time, horizon_of, model_version = series
        for valid_time, predicted in zip(times, temps):
            actual = observations.get((place, str(valid_time)))
            prediction = numeric(predicted)
            if actual is None or prediction is None:
                continue
            pairs.append(
                {
                    "location": location.get("name", place),
                    "horizon": horizon_of(valid_time),
                    "variable": "temperature",
                    "model_version": model_version,
                    "location_key": place,
                    "issue_time": issue_time,
                    "chronology_time": issue_time or str(valid_time),
                    "valid_time": valid_time,
                    "actual": actual,
                    "predicted": prediction,
                }
            )
    return pairs


def match_precipitation_pairs(
    forecast_records: list[dict[str, Any]], historical_records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Match provider precipitation probabilities to exact-time archive rainfall."""
    observations = _index_observations(historical_records, "precipitation")
    pairs: list[dict[str, Any]] = []
    for record in forecast_records:
        series = _forecast_series(record, "precipitation_probability")
        if series is None:
            continue
        location, place, times, probabilities, issue_time, horizon_of, model_version = series
        for valid_time, probability_percent in zip(times, probabilities):
            actual = observations.get((place, str(valid_time)))
            probability = numeric(probability_percent)
            if actual is None or probability is None or not 0 <= probability <= 100:
                continue
            pairs.append(
                {
                    "location": location.get("name", place),
                    "horizon": horizon_of(valid_time),
                    "variable": "precipitation",
                    "model_version": model_version,
                    "issue_time": issue_time,
                    "location_key": place,
                    "valid_time": valid_time,
                    "actual": actual,
                    "probability": probability / 100,
                }
            )
    return pairs


def match_daily_precipitation_pairs(
    forecast_records: list[dict[str, Any]], historical_records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Match each day's maximum rain chance to whether archive rain occurred."""
    observed_hours: dict[tuple[str, str], list[float]] = {}
    for record in historical_records:
        place = _place_key(record.get("location"))
        hourly = record.get("hourly", {})
        if place is None or not isinstance(hourly, dict):
            continue
        times, values = hourly.get("time", []), hourly.get("precipitation", [])
        if not isinstance(times, list) or not isinstance(values, list):
            continue
        for valid_time, raw in zip(times, values):
            amount = numeric(raw)
            if amount is None:
                continue
            key = (place, str(valid_time)[:10])
            observed_hours.setdefault(key, []).append(amount)
    observations = {
        key: any(amount > 0 for amount in amounts)
        for key, amounts in observed_hours.items()
        if len(amounts) >= 18
    }

    pairs: list[dict[str, Any]] = []
    for record in forecast_records:
        series = _forecast_series(record, "precipitation_probability")
        if series is None:
            continue
        location, place, times, probabilities, issue_time, horizon_of, model_version = series
        daily_probabilities: dict[str, float] = {}
        probability_hours: dict[str, int] = {}
        for valid_time, probability_percent in zip(times, probabilities):
            probability = numeric(probability_percent)
            if probability is None or not 0 <= probability <= 100:
                continue
            day = str(valid_time)[:10]
            daily_probabilities[day] = max(daily_probabilities.get(day, 0), probability)
            probability_hours[day] = probability_hours.get(day, 0) + 1
        for day, probability in daily_probabilities.items():
            key = (place, day)
            if key not in observations or probability_hours[day] < 18:
                continue
            pairs.append(
                {
                    "location": location.get("name", place),
                    "horizon": horizon_of(day),
                    "variable": "precipitation_daily",
                    "model_version": model_version,
                    "location_key": place,
                    "issue_time": issue_time,
                    "chronology_time": issue_time or day,
                    "valid_time": day,
                    "actual": float(observations[key]),
                    "probability": probability / 100,
                }
            )
    return pairs


def _hours_between(issue_time: Any, valid_time: Any, offset_seconds: Any = 0) -> str:
    try:
        issue = datetime.fromisoformat(str(issue_time).replace("Z", "+00:00"))
        valid = datetime.fromisoformat(str(valid_time))
        offset = int(offset_seconds)
        if issue.tzinfo is None:
            issue = issue.replace(tzinfo=timezone.utc)
        local_issue = issue.astimezone(timezone(timedelta(seconds=offset))).replace(tzinfo=None)
        if valid.tzinfo is not None:
            valid = valid.astimezone(timezone(timedelta(seconds=offset))).replace(tzinfo=None)
        delta = (valid - local_issue).total_seconds() / 3600
        return f"{max(0, int(delta))}h"
    except (TypeError, ValueError):
        return "unknown"


class WeatherLearningPipeline:
    """Evaluate provider forecasts against matching historical archive values."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        trainer: BiasCorrectionTrainer | None = None,
        precipitation_trainer: PrecipitationCalibrationTrainer | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir else Path(__file__).resolve().parents[1] / "data"
        self.trainer = trainer or BiasCorrectionTrainer(minimum_distinct_days=7)
        self.precipitation_trainer = (
            precipitation_trainer or PrecipitationCalibrationTrainer()
        )

    def evaluate_available(self) -> dict[str, Any]:
        forecasts = _read_jsonl(self.data_dir / "forecasts" / "forecasts.jsonl")
        forecasts.extend(
            _read_jsonl(
                self.data_dir / "historical_forecasts" / "historical_forecasts.jsonl"
            )
        )
        historical = _read_jsonl(self.data_dir / "historical" / "historical.jsonl")
        found_temperature = match_temperature_pairs(forecasts, historical)
        found_precipitation = match_precipitation_pairs(forecasts, historical)
        found_daily_precipitation = match_daily_precipitation_pairs(
            forecasts, historical
        )
        ledger = self.data_dir / "evaluated_pairs.jsonl"
        previous = _read_jsonl(ledger)

        def identity(pair: dict[str, Any]) -> tuple[str, str, str, str]:
            return (
                str(pair.get("variable")),
                str(pair.get("location_key", pair.get("location"))),
                str(pair.get("issue_time")),
                str(pair.get("valid_time")),
            )

        known = {identity(pair) for pair in previous}
        new_pairs = [
            pair
            for pair in found_temperature + found_precipitation + found_daily_precipitation
            if identity(pair) not in known
        ]
        if not new_pairs:
            return {
                "matched_pairs": 0,
                "evaluated_pairs": len(previous),
                "trained": False,
            }
        with ledger.open("a", encoding="utf-8", newline="\n") as stream:
            for pair in new_pairs:
                stream.write(json.dumps(pair, ensure_ascii=False, sort_keys=True) + "\n")

        all_pairs = previous + new_pairs
        pairs = [pair for pair in all_pairs if pair.get("variable") == "temperature"]
        daily_precipitation_pairs = [
            pair for pair in all_pairs if pair.get("variable") == "precipitation_daily"
        ]
        new_temperature = [pair for pair in new_pairs if pair.get("variable") == "temperature"]
        new_precipitation = [
            pair for pair in new_pairs
            if str(pair.get("variable", "")).startswith("precipitation")
        ]
        grouped = grouped_regression_metrics(new_temperature) if new_temperature else []
        grouped.extend(
            grouped_precipitation_metrics(new_precipitation) if new_precipitation else []
        )
        metric_path = self.data_dir / "model_metrics.json"
        metrics_data: dict[str, Any] = {"version": 1, "metrics": []}
        if metric_path.exists():
            with metric_path.open("r", encoding="utf-8") as stream:
                current = json.load(stream)
            if not isinstance(current, dict) or not isinstance(current.get("metrics"), list):
                raise ValueError(f"Unexpected metrics data format in {metric_path}")
            metrics_data = current
        metrics_data["metrics"].append(
            {
                "evaluated_at": datetime.now(timezone.utc).isoformat(),
                "matched_pairs": len(new_pairs),
                "results": grouped,
            }
        )
        temporary = metric_path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(metrics_data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(metric_path)
        by_location: dict[str, list[dict[str, Any]]] = {}
        for pair in pairs:
            by_location.setdefault(str(pair["location_key"]), []).append(pair)
        training = [
            {
                "location_key": location_key,
                **self.trainer.train_and_promote(
                    location_pairs, location_key=location_key
                ),
            }
            for location_key, location_pairs in by_location.items()
        ]
        precipitation_by_location: dict[str, list[dict[str, Any]]] = {}
        for pair in daily_precipitation_pairs:
            precipitation_by_location.setdefault(
                str(pair["location_key"]), []
            ).append(pair)
        precipitation_training = [
            {
                "location_key": location_key,
                **self.precipitation_trainer.train_and_promote(
                    location_pairs, location_key=location_key
                ),
            }
            for location_key, location_pairs in precipitation_by_location.items()
        ]
        return {
            "matched_pairs": len(new_pairs),
            "evaluated_pairs": len(all_pairs),
            "metrics": grouped,
            "training": training,
            "precipitation_training": precipitation_training,
        }


class ScheduledWeatherLearner:
    """Collect forecasts and archive matches automatically while the app runs."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        collector: WeatherDataCollector | None = None,
        pipeline: WeatherLearningPipeline | None = None,
        interval_seconds: int = 6 * 60 * 60,
        archive_delay_days: int = 2,
        bootstrap_days: int = 90,
    ) -> None:
        if interval_seconds < 60 or archive_delay_days < 0 or bootstrap_days < 30:
            raise ValueError(
                "learning interval must be >= 60 seconds, archive delay non-negative, and bootstrap >= 30 days"
            )
        self.data_dir = Path(data_dir) if data_dir else Path(__file__).resolve().parents[1] / "data"
        store = WeatherDataStore(self.data_dir)
        self.collector = collector or WeatherDataCollector(store=store)
        self.pipeline = pipeline or WeatherLearningPipeline(self.data_dir)
        self.interval_seconds = interval_seconds
        self.archive_delay_days = archive_delay_days
        self.bootstrap_days = bootstrap_days
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._cycle_lock = threading.Lock()

    def start(self) -> None:
        """Start one daemon worker; a cycle runs immediately, then on schedule."""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="weathermind-learning", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Request shutdown and wait briefly for the current network call to finish."""
        self._stop.set()
        self._wake.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=max(0.0, timeout))

    def _run(self) -> None:
        while not self._stop.is_set():
            self.run_once()
            # Sleep until the next scheduled cycle, or until request_run()/stop().
            self._wake.wait(self.interval_seconds)
            self._wake.clear()

    def request_run(self) -> None:
        """Ask the background worker to start a cycle now (e.g. a new city appeared)."""
        self._wake.set()

    def run_once(self) -> dict[str, Any]:
        """Run one observable collection/evaluation cycle."""
        if not self._cycle_lock.acquire(blocking=False):
            return {"running": True}
        errors: list[str] = []
        forecast_count = 0
        archive_count = 0
        bootstrap_count = 0
        try:
            locations = self.collector.store.registered_locations()
            previous = self.read_status()
            self._save_status(
                {
                    "state": "running",
                    "checked_at": datetime.now(timezone.utc).isoformat(),
                    "monitored_locations": len(locations),
                    "forecasts_collected": 0,
                    "archive_days_collected": 0,
                    "historical_bootstraps": 0,
                    "evaluation": previous.get("evaluation", {}),
                    "errors": [],
                    "next_check_seconds": self.interval_seconds,
                }
            )
            for location in locations:
                try:
                    self.collector.collect_forecast_at(location, days=7)
                    forecast_count += 1
                except (WeatherAPIError, ValueError, OSError) as exc:
                    errors.append(f"{location.get('name', 'location')}: {exc}")
                try:
                    if self._bootstrap_location(location):
                        bootstrap_count += 1
                except (WeatherAPIError, ValueError, OSError) as exc:
                    errors.append(f"{location.get('name', 'location')} historical bootstrap: {exc}")
            archive_count, archive_errors = self._collect_completed_archives()
            errors.extend(archive_errors)
            evaluation = self.pipeline.evaluate_available()
            status = self._save_status(
                {
                    "state": "error" if errors else "running",
                    "checked_at": datetime.now(timezone.utc).isoformat(),
                    "monitored_locations": len(locations),
                    "forecasts_collected": forecast_count,
                    "archive_days_collected": archive_count,
                    "historical_bootstraps": bootstrap_count,
                    "evaluation": evaluation,
                    "errors": errors,
                    "next_check_seconds": self.interval_seconds,
                }
            )
            return status
        except (ValueError, OSError) as exc:
            return self._save_status(
                {
                    "state": "error",
                    "checked_at": datetime.now(timezone.utc).isoformat(),
                    "error": str(exc),
                    "errors": errors,
                    "next_check_seconds": self.interval_seconds,
                }
            )
        finally:
            self._cycle_lock.release()

    def _bootstrap_location(self, location: dict[str, Any]) -> bool:
        """Backfill historical provider forecasts and archive values once per city."""
        key = coordinate_key(location["latitude"], location["longitude"])
        path = self.data_dir / "bootstrap_status.json"
        progress: dict[str, Any] = {"version": 1, "locations": {}}
        if path.exists():
            with path.open("r", encoding="utf-8") as stream:
                progress = json.load(stream)
            if not isinstance(progress, dict) or not isinstance(progress.get("locations"), dict):
                raise ValueError(f"Unexpected bootstrap status format in {path}")
        if key in progress["locations"]:
            return False
        end = datetime.now(timezone.utc).date() - timedelta(
            days=max(self.archive_delay_days, 5)
        )
        start = end - timedelta(days=self.bootstrap_days - 1)
        start_text, end_text = start.isoformat(), end.isoformat()
        _place, forecast_payload = self.collector.collect_historical_forecast_at(
            location, start_text, end_text
        )
        self.collector.collect_historical_at(location, start_text, end_text)
        progress["locations"][key] = {
            "name": location.get("name"),
            "start_date": start_text,
            "end_date": end_text,
            "forecast_hours": len(forecast_payload.get("hourly", {}).get("time", [])),
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(progress, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(path)
        return True

    def _collect_completed_archives(self) -> tuple[int, list[str]]:
        forecast_path = self.data_dir / "forecasts" / "forecasts.jsonl"
        historical_path = self.data_dir / "historical" / "historical.jsonl"
        forecasts = _read_jsonl(forecast_path)
        history = _read_jsonl(historical_path)
        archived: set[tuple[str, str, str]] = set()
        for record in history:
            location, hourly = record.get("location", {}), record.get("hourly", {})
            if not isinstance(location, dict) or not isinstance(hourly, dict):
                continue
            temperatures = hourly.get("temperature_2m", [])
            if not isinstance(temperatures, list):
                continue
            for index, valid_time in enumerate(hourly.get("time", [])):
                if index < len(temperatures) and numeric(temperatures[index]) is not None:
                    archived.add(
                        (
                            str(location.get("latitude")),
                            str(location.get("longitude")),
                            str(valid_time)[:10],
                        )
                    )
        requested: dict[tuple[str, str], tuple[dict[str, Any], set[str]]] = {}
        errors: list[str] = []
        for record in forecasts:
            location, hourly = record.get("location", {}), record.get("hourly", {})
            if not isinstance(location, dict) or not isinstance(hourly, dict):
                continue
            try:
                latitude, longitude = float(location["latitude"]), float(location["longitude"])
                offset = int(record.get("utc_offset_seconds", 0))
            except (KeyError, TypeError, ValueError):
                continue
            identity = (str(location["latitude"]), str(location["longitude"]))
            local_cutoff = (
                datetime.now(timezone.utc) + timedelta(seconds=offset)
            ).date() - timedelta(days=self.archive_delay_days)
            _stored_location, dates = requested.setdefault(identity, (location, set()))
            for valid_time in hourly.get("time", []):
                try:
                    valid_date = datetime.fromisoformat(str(valid_time)).date()
                except ValueError:
                    continue
                date_text = valid_date.isoformat()
                if valid_date <= local_cutoff and (
                    identity[0], identity[1], date_text
                ) not in archived:
                    dates.add(date_text)
        count = 0
        for location, dates in requested.values():
            for date_text in sorted(dates)[:7]:
                try:
                    self.collector.collect_historical_at(location, date_text, date_text)
                    count += 1
                except (WeatherAPIError, ValueError, OSError) as exc:
                    errors.append(f"{location.get('name', 'location')} {date_text}: {exc}")
        return count, errors

    def _save_status(self, status: dict[str, Any]) -> dict[str, Any]:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self.data_dir / "learning_status.json"
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(status, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(path)
        return status

    def read_status(self) -> dict[str, Any]:
        """Return the last saved scheduler status for the desktop dashboard."""
        path = self.data_dir / "learning_status.json"
        if not path.exists():
            return {
                "state": "waiting",
                "monitored_locations": 0,
                "forecasts_collected": 0,
                "archive_days_collected": 0,
                "evaluation": {"evaluated_pairs": 0},
            }
        with path.open("r", encoding="utf-8") as stream:
            status = json.load(stream)
        if not isinstance(status, dict):
            raise ValueError(f"Unexpected learning status format in {path}")
        return status
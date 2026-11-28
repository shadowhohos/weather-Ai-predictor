"""Structured, append-only weather storage with deduplication."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import threading
from typing import Any
import uuid

from weather.api import OpenMeteoClient
from weather.preprocessing import numeric

_STORE_LOCK = threading.RLock()


class WeatherDataStore:
    """Keep predictions and current/archive data in separate JSONL files."""

    def __init__(self, data_dir: Path | str | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else Path(__file__).resolve().parents[1] / "data"

    def _write_unique(self, subdirectory: str, filename: str, record: dict[str, Any], key: str) -> bool:
        with _STORE_LOCK:
            folder = self.data_dir / subdirectory
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / filename
            existing: set[str] = set()
            if path.exists():
                with path.open("r", encoding="utf-8") as stream:
                    for line_number, line in enumerate(stream, 1):
                        try:
                            old = json.loads(line)
                        except json.JSONDecodeError as exc:
                            raise ValueError(
                                f"Invalid JSON in {path} line {line_number}"
                            ) from exc
                        if isinstance(old, dict) and old.get("_dedupe_key"):
                            existing.add(str(old["_dedupe_key"]))
            if key in existing:
                return False
            persisted = dict(record)
            persisted["_dedupe_key"] = key
            with path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(persisted, ensure_ascii=False, sort_keys=True) + "\n")
            return True

    def register_location(self, location: dict[str, Any]) -> None:
        """Persist locations the user has asked the app to monitor."""
        try:
            latitude = float(location["latitude"])
            longitude = float(location["longitude"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("location must include valid coordinates") from exc
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("location coordinates are out of range")
        normalized = {
            "name": str(location.get("name") or f"{latitude:.4f}, {longitude:.4f}"),
            "latitude": latitude,
            "longitude": longitude,
            "country": location.get("country"),
            "timezone": location.get("timezone"),
        }
        registry_path = self.data_dir / "locations.json"
        with _STORE_LOCK:
            registry_path.parent.mkdir(parents=True, exist_ok=True)
            registry: dict[str, Any] = {"version": 1, "locations": []}
            if registry_path.exists():
                with registry_path.open("r", encoding="utf-8") as stream:
                    existing = json.load(stream)
                if not isinstance(existing, dict) or not isinstance(existing.get("locations"), list):
                    raise ValueError(f"Unexpected locations data format in {registry_path}")
                registry = existing
            locations = registry["locations"]
            identity = (round(latitude, 4), round(longitude, 4))
            for index, previous in enumerate(locations):
                if isinstance(previous, dict) and (
                    round(float(previous.get("latitude", 999)), 4),
                    round(float(previous.get("longitude", 999)), 4),
                ) == identity:
                    locations[index] = normalized
                    break
            else:
                locations.append(normalized)
            temporary = registry_path.with_suffix(".json.tmp")
            with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                json.dump(registry, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            temporary.replace(registry_path)

    def registered_locations(self) -> list[dict[str, Any]]:
        """Return persisted user-selected locations for scheduled learning."""
        path = self.data_dir / "locations.json"
        if not path.exists():
            return []
        with _STORE_LOCK, path.open("r", encoding="utf-8") as stream:
            registry = json.load(stream)
        if not isinstance(registry, dict) or not isinstance(registry.get("locations"), list):
            raise ValueError(f"Unexpected locations data format in {path}")
        return [entry for entry in registry["locations"] if isinstance(entry, dict)]

    def save_forecast(self, payload: dict[str, Any], location: dict[str, Any]) -> bool:
        """Store the provider forecast separately from any actual conditions."""
        forecast_payload = {key: value for key, value in payload.items() if key != "current"}
        record = {"location": location, **forecast_payload}
        key = "|".join(
            str(value)
            for value in (
                "forecast",
                location.get("latitude"),
                location.get("longitude"),
                forecast_payload.get("retrieved_at"),
            )
        )
        return self._write_unique("forecasts", "forecasts.jsonl", record, key)

    def save_observation(self, payload: dict[str, Any], location: dict[str, Any]) -> bool:
        """Store provider current conditions, explicitly not a station observation."""
        record = {"location": location, **payload}
        key = "|".join(
            str(value)
            for value in (
                payload.get("record_type", "observation"),
                location.get("latitude"),
                location.get("longitude"),
                payload.get("retrieved_at"),
            )
        )
        return self._write_unique("observations", "observations.jsonl", record, key)

    def save_historical(self, payload: dict[str, Any], location: dict[str, Any]) -> bool:
        record = {"location": location, **payload}
        key = "|".join(
            str(value)
            for value in (
                "historical",
                location.get("latitude"),
                location.get("longitude"),
                payload.get("hourly", {}).get("time", [None])[0],
                payload.get("hourly", {}).get("time", [None])[-1],
            )
        )
        return self._write_unique("historical", "historical.jsonl", record, key)

    def save_historical_forecast(
        self, payload: dict[str, Any], location: dict[str, Any]
    ) -> bool:
        """Store archived model forecasts apart from archive observations."""
        times = payload.get("hourly", {}).get("time", [])
        if not isinstance(times, list) or not times:
            raise ValueError("historical forecast must contain hourly timestamps")
        record = {"location": location, **payload}
        key = "|".join(
            str(value)
            for value in (
                "historical_forecast",
                location.get("latitude"),
                location.get("longitude"),
                times[0],
                times[-1],
            )
        )
        return self._write_unique(
            "historical_forecasts", "historical_forecasts.jsonl", record, key
        )

    def add_unverified_candidate(self, text: str, data_dir: Path | str | None = None) -> str:
        """Keep user claims pending validation rather than treating them as facts."""
        root = Path(data_dir) if data_dir else self.data_dir
        root.mkdir(parents=True, exist_ok=True)
        path = root / "pending.json"
        entries: list[dict[str, Any]] = []
        if path.exists():
            with path.open("r", encoding="utf-8") as stream:
                current = json.load(stream)
            if isinstance(current, list):
                entries = current
            elif isinstance(current, dict) and isinstance(current.get("entries"), list):
                entries = current["entries"]
            else:
                raise ValueError(f"Unexpected pending data format in {path}")
        candidate_id = str(uuid.uuid4())
        entries.append(
            {
                "id": candidate_id,
                "text": text,
                "status": "unverified",
                "submitted_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(entries, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(path)
        return candidate_id


class WeatherDataCollector:
    """Orchestrate provider retrieval and persistent collection."""

    def __init__(
        self,
        client: OpenMeteoClient | None = None,
        store: WeatherDataStore | None = None,
        persist: bool = True,
    ) -> None:
        self.client = client or OpenMeteoClient()
        self.store = store or WeatherDataStore()
        self.persist = persist

    def collect_forecast(self, place_name: str, days: int = 7) -> tuple[dict[str, Any], dict[str, Any]]:
        location = self.client.geocode(place_name)
        return self.collect_forecast_at(location, days)

    def collect_forecast_at(
        self, location: dict[str, Any], days: int = 7
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Fetch and store forecast for known coordinates without geocoding again."""
        payload = self.client.forecast(location["latitude"], location["longitude"], days)
        current = payload["current"]
        current_record = {
            "record_type": "provider_current_conditions",
            "source": payload["source"],
            "retrieved_at": payload["retrieved_at"],
            "timezone": payload.get("timezone"),
            "current": current,
        }
        if self.persist:
            self.store.save_forecast(payload, location)
            self.store.save_observation(current_record, location)
            self.store.register_location(location)
        return location, payload

    def collect_historical(
        self, place_name: str, start_date: str, end_date: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        location = self.client.geocode(place_name)
        return self.collect_historical_at(location, start_date, end_date)

    def collect_historical_at(
        self, location: dict[str, Any], start_date: str, end_date: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Retrieve archive history for coordinates already stored by the app."""
        payload = self.client.historical(
            location["latitude"], location["longitude"], start_date, end_date
        )
        # Days the archive has not filled in yet come back empty. Storing them would
        # make the dedupe key block the real values when they become available.
        temperatures = payload.get("hourly", {}).get("temperature_2m", [])
        has_values = isinstance(temperatures, list) and any(
            numeric(value) is not None for value in temperatures
        )
        if self.persist and has_values:
            self.store.save_historical(payload, location)
            self.store.register_location(location)
        return location, payload

    def collect_historical_forecast_at(
        self, location: dict[str, Any], start_date: str, end_date: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Retrieve and persist the provider's archived forecast model series."""
        payload = self.client.historical_forecast(
            location["latitude"], location["longitude"], start_date, end_date
        )
        if self.persist:
            self.store.save_historical_forecast(payload, location)
            self.store.register_location(location)
        return location, payload
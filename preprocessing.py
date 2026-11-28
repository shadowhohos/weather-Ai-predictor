"""Validation and conversion helpers for provider weather payloads."""

from __future__ import annotations

from datetime import datetime
from math import isfinite
from typing import Any


def numeric(value: Any) -> float | None:
    """Convert finite numeric values, rejecting booleans and malformed values."""
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if isfinite(result) else None


def validate_series(series: Any, name: str) -> list[Any]:
    """Require a provider time series to be a list when it is present."""
    if not isinstance(series, list):
        raise ValueError(f"{name} must be a list")
    return series


def hourly_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Transform aligned hourly fields into validated timestamped records."""
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise ValueError("payload is missing an hourly object")
    times = validate_series(hourly.get("time"), "hourly.time")
    fields = {key: value for key, value in hourly.items() if key != "time"}
    for key, values in fields.items():
        validate_series(values, f"hourly.{key}")
        if len(values) != len(times):
            raise ValueError(f"hourly.{key} length does not match hourly.time")
    rows: list[dict[str, Any]] = []
    for index, timestamp in enumerate(times):
        try:
            datetime.fromisoformat(str(timestamp))
        except ValueError as exc:
            raise ValueError(f"invalid hourly timestamp: {timestamp!r}") from exc
        row: dict[str, Any] = {"time": timestamp}
        for key, values in fields.items():
            row[key] = numeric(values[index])
        rows.append(row)
    return rows


def chronological_split(
    rows: list[dict[str, Any]], train_fraction: float = 0.6, validation_fraction: float = 0.2
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Split ordered records without mixing later timestamps into earlier sets."""
    if not 0 < train_fraction < 1 or not 0 < validation_fraction < 1:
        raise ValueError("split fractions must be between zero and one")
    if train_fraction + validation_fraction >= 1:
        raise ValueError("train and validation fractions must sum to less than one")
    def timestamp(row: dict[str, Any]) -> str:
        value = row.get("time", row.get("issue_time"))
        if value is None:
            raise ValueError("each row must contain time or issue_time")
        return str(value)

    ordered = sorted(rows, key=timestamp)
    train_end = int(len(ordered) * train_fraction)
    validation_end = train_end + int(len(ordered) * validation_fraction)
    return ordered[:train_end], ordered[train_end:validation_end], ordered[validation_end:]
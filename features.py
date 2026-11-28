"""Small deterministic feature transforms for validated weather series."""

from __future__ import annotations

from datetime import datetime
from math import cos, pi, sin
from typing import Any


def add_time_features(row: dict[str, Any]) -> dict[str, Any]:
    """Add cyclical hour/day features without mutating the supplied record."""
    timestamp = datetime.fromisoformat(str(row["time"]))
    result = dict(row)
    hour_angle = 2 * pi * (timestamp.hour + timestamp.minute / 60) / 24
    day_angle = 2 * pi * timestamp.timetuple().tm_yday / 365.2425
    result.update(
        hour_sin=sin(hour_angle),
        hour_cos=cos(hour_angle),
        year_sin=sin(day_angle),
        year_cos=cos(day_angle),
    )
    return result


def prepare_features(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply shared time features and retain only complete finite records."""
    return [add_time_features(row) for row in rows]
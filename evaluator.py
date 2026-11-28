"""Forecast scoring helpers for continuous learning and reporting."""

from __future__ import annotations

from collections import defaultdict
from math import sqrt
from typing import Any


def _finite_pairs(actual: list[Any], predicted: list[Any]) -> list[tuple[float, float]]:
    if len(actual) != len(predicted):
        raise ValueError("actual and predicted series must have equal lengths")
    pairs: list[tuple[float, float]] = []
    for observed, estimate in zip(actual, predicted):
        try:
            a, p = float(observed), float(estimate)
        except (TypeError, ValueError):
            continue
        if a == a and p == p and abs(a) != float("inf") and abs(p) != float("inf"):
            pairs.append((a, p))
    return pairs


def regression_metrics(actual: list[Any], predicted: list[Any]) -> dict[str, float | int]:
    """Return MAE, RMSE, and paired sample count."""
    pairs = _finite_pairs(actual, predicted)
    if not pairs:
        raise ValueError("at least one finite actual/predicted pair is required")
    errors = [prediction - observation for observation, prediction in pairs]
    return {
        "count": len(pairs),
        "mae": sum(abs(error) for error in errors) / len(errors),
        "rmse": sqrt(sum(error * error for error in errors) / len(errors)),
    }


def precipitation_metrics(
    actual: list[Any], probabilities: list[Any], threshold: float = 0.5
) -> dict[str, float | int]:
    """Calculate Brier score, precision, and recall from probabilities [0, 1]."""
    pairs = _finite_pairs(actual, probabilities)
    if not pairs:
        raise ValueError("at least one finite precipitation pair is required")
    if any(not 0 <= probability <= 1 for _, probability in pairs):
        raise ValueError("precipitation probabilities must be in [0, 1]")
    truth = [observation > 0 for observation, _ in pairs]
    predicted = [probability >= threshold for _, probability in pairs]
    true_positive = sum(a and p for a, p in zip(truth, predicted))
    false_positive = sum(not a and p for a, p in zip(truth, predicted))
    false_negative = sum(a and not p for a, p in zip(truth, predicted))
    return {
        "count": len(pairs),
        "brier_score": sum((int(a) - p) ** 2 for a, (_, p) in zip(truth, pairs)) / len(pairs),
        "precision": true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0,
        "recall": true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0,
    }


def grouped_regression_metrics(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Evaluate independently by location, horizon, variable, and model version."""
    groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        group = (
            str(record.get("location", "unknown")),
            str(record.get("horizon", "unknown")),
            str(record.get("variable", "unknown")),
            str(record.get("model_version", "provider-baseline")),
        )
        groups[group].append(record)
    results = []
    for (location, horizon, variable, version), rows in groups.items():
        metrics = regression_metrics(
            [row.get("actual") for row in rows], [row.get("predicted") for row in rows]
        )
        results.append(
            {
                "location": location,
                "horizon": horizon,
                "variable": variable,
                "model_version": version,
                **metrics,
            }
        )
    return results


def grouped_precipitation_metrics(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Score precipitation probabilities by location, horizon, and model version."""
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        group = (
            str(record.get("location", "unknown")),
            str(record.get("horizon", "unknown")),
            str(record.get("model_version", "provider-baseline")),
        )
        groups[group].append(record)
    results = []
    for (location, horizon, version), rows in groups.items():
        metrics = precipitation_metrics(
            [row.get("actual") for row in rows],
            [row.get("probability") for row in rows],
        )
        results.append(
            {
                "location": location,
                "horizon": horizon,
                "variable": "precipitation",
                "model_version": version,
                **metrics,
            }
        )
    return results
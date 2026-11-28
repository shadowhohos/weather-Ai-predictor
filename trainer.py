"""Chronological, conservative training for simple local bias correction."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from math import isfinite
from pathlib import Path
from typing import Any

from weather.evaluator import regression_metrics
from weather.preprocessing import chronological_split
from weather.predictor import (
    bias_for_hour,
    hour_of_time,
    load_precipitation_model,
    load_temperature_model,
    precipitation_model_path_for_key,
    temperature_model_path_for_key,
)


def _distinct_days(rows: list[dict[str, Any]]) -> int:
    """Number of different valid dates; correlated hours of one day count once."""
    return len(
        {
            str(row.get("valid_time") or row.get("time") or "")[:10]
            for row in rows
            if row.get("valid_time") or row.get("time")
        }
    )


class BiasCorrectionTrainer:
    """Train a forecast-bias correction only when chronological validation improves.

    Two candidates are fitted on the oldest 60% of pairs: one constant bias and,
    when there are enough distinct days, a shrunk hour-of-day bias. The better one
    on the next 20% must beat the existing model, and must not be worse on the
    newest 20% (a held-out period the choice was never tuned on).
    """

    def __init__(
        self,
        model_dir: Path | str | None = None,
        minimum_samples: int = 30,
        minimum_distinct_days: int = 1,
        minimum_days_for_hourly: int = 7,
        shrinkage: float = 5.0,
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir else Path(__file__).resolve().parents[1] / "models" / "weather_model"
        self.minimum_samples = minimum_samples
        self.minimum_distinct_days = minimum_distinct_days
        self.minimum_days_for_hourly = minimum_days_for_hourly
        self.shrinkage = shrinkage

    def _hourly_bias(self, train: list[dict[str, Any]], global_bias: float) -> list[float] | None:
        """Per-hour mean error, pulled toward the global mean when an hour has few samples."""
        if _distinct_days(train) < self.minimum_days_for_hourly:
            return None
        sums = [0.0] * 24
        counts = [0] * 24
        for row in train:
            hour = hour_of_time(row.get("valid_time"))
            if hour is None:
                return None
            sums[hour] += float(row["predicted"]) - float(row["actual"])
            counts[hour] += 1
        k = self.shrinkage
        return [(sums[h] + k * global_bias) / (counts[h] + k) for h in range(24)]

    @staticmethod
    def _mae(rows: list[dict[str, Any]], model: dict[str, Any]) -> dict[str, float | int]:
        corrected = [
            float(row["predicted"]) - bias_for_hour(model, hour_of_time(row.get("valid_time")))
            for row in rows
        ]
        return regression_metrics([row["actual"] for row in rows], corrected)

    def _load_existing(self, model_path: Path, variable: str, location_key: str | None) -> dict[str, Any]:
        if variable == "temperature":
            existing_model = load_temperature_model(model_path)
            if existing_model is None:
                return {"bias": 0.0}
            if location_key and existing_model.get("location_key") != location_key:
                raise ValueError(f"Existing model in {model_path} is invalid")
            return {
                "bias": float(existing_model["bias"]),
                "hourly_bias": existing_model.get("hourly_bias"),
            }
        if not model_path.exists():
            return {"bias": 0.0}
        with model_path.open("r", encoding="utf-8") as stream:
            existing_model = json.load(stream)
        if (
            not isinstance(existing_model, dict)
            or existing_model.get("variable") != variable
            or (location_key and existing_model.get("location_key") != location_key)
        ):
            raise ValueError(f"Existing model in {model_path} is invalid")
        try:
            bias = float(existing_model["bias"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Existing model in {model_path} is invalid") from exc
        if not isfinite(bias):
            raise ValueError(f"Existing model in {model_path} is invalid")
        hourly = existing_model.get("hourly_bias")
        if hourly is not None and not (
            isinstance(hourly, list)
            and len(hourly) == 24
            and all(isinstance(v, (int, float)) and isfinite(v) for v in hourly)
        ):
            raise ValueError(f"Existing model in {model_path} is invalid")
        return {"bias": bias, "hourly_bias": hourly}

    def train_and_promote(
        self,
        pairs: list[dict[str, Any]],
        variable: str = "temperature",
        location_key: str | None = None,
    ) -> dict[str, Any]:
        """Return validation results and atomically promote only a better candidate."""
        if len(pairs) < self.minimum_samples:
            return {"promoted": False, "reason": "insufficient validated samples", "count": len(pairs)}
        if location_key and any(row.get("location_key") != location_key for row in pairs):
            raise ValueError("training pairs must belong to the requested location")
        ordered = [
            {
                **row,
                "time": row.get("chronology_time")
                or row.get("issue_time")
                or row.get("valid_time"),
            }
            for row in pairs
        ]
        ordered.sort(key=lambda row: str(row["time"] or ""))
        distinct_days = _distinct_days(ordered)
        if distinct_days < self.minimum_distinct_days:
            return {
                "promoted": False,
                "reason": "insufficient distinct days",
                "count": len(pairs),
                "distinct_days": distinct_days,
            }
        train, validation, test = chronological_split(
            ordered, train_fraction=0.6, validation_fraction=0.2
        )
        if not train or not validation:
            return {"promoted": False, "reason": "insufficient chronological split"}

        global_bias = sum(float(row["predicted"]) - float(row["actual"]) for row in train) / len(train)
        candidates: dict[str, dict[str, Any]] = {"scalar": {"bias": global_bias}}
        hourly = self._hourly_bias(train, global_bias)
        if hourly is not None:
            candidates["hourly"] = {"bias": global_bias, "hourly_bias": hourly}

        model_path = (
            temperature_model_path_for_key(self.model_dir, location_key)
            if location_key and variable == "temperature"
            else self.model_dir / f"{variable}_bias.json"
        )
        existing = self._load_existing(model_path, variable, location_key)
        baseline_metrics = self._mae(validation, existing)
        scored = {name: self._mae(validation, model) for name, model in candidates.items()}
        best_name = min(scored, key=lambda name: scored[name]["mae"])
        candidate_metrics = scored[best_name]
        candidate = candidates[best_name]
        if candidate_metrics["mae"] >= baseline_metrics["mae"]:
            return {
                "promoted": False,
                "reason": "candidate did not improve validation MAE",
                "baseline": baseline_metrics,
                "candidate": candidate_metrics,
            }
        test_baseline = test_candidate = None
        if len(test) >= 5:
            test_baseline = self._mae(test, existing)
            test_candidate = self._mae(test, candidate)
            if test_candidate["mae"] > test_baseline["mae"]:
                return {
                    "promoted": False,
                    "reason": "candidate was worse on the held-out recent period",
                    "baseline": baseline_metrics,
                    "candidate": candidate_metrics,
                    "test_baseline": test_baseline,
                    "test_candidate": test_candidate,
                }

        self.model_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup: Path | None = None
        if model_path.exists():
            backup = model_path.with_name(f"{model_path.stem}.{timestamp}.backup.json")
            model_path.replace(backup)
        model = {
            "model_version": f"bias-correction-{timestamp}",
            "variable": variable,
            "location_key": location_key,
            "bias": candidate["bias"],
            "hourly_bias": candidate.get("hourly_bias"),
            "training_samples": len(train),
            "validation_samples": len(validation),
            "test_samples": len(test),
            "distinct_days": distinct_days,
            "validation_baseline_mae": baseline_metrics["mae"],
            "validation_candidate_mae": candidate_metrics["mae"],
            "test_baseline_mae": test_baseline["mae"] if test_baseline else None,
            "test_candidate_mae": test_candidate["mae"] if test_candidate else None,
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "method": (
                "hour-of-day shrunk bias correction; chronological split"
                if best_name == "hourly"
                else "mean forecast bias correction; chronological split"
            ),
        }
        temporary = model_path.with_suffix(".json.tmp")
        try:
            with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                json.dump(model, stream, indent=2)
                stream.write("\n")
            temporary.replace(model_path)
        except OSError:
            if backup is not None and backup.exists() and not model_path.exists():
                backup.replace(model_path)
            raise
        return {
            "promoted": True,
            "model": model,
            "baseline": baseline_metrics,
            "candidate": candidate_metrics,
        }


class PrecipitationCalibrationTrainer:
    """Promote a rain-probability calibration only when future Brier scores improve."""

    def __init__(
        self,
        model_dir: Path | str | None = None,
        minimum_samples: int = 60,
        minimum_distinct_days: int = 7,
        shrinkage: float = 8.0,
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir else (
            Path(__file__).resolve().parents[1] / "models" / "weather_model"
        )
        self.minimum_samples = minimum_samples
        self.minimum_distinct_days = minimum_distinct_days
        self.shrinkage = shrinkage

    @staticmethod
    def _calibrate(probability: float, bins: list[float]) -> float:
        return bins[min(9, int(probability * 10))]

    @classmethod
    def _brier(
        cls, rows: list[dict[str, Any]], bins: list[float] | None = None
    ) -> dict[str, float | int]:
        scores = [
            (
                float(row["actual"])
                - (
                    cls._calibrate(float(row["probability"]), bins)
                    if bins is not None
                    else float(row["probability"])
                )
            ) ** 2
            for row in rows
        ]
        return {"count": len(scores), "brier_score": sum(scores) / len(scores)}

    def _fit(self, rows: list[dict[str, Any]]) -> list[float]:
        counts = [0] * 10
        predicted_sums = [0.0] * 10
        event_sums = [0.0] * 10
        for row in rows:
            probability = float(row["probability"])
            index = min(9, int(probability * 10))
            counts[index] += 1
            predicted_sums[index] += probability
            event_sums[index] += float(row["actual"])

        weights = [count + self.shrinkage for count in counts]
        values = [
            (event_sums[index] + self.shrinkage * (
                predicted_sums[index] / counts[index]
                if counts[index]
                else (index + 0.5) / 10
            )) / weights[index]
            for index in range(10)
        ]
        blocks: list[list[float]] = []
        for index, value in enumerate(values):
            blocks.append([float(index), float(index), weights[index], value * weights[index]])
            while len(blocks) > 1:
                previous, current = blocks[-2], blocks[-1]
                if previous[3] / previous[2] <= current[3] / current[2]:
                    break
                blocks[-2:] = [[
                    previous[0],
                    current[1],
                    previous[2] + current[2],
                    previous[3] + current[3],
                ]]
        calibrated = [0.0] * 10
        for start, end, weight, total in blocks:
            for index in range(int(start), int(end) + 1):
                calibrated[index] = total / weight
        return calibrated

    def train_and_promote(
        self,
        pairs: list[dict[str, Any]],
        location_key: str,
    ) -> dict[str, Any]:
        valid = [
            row for row in pairs
            if row.get("location_key") == location_key
            and isinstance(row.get("probability"), (int, float))
            and isinstance(row.get("actual"), (int, float))
            and 0 <= float(row["probability"]) <= 1
            and float(row["actual"]) in (0.0, 1.0)
        ]
        if len(valid) < self.minimum_samples:
            return {
                "promoted": False,
                "reason": "insufficient validated samples",
                "count": len(valid),
            }
        ordered = [
            {
                **row,
                "time": row.get("chronology_time")
                or row.get("issue_time")
                or row.get("valid_time"),
            }
            for row in valid
        ]
        ordered.sort(key=lambda row: str(row["time"]))
        distinct_days = _distinct_days(ordered)
        if distinct_days < self.minimum_distinct_days:
            return {
                "promoted": False,
                "reason": "insufficient distinct days",
                "count": len(valid),
                "distinct_days": distinct_days,
            }
        train, validation, test = chronological_split(
            ordered, train_fraction=0.6, validation_fraction=0.2
        )
        if not train or not validation:
            return {"promoted": False, "reason": "insufficient chronological split"}

        candidate_bins = self._fit(train)
        model_path = precipitation_model_path_for_key(self.model_dir, location_key)
        existing = load_precipitation_model(model_path)
        baseline_bins = existing.get("calibrated_probability") if existing else None
        baseline_metrics = self._brier(validation, baseline_bins)
        candidate_metrics = self._brier(validation, candidate_bins)
        if candidate_metrics["brier_score"] >= baseline_metrics["brier_score"]:
            return {
                "promoted": False,
                "reason": "candidate did not improve validation Brier score",
                "baseline": baseline_metrics,
                "candidate": candidate_metrics,
            }
        test_baseline = test_candidate = None
        if len(test) >= 5:
            test_baseline = self._brier(test, baseline_bins)
            test_candidate = self._brier(test, candidate_bins)
            if test_candidate["brier_score"] > test_baseline["brier_score"]:
                return {
                    "promoted": False,
                    "reason": "candidate was worse on the held-out recent period",
                    "baseline": baseline_metrics,
                    "candidate": candidate_metrics,
                    "test_baseline": test_baseline,
                    "test_candidate": test_candidate,
                }

        self.model_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        if model_path.exists():
            backup = model_path.with_name(f"{model_path.stem}.{timestamp}.backup.json")
            model_path.replace(backup)
        model = {
            "model_version": f"precipitation-calibration-{timestamp}",
            "variable": "precipitation_probability",
            "location_key": location_key,
            "calibrated_probability": candidate_bins,
            "training_samples": len(train),
            "validation_samples": len(validation),
            "test_samples": len(test),
            "distinct_days": distinct_days,
            "validation_baseline_brier_score": baseline_metrics["brier_score"],
            "validation_candidate_brier_score": candidate_metrics["brier_score"],
            "test_baseline_brier_score": (
                test_baseline["brier_score"] if test_baseline else None
            ),
            "test_candidate_brier_score": (
                test_candidate["brier_score"] if test_candidate else None
            ),
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "method": "shrunk monotonic ten-bin calibration; chronological split",
        }
        temporary = model_path.with_suffix(".json.tmp")
        try:
            with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                json.dump(model, stream, indent=2)
                stream.write("\n")
            temporary.replace(model_path)
        except OSError:
            if model_path.with_name(f"{model_path.stem}.{timestamp}.backup.json").exists() and not model_path.exists():
                model_path.with_name(f"{model_path.stem}.{timestamp}.backup.json").replace(model_path)
            raise
        return {
            "promoted": True,
            "model": model,
            "baseline": baseline_metrics,
            "candidate": candidate_metrics,
        }

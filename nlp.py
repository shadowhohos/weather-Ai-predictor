"""Lightweight bilingual language, intent, location, and horizon extraction."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import re


_ARABIC = re.compile(r"[\u0600-\u06ff]")
_LOCATION_MARKER = re.compile(r"\b(?:in|for|at|between)\s+(.+)$", re.IGNORECASE)
_COMPARISON_CUE = re.compile(r"\bcompare\b|\bbetween\b|قارن|بين", re.IGNORECASE)
_AR_LOCATION_MARKER = re.compile(r"(?:في|بمدينة|مدينة|بين)\s+(.+)$")
_TRAILING = re.compile(
    r"\b(?:today|tonight|tomorrow|tmrw|this\s+week|next\s+week|this\s+weekend|"
    r"(?:for\s+the\s+next|over\s+the\s+next)\s+\d+\s+(?:days?|weeks?)|"
    r"next\s+\d+\s+(?:days?|weeks?)|for\s+\d+\s+days?|in\s+\d+\s+days?|"
    r"(?:this|next|the)\s+weekend|weekend|"
    r"please|right\s+now|currently|now|will\s+it|what\s+is|what's|"
    r"how\s+is|how's|temperature|temp|rain|raining|wind|weather|"
    r"forecast|humidity|compare|between|on|history|historical|yesterday|past)\b.*$",
    re.IGNORECASE,
)
_AR_TRAILING = re.compile(
    r"(?:النهارده|اليوم|بكرة|غدا|غدًا|الليلة|الأسبوع|هذا\s+الأسبوع|"
    r"نهاية\s+الأسبوع|خلال\s+\S+\s+أيام|"
    r"عامل\s+إيه|كيف|كام|كم|درجة|الحرارة|هتمطر|تمطر|مطر|الرياح|"
    r"الرطوبة|قارن|بين|الطقس|الجو|أمس|امبارح|تاريخي|تاريخية).*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class WeatherRequest:
    """Interpreted weather request, without attempting to guess missing data."""

    text: str
    language: str
    locations: tuple[str, ...]
    metric: str
    horizon: str
    is_comparison: bool
    history_dates: tuple[str, str] | None = None
    forecast_dates: tuple[str, str] | None = None
    forecast_days: int = 3


def detect_language(text: str) -> str:
    """Detect Arabic when Arabic script is present; otherwise use English."""
    return "ar" if _ARABIC.search(text) else "en"


def extract_locations(text: str) -> list[str]:
    """Extract place-name phrases introduced by common English or Arabic markers."""
    match = _LOCATION_MARKER.search(text) or _AR_LOCATION_MARKER.search(text)
    if not match:
        return []
    phrase = re.split(r"[?!؟.;،\n]", match.group(1), maxsplit=1)[0].strip()
    phrase = _TRAILING.sub("", phrase).strip(" \t,،؟?!.")
    phrase = _AR_TRAILING.sub("", phrase).strip(" \t,،؟?!.")
    if not _COMPARISON_CUE.search(text):
        # "Cairo, Egypt" is one place with a qualifier, not two places to compare.
        phrase = phrase.split(",", 1)[0].strip()
    pieces = re.split(
        r"\s+(?:and|&)\s+|\s+و(?=[اأإآ]ل)|،|,\s*", phrase, flags=re.IGNORECASE
    )
    return [piece.strip() for piece in pieces if piece.strip()]


def interpret(text: str) -> WeatherRequest:
    """Extract simple request features suitable for the API-backed baseline."""
    lowered = text.casefold().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    if re.search(r"\brain|raining|precipitation\b|مطر|تمطر|أمطار|امطار", lowered):
        metric = "precipitation"
    elif re.search(r"\bwind\b|رياح", lowered):
        metric = "wind"
    elif re.search(r"\bhumid\w*\b|رطوبة", lowered):
        metric = "humidity"
    elif re.search(r"\btemp(?:erature)?\b|درجة\s+الحرارة|الحرارة", lowered):
        metric = "temperature"
    else:
        metric = "weather"

    history_dates: tuple[str, str] | None = None
    forecast_dates: tuple[str, str] | None = None
    forecast_days = 3
    range_match = re.search(
        r"\bbetween\s+(\d{4}-\d{2}-\d{2})\s+and\s+(\d{4}-\d{2}-\d{2})\b",
        lowered,
    )
    date_match = re.search(r"\b(?:on|for)\s+(\d{4}-\d{2}-\d{2})\b", lowered)
    relative_days = re.search(r"\bin\s+(\d{1,2})\s+days?\b", lowered)
    requested_period = re.search(
        r"\b(?:next|coming|for\s+the\s+next|for|over\s+the\s+next|over)\s+"
        r"(\d{1,2})\s+(days?|weeks?)\b",
        lowered,
    )
    arabic_period = re.search(r"خلال\s+(\d{1,2})\s+أيام", lowered)
    now = date.today()
    if range_match:
        history_dates = (range_match.group(1), range_match.group(2))
        horizon = "historical"
    elif date_match:
        try:
            requested_date = date.fromisoformat(date_match.group(1))
        except ValueError:
            requested_date = None
        if requested_date is None:
            horizon = "current"
        elif requested_date >= now:
            forecast_dates = (requested_date.isoformat(), requested_date.isoformat())
            forecast_days = (requested_date - now).days + 1
            horizon = "forecast_date" if forecast_days <= 16 else "beyond"
        else:
            history_dates = (requested_date.isoformat(), requested_date.isoformat())
            horizon = "historical"
    elif re.search(r"\byesterday\b|أمس|امبارح", lowered):
        yesterday = (now - timedelta(days=1)).isoformat()
        history_dates = (yesterday, yesterday)
        horizon = "historical"
    elif re.search(r"\bhistory|historical|past\b|تاريخي|تاريخية", lowered):
        horizon = "historical"
    elif relative_days:
        target = now + timedelta(days=int(relative_days.group(1)))
        forecast_dates = (target.isoformat(), target.isoformat())
        forecast_days = (target - now).days + 1
        horizon = "forecast_date" if forecast_days <= 16 else "beyond"
    elif requested_period or arabic_period:
        match = requested_period or arabic_period
        amount = int(match.group(1))
        days = amount * (7 if requested_period and requested_period.group(2).startswith("week") else 1)
        forecast_days = days
        forecast_dates = (now.isoformat(), (now + timedelta(days=days - 1)).isoformat())
        if days > 16:
            horizon = "beyond"
        else:
            horizon = "period"
    elif re.search(r"\b(?:(?:this|the|next)\s+)?weekend\b|نهاية\s+الأسبوع", lowered):
        if now.weekday() == 6:
            start = end = now
        else:
            start = now + timedelta(days=(5 - now.weekday()) % 7)
            end = start + timedelta(days=1)
        forecast_dates = (start.isoformat(), end.isoformat())
        forecast_days = (end - now).days + 1
        horizon = "period"
    elif re.search(r"\btomorrow|tmrw\b|بكرة|غدا|غدًا", lowered):
        horizon = "tomorrow"
    elif re.search(r"\bnext\s+week|this\s+week\b|الأسبوع", lowered):
        horizon = "week"
        forecast_days = 8
        forecast_dates = (now.isoformat(), (now + timedelta(days=6)).isoformat())
    else:
        horizon = "current"

    locations = extract_locations(text)
    comparison = bool(re.search(r"\bcompare|between\b|قارن|بين\b", lowered)) or len(locations) > 1
    return WeatherRequest(
        text,
        detect_language(text),
        tuple(locations),
        metric,
        horizon,
        comparison,
        history_dates,
        forecast_dates,
        forecast_days,
    )
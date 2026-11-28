"""Weather-only intent validation with a replaceable classifier interface."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Protocol


class IntentClassifier(Protocol):
    """Interface for future statistical or multilingual intent classifiers."""

    def is_weather_question(self, text: str) -> bool:
        """Return whether text expresses a weather-related request."""


@dataclass(frozen=True)
class RuleIntentClassifier:
    """Small bilingual rule-based baseline; intentionally replaceable."""

    _weather_terms = re.compile(
        r"\b(weather|forecast|temperature|temp|rain|raining|precipitation|"
        r"humidity|wind|storm|thunder|cloud|sunny|climate|meteorolog\w*|"
        r"weather warning|air pressure|snow|heatwave|cold|hot|warm|"
        r"freezing|rainy|windy|wet|dry|history|historical|yesterday|past)\b",
        re.IGNORECASE,
    )
    _arabic_weather_terms = re.compile(
        r"طقس|الجو|الحرارة|درجة\s+الحرارة|تمطر|مطر|أمطار|امطار|"
        r"رطوبة|رياح|عاصفة|عواصف|سحب|غيوم|ثلج|تحذير|طقسي|مناخي|"
        r"الضغط\s+الجوي|الجو|أمس|امبارح|تاريخي|تاريخية",
        re.IGNORECASE,
    )

    def is_weather_question(self, text: str) -> bool:
        return bool(self._weather_terms.search(text) or self._arabic_weather_terms.search(text))


class DomainGuard:
    """Reject clearly out-of-domain requests without blocking weather shorthand."""

    def __init__(self, classifier: IntentClassifier | None = None) -> None:
        self.classifier = classifier or RuleIntentClassifier()

    def is_allowed(self, text: str) -> bool:
        """Return True only for a non-empty recognized weather request."""
        return bool(text.strip()) and self.classifier.is_weather_question(text)

    def rejection(self, language: str = "en") -> str:
        if language == "ar":
            return "أنا متخصص في الطقس والأرصاد الجوية فقط. اسألني عن الطقس أو التوقعات."
        return "I specialize exclusively in weather and meteorology. Ask me about conditions or forecasts."

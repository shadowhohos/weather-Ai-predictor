"""Conversation flow that learns local preferences without training a weather model."""

from __future__ import annotations

import re
from typing import Any

from chatbot.engine import WeatherChatbot
from chatbot.memory import ConversationMemory
from chatbot.nlp import detect_language, interpret


# A follow-up is only a bare time word ("and tomorrow?") or "what/how about <place>".
# Matching words like "and" or "today" anywhere let off-topic questions slip past
# the weather-only guard once a city was appended to them.
_FOLLOW_UP = re.compile(
    r"^\s*(?:and\s+|و|طيب\s+)?(?:today|tonight|tomorrow|next week|this week|"
    r"weekend|(?:the\s+)?next\s+\d+\s+(?:days?|weeks?)|"
    r"for\s+the\s+next\s+\d+\s+(?:days?|weeks?)|"
    r"in\s+\d+\s+days?|بكرة|غدا|غدًا|النهارده|اليوم|الليلة|الأسبوع|نهاية\s+الأسبوع|"
    r"خلال\s+\d+\s+أيام)\s*[?!.؟]*\s*$",
    re.IGNORECASE,
)
_WHAT_ABOUT = re.compile(
    r"^\s*(?:what|how) about\s+([^?!.\n]{1,40}?)\s*[?!.]*\s*$", re.IGNORECASE
)
_GREETING = re.compile(
    r"^(?:hi|hello|hey|good morning|good evening|thanks|thank you|"
    r"أهلا|أهلًا|مرحبا|مرحبًا|السلام عليكم|شكرا|شكرًا)[!.؟\s]*$",
    re.IGNORECASE,
)
_HOME_LOCATION = (
    re.compile(
        r"\b(?:i live in|i live at|i'm from|my home city is|my hometown is|my city is)\s+"
        r"([^?!\n]+)",
        re.IGNORECASE,
    ),
    re.compile(r"(?:أنا أعيش في|أسكن في|اسكن في|مدينتي هي)\s*([^؟?!\n]+)", re.IGNORECASE),
)
_FAHRENHEIT = re.compile(r"\b(?:fahrenheit|°f)\b|فهرنهايت", re.IGNORECASE)
_CELSIUS = re.compile(r"\b(?:celsius|°c)\b|مئوية|سيلزيوس", re.IGNORECASE)
_PREFERENCE_CUE = re.compile(
    r"\b(?:prefer|use|always|remember|switch to|from now on)\b|"
    r"أفضل|أفضّل|استخدم|دائمًا|دائما|تذكر",
    re.IGNORECASE,
)


class WeatherChatService:
    """Orchestrate weather-only chat and transparent, local conversation memory."""

    def __init__(
        self,
        chatbot: WeatherChatbot,
        memory: ConversationMemory,
        default_location: str = "Alexandria",
    ) -> None:
        self.chatbot = chatbot
        self.memory = memory
        self.default_location = default_location

    def state(self) -> dict[str, Any]:
        return {
            "history": self.memory.history(),
            "memory": self.memory.summary(self.default_location),
        }

    def send(self, message: str, unit: str | None = None) -> dict[str, Any]:
        text = message.strip()
        if not text:
            raise ValueError("Type a weather question first.")
        if len(text) > 2000:
            raise ValueError("Messages must be 2000 characters or fewer.")

        language = detect_language(text)
        current_unit = unit or self.memory.preference("unit") or "C"
        if current_unit not in {"C", "F"}:
            raise ValueError("unit must be 'C' or 'F'")

        home_location = self._home_location(text)
        weather_location = None
        if home_location:
            self.memory.set_preference("home_location", home_location)
            location = home_location
            weather_location = home_location
            answer = (
                f"سأتذكر أن مدينتك هي {home_location}."
                if language == "ar"
                else f"I'll remember {home_location} as your home city."
            )
        elif self._unit_preference(text):
            current_unit = self._unit_preference(text)
            answer = (
                "حسنًا، سأستخدم فهرنهايت." if current_unit == "F"
                else "حسنًا، سأستخدم الدرجة المئوية."
            ) if language == "ar" else (
                "Got it. I'll use Fahrenheit." if current_unit == "F"
                else "Got it. I'll use Celsius."
            )
            location = None
        elif _GREETING.fullmatch(text):
            location = self.memory.preferred_location(self.default_location)
            answer = (
                f"مرحبًا! أنا مساعدك للطقس. اسألني عن الطقس في {location} أو أي مدينة."
                if language == "ar"
                else f"Hi! I'm your weather chat. Ask me about conditions or forecasts in {location or self.default_location}."
            )
        else:
            what_about = _WHAT_ABOUT.match(text)
            if (
                what_about
                and len(what_about.group(1).split()) <= 3
                and self.memory.latest_location()
            ):
                text = f"weather in {what_about.group(1).strip()}"
            request = interpret(text)
            location = request.locations[0] if request.locations else None
            context_location = self.memory.preferred_location(self.default_location)
            is_follow_up = bool(_FOLLOW_UP.match(text))
            weather_question = self.chatbot.domain_guard.is_allowed(text)
            contextual_question = weather_question or is_follow_up
            if contextual_question and not location:
                marker = " الطقس في " if language == "ar" else " weather in "
                text = f"{text.rstrip()} {marker}{context_location}"
                location = context_location
                request = interpret(text)
            answer = self.chatbot.respond(text, unit=current_unit)
            allowed = self.chatbot.domain_guard.is_allowed(text)
            if not allowed and not is_follow_up:
                location = None
            elif request.horizon != "historical":
                weather_location = location

        answer_id = self.memory.record_turn(
            message, answer, language, current_unit, location
        )
        return {
            "answer": answer,
            "answer_id": answer_id,
            "weather_location": weather_location,
            "history": self.memory.history(),
            "memory": self.memory.summary(self.default_location),
        }

    def set_preferences(
        self, language: str | None = None, unit: str | None = None
    ) -> dict[str, Any]:
        if language is not None:
            self.memory.set_preference("language", language)
        if unit is not None:
            self.memory.set_preference("unit", unit)
        return self.memory.summary(self.default_location)

    def clear_history(self) -> dict[str, Any]:
        self.memory.clear_history()
        return self.state()

    def rate_reply(self, message_id: int, rating: int) -> dict[str, Any]:
        self.memory.record_feedback(message_id, rating)
        return self.memory.summary(self.default_location)

    @staticmethod
    def _home_location(text: str) -> str | None:
        for pattern in _HOME_LOCATION:
            match = pattern.search(text)
            if match:
                value = match.group(1).strip(" \t,،.!؟?")
                return value or None
        return None

    @staticmethod
    def _unit_preference(text: str) -> str | None:
        if not _PREFERENCE_CUE.search(text):
            return None
        if _FAHRENHEIT.search(text):
            return "F"
        if _CELSIUS.search(text):
            return "C"
        return None

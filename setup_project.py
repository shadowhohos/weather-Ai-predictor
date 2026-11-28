"""Create WeatherMind's runtime directory structure without overwriting files."""

from __future__ import annotations

from pathlib import Path

from chatbot.memory import ConversationMemory


ROOT = Path(__file__).resolve().parent
DIRECTORIES = (
    "chatbot",
    "weather",
    "data",
    "tests",
    "ui",
)
PACKAGE_INITIALIZERS = ("chatbot/__init__.py", "weather/__init__.py", "tests/__init__.py")


def main() -> None:
    """Make project directories and initialize local SQLite chat memory."""
    for relative in DIRECTORIES:
        (ROOT / relative).mkdir(parents=True, exist_ok=True)
    for relative in PACKAGE_INITIALIZERS:
        path = ROOT / relative
        if not path.exists():
            path.write_text('"""WeatherMind AI package."""\n', encoding="utf-8")
    ConversationMemory(ROOT / "data" / "chat_memory.sqlite3")
    print(f"WeatherMind AI structure is ready at {ROOT}")


if __name__ == "__main__":
    main()

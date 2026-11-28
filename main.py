"""Run the WeatherMind AI interactive terminal chatbot."""

from pathlib import Path

from chatbot.engine import WeatherChatbot
from chatbot.memory import ConversationMemory
from chatbot.service import WeatherChatService
from weather.data_collector import WeatherDataCollector, WeatherDataStore


ROOT = Path(__file__).resolve().parent


def main() -> None:
    """Run a local-memory chat; type exit or quit to leave."""
    collector = WeatherDataCollector(
        store=WeatherDataStore(ROOT / "data"), persist=False
    )
    service = WeatherChatService(
        WeatherChatbot(collector=collector),
        ConversationMemory(ROOT / "data" / "chat_memory.sqlite3"),
    )
    print("WeatherMind AI — weather chat with local memory. Type 'exit' to quit.")
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return
        if question.casefold() in {"exit", "quit"}:
            print("Goodbye.")
            return
        if not question:
            continue
        try:
            reply = service.send(question)
        except ValueError as exc:
            print(f"WeatherMind: {exc}")
            continue
        print(f"WeatherMind: {reply['answer']}")


if __name__ == "__main__":
    main()
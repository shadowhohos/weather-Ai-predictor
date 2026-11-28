"""Loopback server and desktop dashboard endpoint tests."""

import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import Mock

from chatbot.engine import WeatherChatbot
from chatbot.memory import ConversationMemory
from chatbot.service import WeatherChatService
from desktop_app import create_server


class DesktopServerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        class FakeLearner:
            def __init__(self):
                self.ran = threading.Event()

            def read_status(self):
                return {"state": "running", "evaluation": {"evaluated_pairs": 42}}

            def run_once(self):
                self.ran.set()
                return {}

            def stop(self, timeout=5.0):
                return None

        self.learner = FakeLearner()
        service = WeatherChatService(
            WeatherChatbot(collector=Mock()),
            ConversationMemory(Path(self.temporary.name) / "memory.sqlite3"),
        )
        self.server = create_server(service, self.learner)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temporary.cleanup()

    def post_json(self, path, payload):
        request = Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=3) as response:
            return json.loads(response.read())

    def test_dashboard_and_health_endpoint_are_served(self):
        with urlopen(self.base_url + "/", timeout=3) as response:
            page = response.read().decode("utf-8")
        self.assertIn("WeatherMind AI", page)
        with urlopen(self.base_url + "/api/health", timeout=3) as response:
            health = json.loads(response.read())
        self.assertTrue(health["ok"])

    def test_chat_routes_store_feedback_and_clear_only_history(self):
        result = self.post_json("/api/chat/send", {"message": "Tell me a joke"})
        self.assertIn("exclusively", result["answer"])
        self.assertEqual(result["memory"]["turns"], 1)

        rated = self.post_json(
            "/api/chat/feedback",
            {"message_id": result["answer_id"], "rating": 1},
        )
        self.assertEqual(rated["memory"]["positive_feedback"], 1)
        self.post_json("/api/chat/preferences", {"language": "ar", "unit": "F"})

        cleared = self.post_json("/api/chat/clear", {})
        self.assertEqual(cleared["history"], [])
        self.assertEqual(cleared["memory"]["language"], "ar")
        self.assertEqual(cleared["memory"]["unit"], "F")

    def test_chat_state_returns_local_memory(self):
        with urlopen(self.base_url + "/api/chat/state", timeout=3) as response:
            result = json.loads(response.read())
        self.assertEqual(result["history"], [])
        self.assertEqual(result["memory"]["preferred_location"], "Alexandria")

    def test_learning_status_and_manual_training_routes(self):
        with urlopen(self.base_url + "/api/learning", timeout=3) as response:
            result = json.loads(response.read())
        self.assertEqual(result["status"]["evaluation"]["evaluated_pairs"], 42)

        request = Request(self.base_url + "/api/learning/run", method="POST")
        with urlopen(request, timeout=3) as response:
            self.assertEqual(response.status, 202)
        self.assertTrue(self.learner.ran.wait(timeout=2))

    def test_static_path_cannot_escape_ui_directory(self):
        with self.assertRaises(HTTPError) as raised:
            urlopen(self.base_url + "/%2e%2e/README.md", timeout=3)
        self.assertEqual(raised.exception.code, 404)
        raised.exception.close()


if __name__ == "__main__":
    unittest.main()

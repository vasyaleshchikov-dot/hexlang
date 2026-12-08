from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request

from hexlang.pattern import Pattern
from hexlang.server import create_server


class EditorServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.server.server_address[:2]
        cls.base = f"http://{host}:{port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def get(self, path: str) -> tuple[int, bytes, str]:
        try:
            with urllib.request.urlopen(self.base + path, timeout=5) as response:
                return response.status, response.read(), response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), exc.headers.get("Content-Type", "")

    def post(self, path: str, payload: object) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_health(self) -> None:
        status, body, _ = self.get("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_index_served(self) -> None:
        status, body, content_type = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", content_type)
        self.assertIn(b"Hexlang", body)
        self.assertIn(b"grid", body)

    def test_static_assets(self) -> None:
        for path, marker in [
            ("/editor.js", b"Hexlang visual editor"),
            ("/editor.css", b"--accent"),
        ]:
            with self.subTest(path=path):
                status, body, _ = self.get(path)
                self.assertEqual(status, 200)
                self.assertIn(marker, body)

    def test_patterns_api(self) -> None:
        status, body, _ = self.get("/api/patterns")
        self.assertEqual(status, 200)
        data = json.loads(body)
        names = {item["name"] for item in data["actions"]}
        self.assertIn("Additive Distillation", names)
        self.assertIn("Reveal", names)

    def test_describe_number(self) -> None:
        status, data = self.post(
            "/api/describe",
            {"patterns": [{"start": "south_east", "angles": "aqaae"}]},
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["patterns"][0]["number"], 10)

    def test_describe_action(self) -> None:
        status, data = self.post(
            "/api/describe",
            {"patterns": [{"start": "north_east", "angles": "waaw"}]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["patterns"][0]["action"]["name"], "Additive Distillation")

    def test_run_program(self) -> None:
        status, data = self.post(
            "/api/run",
            {
                "patterns": [
                    {"start": "south_east", "angles": "aqaaww"},
                    {"start": "south_east", "angles": "aqaawww"},
                    {"start": "north_east", "angles": "waaw"},
                    {"start": "north_east", "angles": "de"},
                ]
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["output"], ["5"])
        self.assertEqual(data["stack"], [])

    def test_run_mishap(self) -> None:
        status, data = self.post(
            "/api/run",
            {"patterns": [{"start": "north_east", "angles": "waaw"}]},
        )
        self.assertEqual(status, 200)
        self.assertFalse(data["ok"])
        self.assertIn("not enough", data["error"])

    def test_parse_text(self) -> None:
        status, data = self.post(
            "/api/parse",
            {"text": "# hi\nsouth_east aqaaq\nnorth_east de\n"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(data["patterns"]), 2)
        self.assertEqual(data["patterns"][0]["angles"], "aqaaq")

    def test_number_api(self) -> None:
        status, data = self.post("/api/number", {"value": 42})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["value"], 42)
        # Кодировщик выбирает кратчайшую запись, а не фиксированную:
        # проверяем, что узор декодируется обратно в 42.
        angles = data["pattern"]["angles"]
        self.assertEqual(Pattern("south_east", angles).number_value(), 42)
        self.assertLess(len(angles), 12)

    def test_bad_json(self) -> None:
        request = urllib.request.Request(
            self.base + "/api/run",
            data=b"{not json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(caught.exception.code, 400)


if __name__ == "__main__":
    unittest.main()

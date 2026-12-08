"""Тесты API Studio: запуск `.hl`-кода из приложения.

Раньше Studio умела только рисовать узоры, а `run` работал лишь из
терминала — и даже он не долетал, потому что ярлык открывал страницу через
`file://`. Эти тесты закрывают именно этот сценарий.
"""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request

from hexlang.server import create_server


class StudioApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server("127.0.0.1", 0)
        host, port = cls.server.server_address[:2]
        cls.base = f"http://{host}:{port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def post(self, path: str, payload: dict) -> tuple[int, dict]:
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def get(self, path: str) -> tuple[int, bytes]:
        with urllib.request.urlopen(self.base + path, timeout=10) as response:
            return response.status, response.read()

    # --- страница ---------------------------------------------------------
    def test_studio_page_is_served(self):
        status, body = self.get("/studio/index.html")
        self.assertEqual(status, 200)
        text = body.decode("utf-8")
        self.assertIn("modeCode", text)
        self.assertIn("Запустить код", text)

    def test_studio_page_cannot_escape_directory(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.get("/studio/../server.py")
        self.assertEqual(caught.exception.code, 404)

    # --- книга ------------------------------------------------------------
    def test_book_is_served(self):
        status, body = self.get("/book/")
        self.assertEqual(status, 200)
        text = body.decode("utf-8")
        self.assertIn("Книга Узоров", text)
        self.assertIn("Великие узоры", text)

    def test_book_assets_are_served(self):
        for asset, needle in (("/book/book.css", "--accent"), ("/book/book.js", "spoilers")):
            status, body = self.get(asset)
            self.assertEqual(status, 200)
            self.assertIn(needle, body.decode("utf-8"))

    def test_book_cannot_escape_directory(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.get("/book/../server.py")
        self.assertEqual(caught.exception.code, 404)

    # --- запуск кода ------------------------------------------------------
    def test_run_hl_basic(self):
        status, data = self.post("/api/run-hl", {"source": "let x = 10; print(x * 2);"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["output"], ["20"])

    def test_run_hl_function(self):
        _, data = self.post(
            "/api/run-hl",
            {"source": "def add(a, b) { return a + b; }\nprint(add(2, 3));"},
        )
        self.assertEqual(data["output"], ["5"])

    def test_run_hl_augmented_assignment(self):
        source = "let i = 0;\nlet acc = 0;\nwhile i < 5 { acc += i; i += 1; }\nprint(acc);"
        _, data = self.post("/api/run-hl", {"source": source})
        self.assertTrue(data["ok"])
        self.assertEqual(data["output"], ["10"])

    def test_run_hl_unicode(self):
        _, data = self.post(
            "/api/run-hl", {"source": 'let s = "динозавр"; print(len(s));'}
        )
        self.assertEqual(data["output"], ["8"])

    def test_run_hl_fstring(self):
        _, data = self.post(
            "/api/run-hl", {"source": 'let n = 3; print(f"значение {n}");'}
        )
        self.assertEqual(data["output"], ["значение 3"])

    def test_run_hl_class(self):
        source = (
            "class Point {\n"
            "    def __init__(self, x, y) { self.x = x; self.y = y; }\n"
            "    def total(self) { return self.x + self.y; }\n"
            "}\n"
            "let p = Point(2, 3);\n"
            "print(p.total());"
        )
        _, data = self.post("/api/run-hl", {"source": source})
        self.assertEqual(data["output"], ["5"])

    def test_run_hl_returns_patterns(self):
        _, data = self.post("/api/run-hl", {"source": "print(1 + 1);"})
        self.assertIsInstance(data.get("patterns"), list)
        self.assertGreater(len(data["patterns"]), 0)

    # --- великие узоры (.hex) --------------------------------------------
    def test_run_hex_with_great_block(self):
        source = (
            "@great hello 0\n"
            "  center\n"
            "    south_east aqaawqeeea\n"
            "    north_east www\n"
            "    north_east de\n"
            "@end\n"
            "@call hello\n"
        )
        status, data = self.post("/api/run-hex", {"source": source})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["output"], ["H"])
        self.assertIn("hello", data["greats"][0])

    def test_run_hex_reports_parse_error(self):
        _, data = self.post("/api/run-hex", {"source": "@great f 0\n  center\n"})
        self.assertFalse(data["ok"])
        self.assertEqual(data["phase"], "parse")

    def test_run_hex_missing_source(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.post("/api/run-hex", {"nope": 1})
        self.assertEqual(caught.exception.code, 400)

    # --- ошибки -----------------------------------------------------------
    def test_compile_error_is_reported(self):
        _, data = self.post("/api/run-hl", {"source": "let x = ;"})
        self.assertFalse(data["ok"])
        self.assertEqual(data["phase"], "compile")
        self.assertIn("line", data["error"])

    def test_runtime_error_is_reported(self):
        _, data = self.post("/api/run-hl", {"source": "let x = 1 / 0; print(x);"})
        self.assertFalse(data["ok"])
        self.assertEqual(data["phase"], "run")

    def test_missing_source_is_bad_request(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.post("/api/run-hl", {"nope": 1})
        self.assertEqual(caught.exception.code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)

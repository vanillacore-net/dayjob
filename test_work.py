import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from dayjob.work import CASES, execute


class Work(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(CASES), 101)
        self.assertEqual(sum(c["suite"] == "research" for c in CASES.values()), 38)
        self.assertTrue(all(c["steps"] for c in CASES.values()))

    def test_followup(self):
        calls = []

        def ask(p):
            calls.append(p)
            return "test response"

        execute(CASES["mail01"], ask, None)
        self.assertEqual(len(calls), 3)
        self.assertIn("test response", calls[-1])

    def test_missing_sources(self):
        row = execute(CASES["news01"], lambda _: "test", None, lambda *a, **kw: [])
        self.assertEqual(row["status"], "no_evidence")

    @unittest.skipUnless(importlib.util.find_spec("docx"), "office extra required")
    def test_artifacts(self):
        obj = {
            "zeilen": [["A"], [12]],
            "zahlbar_eur": 1566,
            "titel": "K",
            "abschnitte": [{"titel": "Titel", "text": "B"}],
            "folien": [{"titel": "Titel", "punkte": ["A"], "notizen": "B"}] * 5,
        }
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for k, ext in [
                ("extraktion", "xlsx"),
                ("analyse", "xlsx"),
                ("kundenangebot", "docx"),
                ("praesentation", "pptx"),
            ]:
                execute(CASES[k], lambda _: json.dumps(obj), folder)
                self.assertTrue((folder / f"{k}.{ext}").is_file())
            self.assertFalse(
                json.loads((folder / "extraktion-pruefung.json").read_text())[
                    "payment_total_correct"
                ]
            )

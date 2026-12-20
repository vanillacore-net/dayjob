import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from dayjob.work import CASES, execute, measured_case


class Work(unittest.TestCase):
    def test_model_read_unlimited_and_effort_opt_in(self):
        from dayjob.work import main

        real_client = httpx.Client
        for flags in ([], ["--template-effort", "low"]):
            seen = []

            def respond(request, seen=seen):
                seen.append(request)
                return httpx.Response(
                    200, json={"choices": [{"message": {"content": "ok"}}]}
                )

            with tempfile.TemporaryDirectory() as d:
                argv = [
                    "dayjob-work",
                    "--model",
                    "test",
                    "--case",
                    "alltag08",
                    "--out",
                    str(Path(d) / "run"),
                    *flags,
                ]
                with (
                    patch("sys.argv", argv),
                    patch(
                        "dayjob.work.httpx.Client",
                        side_effect=lambda **kw: real_client(
                            transport=httpx.MockTransport(respond), **kw
                        ),
                    ),
                ):
                    self.assertEqual(main(), 0)
            self.assertIsNone(seen[0].extensions["timeout"]["read"])
            payload = json.loads(seen[0].content)
            self.assertEqual(
                payload.get("chat_template_kwargs"),
                {"reasoning_effort": "low"} if flags else None,
            )
            self.assertNotIn("max_tokens", payload)

    def test_each_turn_has_separate_performance(self):
        def measure(prompt, *, capture):
            capture.append("ok")
            return {"prefill_tps": 250, "decode_tps": 30, "ttft_s": 2, "finish": "stop"}

        row = measured_case(CASES["mail01"], None, None, measure)
        self.assertEqual(row["status"], "review")
        self.assertEqual(len(row["calls"]), 3)
        self.assertTrue(
            all(c["prefill_tps"] == 250 and c["decode_tps"] == 30 for c in row["calls"])
        )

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

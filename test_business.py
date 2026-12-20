import json
import tempfile
import unittest
from pathlib import Path

from dayjob.business import ballot, cases, score, signals
from dayjob.work import measured_case


class Business(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        for c in cases():
            target = self.path / c["id"]
            target.mkdir()
            row = {
                "case": c,
                "status": "review",
                "answer": "ok",
                "model": "hidden-model",
            }
            (target / "result.json").write_text(json.dumps(row))
        self.sheet, self.mapping = ballot(self.path)

    def test_blind_and_balanced(self):
        self.assertNotIn("hidden-model", json.dumps(self.sheet))
        self.assertEqual(len(self.mapping), 40)
        for item in self.sheet["items"]:
            item["points"] = (
                [4] * 5 if self.mapping[item["ticket"]].endswith("de") else [2] * 5
            )
        result = score(self.sheet, self.mapping)
        self.assertEqual(result["overall"], 75)
        self.assertEqual(
            result["scores"],
            {
                "business-de": 100,
                "business-en": 50,
                "writing-de": 100,
                "writing-en": 50,
            },
        )

    def test_no_partial_or_duplicate_scores(self):
        with self.assertRaises(ValueError):
            score(self.sheet, self.mapping)
        for i in self.sheet["items"]:
            i["points"] = [4] * 5
        self.sheet["items"].pop()
        with self.assertRaises(ValueError):
            score(self.sheet, self.mapping)
        self.sheet["items"].append(self.sheet["items"][0])
        with self.assertRaises(ValueError):
            score(self.sheet, self.mapping)

    def test_errors_count_as_zero(self):
        row = next(cases())
        (self.path / row["id"] / "result.json").write_text(
            json.dumps({"case": row, "status": "error"})
        )
        sheet, key = ballot(self.path)
        for i in sheet["items"]:
            if not i["failed"]:
                i["points"] = [4] * 5
        self.assertEqual(score(sheet, key)["overall"], 97.5)

    def test_reference_not_in_prompt_and_metrics(self):
        case = next(cases())
        calls = []

        def measure(prompt, *, capture):
            calls.append(prompt)
            capture.append("48.000, 340,000 und 12 000 EUR")
            return {"prefill_tps": 500, "decode_tps": 40, "finish": "stop"}

        result = measured_case(case, self.path, None, measure)
        self.assertEqual(result["status"], "review")
        self.assertNotIn(case["key"], calls[0])
        self.assertEqual(signals(case, result["answer"])["amounts_not_found"], [])
        self.assertEqual(result["calls"][0]["decode_tps"], 40)

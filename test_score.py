import unittest

from dayjob.score import CASES, business, grade, make_sheet, technical


class Scale(unittest.TestCase):
    def test_equal_groups(self):
        rows = [
            {"case": c, "answer": "test", "status": "review"}
            for c in [*CASES.values(), *business.cases()]
        ]
        sheet, key = make_sheet(rows)
        self.assertEqual(len(key), 141)
        for item in sheet["items"]:
            item["points"] = [3] * 5
        result = grade(rows, sheet, key)
        self.assertEqual(len(result["groups"]), 9)
        self.assertEqual(result["quality"], 75)
        sheet["items"][0]["answer"] = "changed"
        with self.assertRaises(ValueError):
            grade(rows, sheet, key)

    def test_no_grade_for_missing_votes(self):
        rows = [
            {"case": c, "answer": "test", "status": "review"} for c in CASES.values()
        ]
        sheet, key = make_sheet(rows)
        with self.assertRaises(ValueError):
            grade(rows, sheet, key)

    def test_no_evidence_zero(self):
        rows = [
            {"case": CASES["web00"], "answer": "unsupported", "status": "no_evidence"}
        ]
        sheet, key = make_sheet(rows)
        self.assertEqual(grade(rows, sheet, key)["quality"], 0)
        sheet["items"][0]["points"] = [1] * 5
        with self.assertRaises(ValueError):
            grade(rows, sheet, key)

    def test_performance_and_agents(self):
        r = {
            "tasks": [
                {
                    "suite": "context",
                    "steps": [
                        {"answer_ok": False, "prefill_tps": 600, "decode_tps": 25}
                    ],
                }
            ]
        }
        tracks = {
            "mode": "live",
            "results": {"external": {"checks": {"handoff": True, "worker": False}}},
        }
        values = technical(r, tracks)
        self.assertEqual(values["track-external"]["checks"], 50)
        self.assertEqual(values["context"]["pp"], 100)
        self.assertEqual(values["context"]["tg"], 50)
        self.assertEqual(values["context"]["completion_or_marker"], 0)
        tracks["mode"] = "demo"
        with self.assertRaises(ValueError):
            technical(r, tracks)

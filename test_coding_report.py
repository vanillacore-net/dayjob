import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from dayjob.coding_report import plan, report


class Matrix(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        cases = [
            dict(id=k, level=k, track=t)
            for k, t in zip(
                ["easy", "medium", "hard", "expert"],
                ["classic", "classic", "travel", "architecture"],
            )
        ]
        opts = SimpleNamespace(
            model="fixture",
            repeats=1,
            seed=42,
            temperature=0,
            mode=["solo", "team"],
            effort=["low", "xhigh"],
            adapter="template",
            budget=16,
        )
        self.manifest = plan(cases, opts)
        (self.folder / "manifest.json").write_text(json.dumps(self.manifest))

    def fill(self):
        for name, spec in self.manifest.items():
            roles = ["coder"] if spec["track"] == "classic" else ["agent"]
            if spec["config"]["mode"] == "team":
                roles += ["architect", "reviewer"]
            tests = {
                k: dict(passed=1, total=1)
                for k in [
                    "public",
                    "hidden",
                    "regression",
                    "index.js",
                    "policy.js",
                    "adapter.js",
                ]
            }
            data = dict(
                spec,
                config=dict(spec["config"], digest="abc", version="coding-v2"),
                tests=dict(tests, passed=True),
                submitted=True,
                passed=True,
                attempts=[{"passed": True}],
                status="pass",
                seconds=1,
                trace=[dict(role=r, usage={"total_tokens": 3}) for r in roles],
            )
            (self.folder / name).write_text(json.dumps(data))

    def test_matrix(self):
        self.assertEqual(len(self.manifest), 12)
        self.assertTrue(all(c["score"] is None for c in report(self.folder)["cells"]))
        self.fill()
        result = report(self.folder)
        self.assertEqual(result["completed"], 12)
        for c in result["cells"]:
            self.assertEqual(c["score"], 100)
            if c["mode"] == "team":
                self.assertEqual(c["counts"]["tokens"], 9)
                self.assertEqual(c["counts"]["calls_reviewer"], 1)

    def test_reject_incomplete_team_and_config_drift(self):
        self.fill()
        path = self.folder / "hard-low-team-0.json"
        data = json.loads(path.read_text())
        data["trace"].pop()
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "delegation"):
            report(self.folder)
        data["config"]["effort"] = "xhigh"
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            report(self.folder)

    def test_no_score_for_technical_error(self):
        self.fill()
        path = self.folder / "hard-low-team-0.json"
        data = json.loads(path.read_text())
        data.update(status="protocol", passed=None)
        path.write_text(json.dumps(data))
        cells = report(self.folder)["cells"]
        self.assertEqual(
            [c["counts"]["protocol"] for c in cells if c["score"] is None], [1]
        )

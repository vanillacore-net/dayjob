import json
from pathlib import Path
import tempfile
import unittest

from dayjob.panel import combine, fingerprint
from dayjob.score import CASES, review_item


class PanelTest(unittest.TestCase):
    def test_pair(self):
        case = next(iter(CASES.values()))
        row = dict(case=case, answer="example", status="review")
        with tempfile.TemporaryDirectory() as tmp:
            folders = {k: Path(tmp) / k for k in ("a", "b")}
            for i, (judge, folder) in enumerate(folders.items()):
                folder.mkdir()
                path = folder / (case["id"] + ".json")
                path.write_text(
                    json.dumps(
                        dict(
                            judge=judge,
                            hash=fingerprint(review_item(row), judge),
                            rating={"points": [2 + i] * 5},
                        )
                    )
                )
            self.assertEqual(combine([row], folders)["quality"], 62.5)
            with self.assertRaises(ValueError):
                combine([dict(row, answer="different")], folders)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                combine([row], folders)
            self.assertEqual(
                combine([dict(row, status="error")], folders)["quality"], 0
            )

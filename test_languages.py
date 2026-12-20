import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from dayjob.frozen import Frozen
from dayjob.languages import catalog
from dayjob.paired_work import schedule
from dayjob.recipes import FAMILIES, recipe
from dayjob.utility import DATASET, dataset
from dayjob.work import execute


class Languages(unittest.TestCase):
    def test_packs(self):
        en, de = catalog("en"), catalog("de")
        self.assertEqual(len(en), 101)
        self.assertEqual(list(de), list(en))
        self.assertEqual(dataset("de"), DATASET)
        self.assertNotEqual(dataset("en"), DATASET)
        for k, r in en.items():
            self.assertEqual(len(r["steps"]), len(de[k]["steps"]))
            self.assertEqual(r["language"], "en")
        with self.assertRaises(ValueError):
            catalog("xx")

    def test_fixtures(self):
        root = Path(__file__).parent / "fixtures"
        de = Frozen(root / "frozen.json")
        en = Frozen(root / "frozen.en.json")
        self.assertEqual(en.language, "en")
        self.assertEqual(de.pages.keys(), en.pages.keys())
        for k, pages in en.pages.items():
            self.assertEqual([x["url"] for x in pages], [x["url"] for x in de.pages[k]])
        calls = []

        def ask(text):
            calls.append(text)
            return "1"

        with TemporaryDirectory() as d:
            execute(catalog("en")["web00"], ask, Path(d), frozen=en)
            self.assertIn("Give the final result in English", calls[-1])
            self.assertNotIn("auf Deutsch", calls[-1])
            execute(catalog("en")["mail01"], ask, Path(d))
            self.assertIn("Answer: 1", calls[-1])

    def test_families(self):
        for name in FAMILIES:
            profile = recipe(name, "alias")
            jobs = list(schedule(profile, "en"))
            self.assertEqual(len(jobs), 141 + 6 * (len(profile["levels"]) - 1))
            self.assertEqual(jobs[0][0]["language"], "en")
            self.assertEqual(
                Counter(level for _, level in jobs)[profile["recommended"]], 141
            )
        self.assertEqual(recipe("muse", "m")["levels"]["high"]["top_k"], 64)
        self.assertEqual(recipe("qwen4", "m")["levels"]["off"]["presence_penalty"], 1.5)

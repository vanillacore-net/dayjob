import unittest
from types import SimpleNamespace

from dayjob.coding_report import plan
from dayjob.compact import PROFILES, SAMPLE, compact_plan
from dayjob.repos import repositories


class Compact(unittest.TestCase):
    def test_strata(self):
        cases = list(repositories())
        ids = {x["id"] for x in cases}
        self.assertEqual(len(ids & SAMPLE), 4)
        classic = sorted(SAMPLE - ids) + [f"control-{i}" for i in range(89)]
        cases.extend(dict(id=k, level="medium", track="classic") for k in classic)
        for profile, (adapter, primary, levels) in PROFILES.items():
            args = SimpleNamespace(
                profile=profile,
                model="fixture",
                adapter=adapter,
                effort=levels,
                seed=42,
                temperature=None,
                budget=16,
                mode=["solo", "team"],
                repeats=3,
            )
            full = plan(cases, args)
            selected = compact_plan(full, primary)
            self.assertEqual(len(selected), 555)
            for level in levels:
                rows = [v for v in selected.values() if v["config"]["effort"] == level]
                self.assertEqual(len(rows), 375 if level == primary else 60)
                self.assertEqual(
                    {
                        (v["case"], v["config"]["mode"], v["config"]["seed"])
                        for v in rows
                        if v["case"] in SAMPLE
                    },
                    {
                        (v["case"], v["config"]["mode"], v["config"]["seed"])
                        for v in selected.values()
                        if v["case"] in SAMPLE
                    },
                )
            full.popitem()
            with self.assertRaises(ValueError):
                compact_plan(full, primary)

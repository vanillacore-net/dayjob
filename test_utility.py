import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dayjob.frozen import Frozen
from dayjob.measurements import export
from dayjob.paired_work import SAMPLE, qwen38, run, schedule
from dayjob.panel import fingerprint
from dayjob.score import review_item
from dayjob.utility import (
    CONTROLS,
    DATASET,
    PRESETS,
    TIERS,
    VERSION,
    evaluate,
    markdown,
    measurement,
    utility,
    weights,
)


def run_data():
    controls = dict.fromkeys(CONTROLS, True)
    tasks = {
        k: [dict(quality=80, status="rated", repeat=0, seconds=0, eur=0)] for k in TIERS
    }
    return dict(
        dataset=DATASET,
        version=VERSION,
        scope="test",
        basis="synthetic",
        repeats=1,
        models=[dict(model="M", effort="low", controls=controls, tasks=tasks)],
    )


class Utility(unittest.TestCase):
    def test_examples(self):
        controls = dict(zip(CONTROLS, [True, True, False, False], strict=True))
        for q, t, p, scores in [
            (65, 5, 0.04, [60.36, 58.73, 57.11]),
            (78, 12, 0.1, [70.76, 68.81, 66.86]),
            (85, 30, 0.15, [72.96, 69.42, 65.88]),
            (92, 90, 0.5, [73.37, 67.39, 61.41]),
        ]:
            v = measurement(
                dict(quality=q, seconds=t, eur=p, status="rated"), 2, controls
            )
            self.assertEqual(
                [round(utility(v, weights(w)), 2) for w in PRESETS.values()], scores
            )

    def test_unknown_and_invalid(self):
        d = run_data()
        first = next(iter(d["models"][0]["tasks"].values()))[0]
        first["eur"] = None
        self.assertIsNone(evaluate(d)["results"][0]["score"])
        self.assertEqual(evaluate(d, custom=[100, 0, 0, 0])["results"][0]["score"], 80)
        for bad in ([50, 10, 10, 10], [101, -1, 0, 0], [float("nan"), 0, 0, 0]):
            with self.assertRaises(ValueError):
                evaluate(d, custom=bad)
        first["seconds"] = -1
        with self.assertRaises(ValueError):
            evaluate(d)
        d["models"][0]["tasks"].popitem()
        with self.assertRaises(ValueError):
            evaluate(d)

    def test_weighting_tiers_and_errors(self):
        d = run_data()
        r = d["models"][0]
        for k, t in TIERS.items():
            if t == 1:
                r["tasks"][k][0]["status"] = "task_timeout"
        self.assertEqual(evaluate(d)["results"][0]["score"], 53.33)
        r["tasks"]["web00"][0]["status"] = "transport_error"
        with self.assertRaises(ValueError):
            evaluate(d)

    def test_paired(self):
        d = run_data()
        r = d["models"][0]
        r["comparison_ids"] = SAMPLE
        high = {
            k: [dict(quality=85, seconds=600, status="rated", repeat=0, eur=0)]
            for k in SAMPLE
        }
        r["alternatives"] = {"high": high}
        out = evaluate(d)
        a = out["results"][0]
        self.assertEqual(a["score"], 80)
        self.assertEqual(a["reasoning"]["selected_best"], ["low"])
        self.assertEqual(a["reasoning"]["levels"]["high"]["delta"]["quality"], 5)
        self.assertEqual(
            evaluate(d, custom=[100, 0, 0, 0])["results"][0]["reasoning"][
                "selected_best"
            ],
            ["high"],
        )
        self.assertIn("ΔScore", markdown(out))
        high.popitem()
        with self.assertRaises(ValueError):
            evaluate(d)

    def test_schedule(self):
        recipe = dict(
            model="m",
            source="published",
            recommended="low",
            levels={
                "low": dict(reasoning_effort="low"),
                "high": dict(reasoning_effort="high"),
            },
        )
        jobs = list(schedule(recipe))
        self.assertEqual(len(jobs), 147)
        self.assertEqual({c["id"] for c, l in jobs if l == "high"}, set(SAMPLE))
        self.assertEqual(sum(l == "low" for _, l in jobs), 141)

    def test_paired_import(self):
        def fake_measure(case, target, frozen, measure):
            opts = measure.__self__.options
            return dict(
                case=case,
                answer="test",
                status="review",
                seconds=opts["temperature"] * 10,
                fixture_sha256=frozen.digest,
                research_mode="frozen",
            )

        with (
            TemporaryDirectory() as tmp,
            patch("dayjob.paired_work.measured_case", side_effect=fake_measure),
            patch("builtins.print"),
        ):
            root = Path(tmp)
            recipe = qwen38("qwen")
            folder = root / "run"
            run(
                None,
                recipe,
                folder,
                Frozen(Path(__file__).parent / "fixtures/frozen.json"),
            )
            self.assertEqual(len(list(folder.glob("*/*/*/result.json"))), 159)
            levels = {}
            for level in recipe["levels"]:
                judges = {j: f"{j}/{level}" for j in ("a", "b")}
                levels[level] = dict(
                    effort=level,
                    base=f"run/{level}/base",
                    business=f"run/{level}/business",
                    judges=judges,
                )
                for j, path in judges.items():
                    (root / path).mkdir(parents=True)
                    for f in (folder / level).glob("*/*/result.json"):
                        item = review_item(json.loads(f.read_text()))
                        (root / path / (f.parent.name + ".json")).write_text(
                            json.dumps(
                                dict(
                                    judge=j,
                                    hash=fingerprint(item, j),
                                    rating={"points": [3] * 5},
                                )
                            )
                        )
            spec = dict(
                **levels.pop("xhigh"),
                model="qwen",
                controls=dict.fromkeys(CONTROLS, True),
                eur=0,
                comparison_ids=SAMPLE,
                alternatives=list(levels.values()),
            )
            doc = export(dict(models=[spec], scope="test", basis="mock"), root)
            r = evaluate(doc)["results"][0]
            self.assertEqual(r["reasoning"]["selected_best"], ["off"])
            self.assertEqual(r["effort"], "xhigh")
            self.assertEqual(r["attempts"], 141)

    def test_history(self):
        p = Path(__file__).parent / "results/mac-studio-141/measurements.json"
        d = json.loads(p.read_text())
        a = evaluate(d)
        self.assertEqual(len(a["results"]), 9)
        self.assertEqual(a["results"][0]["score"], 71.70)
        self.assertEqual(a["results"][0]["model"], "muse-glimmer-1.5-30b")
        self.assertEqual(sum(x["attempts"] for x in a["results"]), 1269)
        single = copy.deepcopy(d)
        single["models"] = single["models"][:1]
        self.assertIn(evaluate(single)["results"][0], a["results"])
        self.assertEqual(
            markdown(a).strip(), p.with_name("README.md").read_text().strip()
        )

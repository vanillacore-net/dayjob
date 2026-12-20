import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from dayjob.perf import parse_stream, sweep
from dayjob.report import summarize, summarize_calls


class Perf(unittest.TestCase):
    def test_known_cache_only(self):
        data = summarize_calls(
            [
                {"prompt_tokens": 20000, "cached_tokens": 15000, "prefill_tps": 500},
                {"prompt_tokens": 100, "cached_tokens": None},
            ]
        )
        self.assertEqual(data["input"]["new"], 5000)
        self.assertEqual(data["input"]["n"], 1)
        self.assertEqual(data["prefill_tps"]["n"], 1)
        self.assertIsNone(data["decode_tps"]["median"])

    def test_probe_does_not_inflate_work(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            (path / "mail").mkdir()
            (path / "mail/result.json").write_text(
                json.dumps({"status": "review", "calls": [{"decode_tps": 20}]})
            )
            (path / "performance.jsonl").write_text(
                json.dumps(
                    {
                        "target": 15000,
                        "phase": "fresh",
                        "decode_tps": 99,
                        "answer_ok": False,
                    }
                )
            )
            report = summarize(path)
            self.assertEqual(report["work"]["decode_tps"]["median"], 20)
            self.assertEqual(report["probes"]["15000/fresh"]["invalid"], 1)
            self.assertEqual(report["probes"]["15000/fresh"]["calls"], 0)

    def test_work_and_context_share_report_with_ds4_short_prompt(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            (path / "mail").mkdir()
            log = "ds4-server: chat ctx=0..118:118 prompt done 0.890s\nds4-server: chat ctx=0..118:118 gen=2218 finish=stop 64.559s\n"
            (path / "engine.log").write_text(log)
            call = {
                "prompt_tokens": 118,
                "cached_tokens": 0,
                "generated_tokens": 2218,
                "wall_s": 64.56,
                "decode_tps": 34.84,
                "prefill_tps": None,
            }
            (path / "mail/result.json").write_text(
                json.dumps(
                    {
                        "case": {"id": "mail", "suite": "workflow"},
                        "calls": [call],
                        "status": "review",
                    }
                )
            )
            (path / "performance-15000.jsonl").write_text(
                json.dumps(
                    {
                        "target": 15000,
                        "phase": "fresh",
                        "answer_ok": True,
                        "prefill_tps": 320,
                    }
                )
            )
            r = summarize(path)
            self.assertEqual(len(r["tasks"]), 2)
            self.assertAlmostEqual(r["tasks"][0]["steps"][0]["prefill_tps"], 118 / 0.89)
            self.assertEqual(r["by_suite"]["workflow"]["decode_tps"]["median"], 34.84)
            self.assertEqual(r["tasks"][1]["suite"], "context")
            (path / "engine.log").write_text(log * 2)
            self.assertIsNone(summarize(path)["work"]["prefill_tps"]["median"])

    def test_stream(self):
        events = [
            {"choices": [{"delta": d}]}
            for d in [
                {"role": "assistant"},
                {"reasoning_content": "thinking"},
                {"content": "offen"},
            ]
        ]
        events += [
            {
                "choices": [{"finish_reason": "stop"}],
                "timings": {
                    "prompt_per_second": 350,
                    "predicted_per_second": 28,
                    "cache_n": 300,
                },
            },
            {"usage": {"prompt_tokens": 20000, "completion_tokens": 20}},
        ]
        row = parse_stream(
            ["data: " + json.dumps(event) for event in events],
            1,
            iter([3, 5, 7]).__next__,
        )
        self.assertEqual((row["ttft_s"], row["visible_s"], row["wall_s"]), (2, 4, 6))
        self.assertEqual(
            (row["prefill_tps"], row["decode_tps"], row["cached_tokens"]),
            (350, 28, 300),
        )
        self.assertTrue(row["answer_ok"])

    def test_no_fake_rates(self):
        row = parse_stream(
            ['data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}'], 0
        )
        self.assertIsNone(row["prefill_tps"])
        self.assertIsNone(row["decode_tps"])
        with self.assertRaises(ValueError):
            parse_stream(["data: [DONE]"], 0)

    def test_sweep(self):
        texts = []

        def measure(text):
            texts.append(text)
            return {"prompt_tokens": len(text) // 3, "cached_tokens": 0}

        with tempfile.TemporaryDirectory() as d, redirect_stdout(StringIO()):
            path = Path(d) / "perf.jsonl"
            sweep("model", lambda t: len(t) // 3, measure, path)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(len(rows), 15)
            self.assertEqual(len({t[:16] for t in texts}), 9)
            for i, r in enumerate(rows):
                if r["phase"] == "followup":
                    self.assertTrue(texts[i].startswith(texts[i - 1]))
                else:
                    self.assertLessEqual(abs(r["target"] - r["prompt_tokens"]), 8)

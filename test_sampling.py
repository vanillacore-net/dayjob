import json
from types import SimpleNamespace
import unittest
import httpx
from dayjob.sampling import sampling
from dayjob.coding import history_message, request


class Sampling(unittest.TestCase):
    def test_qwen4_strata(self):
        opts = SimpleNamespace(
            profile="qwen4-35b-a3b",
            adapter="strata",
            temperature=None,
            repeats=3,
            model="test",
        )
        seen = []

        def handler(req):
            seen.append(json.loads(req.content))
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]
                },
            )

        with httpx.Client(
            base_url="https://test.invalid/", transport=httpx.MockTransport(handler)
        ) as client:
            for level in ("off", "low", "high", "xhigh"):
                cfg = dict(
                    **sampling(opts, level),
                    adapter="strata",
                    effort=level,
                    seed=42,
                    model="test",
                )
                request(client, cfg, [], [], None, "coder")
                data = seen[-1]
                self.assertEqual(data["reasoning_effort"], level)
                self.assertEqual(
                    data["chat_template_kwargs"],
                    dict(
                        enable_thinking=level != "off",
                        preserve_thinking=level != "off",
                        reasoning_effort=level,
                    ),
                )
                self.assertEqual(
                    [
                        data[k]
                        for k in (
                            "temperature",
                            "top_p",
                            "top_k",
                            "min_p",
                            "presence_penalty",
                            "repetition_penalty",
                        )
                    ],
                    [0.7, 0.8, 20, 0, 1.5, 1]
                    if level == "off"
                    else [1, 0.95, 20, 0, 0, 1],
                )
        with self.assertRaises(ValueError):
            sampling(opts, "medium")

    def test_wire(self):
        opts = SimpleNamespace(
            profile="qwen38-27b", adapter="template", temperature=None, repeats=3
        )
        seen = []

        def handler(req):
            seen.append(json.loads(req.content))
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": "ok",
                                "reasoning": "synthetic marker",
                            },
                            "finish_reason": "stop",
                        }
                    ]
                },
            )

        with httpx.Client(
            base_url="https://test.invalid/", transport=httpx.MockTransport(handler)
        ) as client:
            for level in ("off", "low", "medium", "xhigh"):
                cfg = dict(
                    **sampling(opts, level),
                    adapter="template",
                    effort=level,
                    seed=42,
                    model="test",
                )
                trace = []
                msg = request(client, cfg, trace, [], None, "coder")
                request(client, cfg, trace, [history_message(msg)], None, "coder")
                self.assertNotIn("synthetic marker", json.dumps(trace))
                data = seen[-1]
                self.assertEqual(
                    data["messages"][0]["reasoning_content"], "synthetic marker"
                )
                self.assertEqual(
                    data["chat_template_kwargs"]["preserve_thinking"], level != "off"
                )
                self.assertEqual(
                    [
                        data[k]
                        for k in (
                            "temperature",
                            "top_p",
                            "top_k",
                            "min_p",
                            "presence_penalty",
                            "repeat_penalty",
                        )
                    ],
                    [0.7, 0.8, 20, 0, 1.5, 1]
                    if level == "off"
                    else [1, 0.95, 20, 0, 0, 1],
                )
        with self.assertRaises(ValueError):
            sampling(opts, "high")
        opts.temperature = 0
        with self.assertRaises(ValueError):
            sampling(opts, "low")

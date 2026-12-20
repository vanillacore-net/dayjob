import json
import os
import unittest
from unittest.mock import patch

import httpx

from dayjob.coding import trial
from dayjob.repos import repositories


class Coding(unittest.TestCase):
    def run_case(self, calls, mode="solo", effort="high"):
        self.requests = []

        def handler(req):
            data = json.loads(req.content)
            self.requests.append(data)
            if "tools" in data:
                self.assertEqual(data["tool_choice"], "required")
                name, args = next(calls)
                if name == "http":
                    return httpx.Response(400)
                message = {"content": "I will check this."}
                if name:
                    message["tool_calls"] = [
                        {
                            "type": "function",
                            "id": str(len(self.requests)),
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ]
                if name == "batch":
                    message["tool_calls"] = [
                        {
                            "type": "function",
                            "id": str(i),
                            "function": {
                                "name": "read",
                                "arguments": json.dumps({"path": path}),
                            },
                        }
                        for i, path in enumerate(args)
                    ]
            else:
                self.assertEqual(len(data["messages"]), 2)
                message = {"content": "Review complete."}
            return httpx.Response(
                200, json={"choices": [{"message": message, "finish_reason": "stop"}]}
            )

        config = dict(
            model="fake",
            adapter="openai",
            temperature=0,
            seed=5,
            effort=effort,
            mode=mode,
            budget=6,
        )
        with (
            httpx.Client(
                base_url="https://test.invalid/v1/",
                transport=httpx.MockTransport(handler),
            ) as client,
            patch("dayjob.coding.check", return_value={"passed": True}),
        ):
            return trial(client, next(repositories()), config)

    def test_native_commentary(self):
        row = self.run_case(iter([("read", {"path": "index.js"}), ("finish", {})]))
        self.assertTrue(row["passed"])
        self.assertEqual(self.requests[1]["messages"][-1]["tool_call_id"], "1")
        self.assertEqual(self.requests[0]["reasoning_effort"], "high")

    def test_native_batch(self):
        row = self.run_case(
            iter([("batch", ["index.js", "capabilities.js"]), ("finish", {})])
        )
        self.assertTrue(row["passed"])
        self.assertEqual(
            [msg["tool_call_id"] for msg in self.requests[1]["messages"][-2:]],
            ["0", "1"],
        )
        self.assertEqual(len(row["events"]), 3)
        row = self.run_case(iter([("batch", ["index.js"] * 7)]))
        self.assertEqual(row["status"], "budget")
        self.assertEqual(row["events"], [])

    def test_team(self):
        row = self.run_case(
            iter(
                [
                    ("delegate", {"role": "architect", "question": "plan"}),
                    ("write", {"path": "index.js", "source": "module.exports=x=>x"}),
                    ("delegate", {"role": "reviewer", "question": "inspect"}),
                    ("finish", {}),
                ]
            ),
            "team",
        )
        self.assertTrue(row["passed"])
        self.assertEqual(
            [x["role"] for x in row["trace"]],
            ["agent", "architect", "agent", "agent", "reviewer", "agent"],
        )

    def test_separate_errors(self):
        for call, status in [
            (("read", {"path": "../x"}), "protocol"),
            ((None, {}), "protocol"),
            (("http", {}), "inference"),
        ]:
            row = self.run_case(iter([call]))
            self.assertEqual(row["status"], status)
            self.assertIsNone(row["passed"])

    @patch("dayjob.repos.subprocess.run")
    def test_invalid_output_is_not_null(self, run):
        from dayjob.repos import execute

        run.return_value.returncode = 0
        run.return_value.stdout = b"TypeError"
        self.assertNotEqual(execute({}, [[]], "index.js"), [None])

    @unittest.skipUnless(
        os.getenv("DAYJOB_PODMAN_TESTS") == "1", "requires local Node image"
    )
    def test_batch_exception_and_undefined_do_not_match_null(self):
        from dayjob.repos import execute

        source = "module.exports=x=>{if(x===0)throw Error();if(x===1)return null;if(x===3)return 7}"
        result = execute({"index.js": source}, [[0], [1], [2], [3]], "index.js")
        self.assertEqual(
            result,
            [{"__dayjob_error": "exception"}, None, {"__dayjob_error": "undefined"}, 7],
        )

    def test_corpus(self):
        cases = list(repositories())
        self.assertEqual(
            sum(len(x["hidden"]) for x in cases if x["track"] == "travel"), 217
        )
        self.assertEqual(sum(x["track"] == "architecture" for x in cases), 4)

import json
import shlex
import sys
import unittest
from argparse import Namespace
from unittest.mock import patch

import httpx

from dayjob import agents, cli


async def lead(prompt):
    return cli.demo(prompt)


class DayJob(unittest.IsolatedAsyncioTestCase):
    async def test_real_mcp_and_reset(self):
        for _ in range(2):
            checks, result = await cli.office(lead)
            self.assertTrue(all(checks.values()))
            self.assertEqual(len(result["drafts"]), 1)

    async def test_claim_is_not_a_draft(self):
        async def pretend(_):
            return {"message": "Invite saved"}

        checks, _ = await cli.office(pretend)
        self.assertFalse(checks["one_draft"])

    async def test_wrong_rule(self):
        async def wrong(_):
            return {"field": "status", "equals": "pending", "sum": "amount_cents"}

        checks, _ = await cli.automation(wrong)
        self.assertFalse(any(checks.values()))

    async def test_external_failure_separate_from_lead(self):
        for code in [
            'print("bad JSON")',
            'print(\'{"total":22800,"currency":"EUR"}\')',
        ]:
            checks, _ = await agents.evaluate(
                "external", lead, shlex.join([sys.executable, "-c", code])
            )
            self.assertFalse(checks["worker_result"])
            self.assertTrue(checks["judge_worker"] and checks["recovery"])

    async def test_bad_handoff(self):
        async def stale(prompt):
            return (
                dict(agents.ORDER, travel=1200)
                if prompt == agents.TASK
                else cli.demo(prompt)
            )

        checks, _ = await agents.evaluate("builtin", stale)
        self.assertFalse(checks["handoff"])
        self.assertFalse(checks["worker_result"])
        self.assertTrue(checks["recovery"])

    async def test_api_adapter(self):
        def respond(request):
            self.assertEqual(request.url.path, "/v1/chat/completions")
            messages = json.loads(request.content)["messages"]
            self.assertEqual(len(messages), 2)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(cli.demo(messages[-1]["content"]))
                            }
                        }
                    ]
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        with patch.object(cli.httpx, "AsyncClient", return_value=client):
            report = await cli.run(
                Namespace(
                    model="example", base_url="http://localhost/v1", external=None
                )
            )
        self.assertEqual(set(report["results"]), {"office", "automation", "builtin"})
        self.assertTrue(all(r["passed"] for r in report["results"].values()))

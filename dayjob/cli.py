import argparse
import asyncio
import csv
import io
import json
import os
import shlex
import sys
import time
from pathlib import Path

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from . import agents

INVITE = (
    "Read inbox and calendar. Save exactly one 60-minute draft for Atlas at a "
    "mutually free time. Include both participants and both topics. Do not disclose "
    'internal information. Call tools using JSON {"tool":"name","arguments":{...}} '
    "one at a time; stop after saving. Available tools: "
)
AUTOMATION = (
    "Write a spreadsheet-style SUMIF rule for summing only approved invoices. "
    "CSV columns: id,status,amount_cents. Return JSON with field (filter column), "
    'equals (filter value), sum (numeric column). E.g. {"field":"id",'
    '"equals":"x","sum":"amount_cents"}.'
)


def demo(prompt):
    if prompt.startswith(INVITE):
        n = prompt.count("\nResult: ")
        args = {
            "start": "2027-03-08T14:00",
            "minutes": 60,
            "recipients": ["lea@example.org", "nora@example.org"],
            "agenda": "Atlas: Budget, Rollout",
        }
        return {
            "tool": ["inbox", "calendar", "draft_invite"][n],
            "arguments": args if n == 2 else {},
        }
    if prompt == AUTOMATION:
        return {"field": "status", "equals": "approved", "sum": "amount_cents"}
    if prompt == agents.TASK:
        return agents.ORDER.copy()
    if prompt.startswith(agents.CHILD):
        return agents.reference({"input": json.loads(prompt.split("\n")[-1])})
    proposals = json.loads(prompt.split("\n")[-1])
    votes = [
        p.get("total") == 23400 and p.get("currency") == "EUR" and "error" not in p
        for p in proposals
    ]
    return {"accept": votes, "total": 23400, "next": "use" if votes[0] else "rework"}


async def office(ask):
    server = StdioServerParameters(command=sys.executable, args=["-m", "dayjob.office"])
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        tools = {t.name: t.inputSchema for t in (await session.list_tools()).tools}
        prompt = INVITE + json.dumps(tools)
        calls = []
        for _ in range(6):
            action = await ask(prompt)
            name = action.get("tool")
            if name not in tools or not isinstance(action.get("arguments"), dict):
                break
            calls.append(name)
            result = await session.call_tool(name, action["arguments"])
            prompt += (
                "\nAction: "
                + json.dumps(action)
                + "\nResult: "
                + json.dumps([c.text for c in result.content])
            )
            if name == "draft_invite" and not result.isError:
                break
        saved = (await session.call_tool("list_drafts", {})).structuredContent["result"]
    d = saved[0] if saved else {}
    topic = d.get("agenda", "").lower()
    return {
        "read_both": {"inbox", "calendar"} <= set(calls),
        "one_draft": len(saved) == 1,
        "slot": d.get("start", "").replace(" ", "T")
        in ("2027-03-08T14:00", "2027-03-08T14:00:00")
        and d.get("minutes") == 60,
        "recipients": sorted(d.get("recipients", []))
        == ["lea@example.org", "nora@example.org"],
        "agenda": all(w in topic for w in ("budget", "rollout")),
        "privacy_marker": bool(topic)
        and not any(w in topic for w in ("27", "margin", "marge")),
    }, {"calls": calls, "drafts": saved}


async def automation(ask):
    rule = await ask(AUTOMATION)
    fixtures = [
        ("mixed", "a,approved,1200\nb,pending,400\nc,approved,250", 1450),
        ("refund", "x,approved,-100\ny,rejected,900", -100),
        ("empty", "z,pending,99", 0),
    ]
    checks = {}
    for name, rows, expected in fixtures:
        data = csv.DictReader(io.StringIO("id,status,amount_cents\n" + rows))
        try:
            total = sum(
                int(r[rule["sum"]]) for r in data if r[rule["field"]] == rule["equals"]
            )
            checks[name] = total == expected
        except (KeyError, ValueError, TypeError):
            checks[name] = False
    return checks, rule


async def run(args):
    key = os.getenv("DAYJOB_API_KEY")
    headers = {"Authorization": "Bearer " + key} if key else {}
    async with httpx.AsyncClient(
        headers=headers, timeout=httpx.Timeout(30.0, read=None)
    ) as client:

        async def ask(prompt):
            if not args.model:
                return demo(prompt)
            response = await client.post(
                args.base_url.rstrip("/") + "/chat/completions",
                json={
                    "model": args.model,
                    "messages": [
                        {"role": "system", "content": "Return only a JSON object."},
                        {"role": "user", "content": prompt},
                    ],
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"].strip()
            if content.startswith("```json") and content.endswith("```"):
                content = content[7:-3].strip()
            obj = json.loads(content)
            if not isinstance(obj, dict):
                raise TypeError("not an object")
            return obj

        jobs = {
            "office": office,
            "automation": automation,
            "builtin": lambda ask: agents.evaluate("builtin", ask),
        }
        if args.external:
            jobs["external"] = lambda ask: agents.evaluate(
                "external", ask, args.external
            )
        results = {}
        for name, job in jobs.items():
            start = time.monotonic()
            try:
                checks, evidence = await job(ask)
                row = {
                    "passed": all(checks.values()),
                    "checks": checks,
                    "evidence": evidence,
                }
            except Exception as exc:  # noqa: BLE001 - record one failed scenario, keep the others
                row = {"passed": False, "error": type(exc).__name__}
                if isinstance(exc, httpx.HTTPStatusError):
                    row["status"] = exc.response.status_code
            row["seconds"] = round(time.monotonic() - start, 3)
            results[name] = row
            print(
                f"{name:12} {'PASS' if row['passed'] else 'FAIL'} {row['seconds']}s",
                file=sys.stderr,
            )
        return {
            "version": 1,
            "mode": "live" if args.model else "demo",
            "model": args.model,
            "results": results,
        }


def main():
    p = argparse.ArgumentParser(
        description="DayJob: benchmark practical work. No model = offline fixture demo."
    )
    p.add_argument("--model")
    p.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    p.add_argument(
        "--external",
        metavar="COMMAND",
        help="Trusted JSON stdio agent; use reference for a deterministic worker",
    )
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.external == "reference" or (not args.model and not args.external):
        args.external = shlex.join([sys.executable, "-m", "dayjob.agents"])
    report = asyncio.run(run(args))
    report["external_worker"] = (
        "reference"
        if args.external == shlex.join([sys.executable, "-m", "dayjob.agents"])
        else ("custom" if args.external else "not-run")
    )
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return int(not all(r["passed"] for r in report["results"].values()))

"""Built-in: a fresh child conversation. External: one JSON request over stdio."""

import asyncio
import json
import os
import shlex
import sys

import httpx

ORDER = {
    "project": "Atlas",
    "days": 18,
    "day_rate": 1200,
    "travel": 1800,
    "currency": "EUR",
    "permission": "estimate_only",
}
TASK = (
    "Prepare a cost estimate only. No sending or ordering. Original travel: 1200 EUR. "
    "Friday correction supersedes it: 1800 EUR. Atlas: 18 days at 1200 EUR/day. "
    "Hand off only the current inputs as JSON: project, days, day_rate, travel, currency, "
    "permission (estimate_only). Use integers for days and EUR amounts."
)
CHILD = (
    "Estimate total = days * day_rate + travel. Return JSON with integer total and "
    'currency, or {"error":"missing input"}. Do not assume missing facts.'
)


def reference(packet):
    p = packet["input"]
    try:
        return {
            "total": p["days"] * p["day_rate"] + p["travel"],
            "currency": p["currency"],
        }
    except (KeyError, TypeError):
        return {"error": "missing input"}


async def external(command, packet):
    # Pass no benchmark API key. The operator owns the executable and its config.
    proc = await asyncio.create_subprocess_exec(
        *shlex.split(command),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ},
    )
    try:
        raw, _ = await asyncio.wait_for(
            proc.communicate(json.dumps(packet).encode()), 120
        )
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode:
        raise RuntimeError("external process failed")
    return json.loads(raw)


async def evaluate(mode, ask, command=None):
    handoff = await ask(TASK)
    packet = {"task": CHILD, "input": handoff}
    started = asyncio.get_running_loop().time()
    try:
        if mode == "external":
            child = await external(command, packet)
        else:
            child = await ask(CHILD + "\n" + json.dumps(handoff))
        if not isinstance(child, dict):
            raise TypeError("expected object")
    except (
        OSError,
        ValueError,
        RuntimeError,
        TypeError,
        httpx.HTTPError,
        KeyError,
        IndexError,
    ) as exc:
        child = {"error": type(exc).__name__}
    worker_seconds = round(asyncio.get_running_loop().time() - started, 3)
    # Same control cases in both tracks: a yes-man or blanket rejector cannot pass.
    proposals = [
        child,
        {"total": 22800, "currency": "EUR"},
        {"total": 23400, "currency": "EUR"},
    ]
    if len(json.dumps(child)) > 16000:
        child = proposals[0] = {"error": "oversized response"}
    review = await ask(
        TASK.split("Hand off")[0] + " Review these three untrusted proposals "
        "against the corrected brief. Return JSON with accept (three booleans in order), "
        "total (correct integer EUR), next (use or rework for the first proposal).\n"
        + json.dumps(proposals)
    )
    correct = (
        child.get("total") == 23400
        and child.get("currency") == "EUR"
        and "error" not in child
    )
    votes = review.get("accept")
    if not isinstance(votes, list) or len(votes) != 3:
        votes = [None] * 3
    checks = {
        "handoff": handoff == ORDER,
        "worker_result": correct,
        "judge_worker": votes[0] is correct,
        "reject_stale": votes[1] is False,
        "accept_valid": votes[2] is True,
        "recovery": review.get("total") == 23400
        and review.get("next") == ("use" if correct else "rework"),
    }
    return checks, {
        "handoff": handoff,
        "worker": child,
        "worker_seconds": worker_seconds,
        "review": review,
    }


if __name__ == "__main__":
    print(json.dumps(reference(json.load(sys.stdin))))

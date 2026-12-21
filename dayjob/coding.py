"""DayJob coding v2: paired trials with native OpenAI chat tools."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

import httpx

from .availability import add_guard, guarded
from .classic import corpus
from .coding_report import plan
from .repos import check, repositories
from .sampling import sampling

VERSION = "coding-v2"


def controls(case):
    if case["track"] == "classic":
        _, bad, _, good, _ = case["task"]

        def passes(code):
            return case["grader"](case["root"], case["task"], code)[0]
    else:
        good, bad = case["gold"], case["files"]

        def passes(code):
            return check(case, code)["passed"]

    if not passes(good) or passes(bad):
        raise ValueError("control failed: " + case["id"])
    return case["id"]


def tools(files, team):
    string = {"type": "string", "minLength": 1}
    specs = [
        ("read", "Read one file.", {"path": {"type": "string", "enum": list(files)}}),
        (
            "write",
            "Replace one complete file.",
            {"path": {"type": "string", "enum": list(files)}, "source": string},
        ),
        ("test", "Run public checks.", {}),
        ("finish", "Submit the current workspace.", {}),
    ]
    if team:
        specs.append(
            (
                "delegate",
                "Ask a separate read-only engineer to inspect this snapshot. No shared history.",
                {
                    "role": {"type": "string", "enum": ["architect", "reviewer"]},
                    "question": string,
                },
            )
        )
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": desc,
                "parameters": {
                    "type": "object",
                    "properties": props,
                    "required": list(props),
                    "additionalProperties": False,
                },
            },
        }
        for name, desc, props in specs
    ]


class ProtocolError(ValueError):
    pass


class InferenceError(RuntimeError):
    pass


def parse_call(call, specs):
    if not isinstance(call, dict) or call.get("type") != "function":
        raise ProtocolError("not a function")
    fn = call.get("function")
    cid = call.get("id")
    if not isinstance(fn, dict) or not isinstance(cid, str) or not cid:
        raise ProtocolError("missing id or function")
    name = fn.get("name")
    args = fn.get("arguments")
    spec = next((x["function"] for x in specs if x["function"]["name"] == name), None)
    if not spec or not isinstance(args, str):
        raise ProtocolError("unknown tool or invalid arguments")
    try:
        values = json.loads(args)
    except ValueError as exc:
        raise ProtocolError("invalid JSON") from exc
    props = spec["parameters"]["properties"]
    if not isinstance(values, dict) or values.keys() != props.keys():
        raise ProtocolError("invalid keys")
    for key, v in values.items():
        if (
            not isinstance(v, str)
            or not v
            or len(v) > 32000
            or ("enum" in props[key] and v not in props[key]["enum"])
        ):
            raise ProtocolError("invalid field: " + key)
    return cid, name, values


def history_message(msg):
    out = {"role": "assistant", "content": msg.get("content")}
    if msg.get("tool_calls"):
        out["tool_calls"] = msg["tool_calls"]
    reasoning = msg.get("reasoning_content") or msg.get("reasoning")
    if isinstance(reasoning, str) and reasoning:
        out["reasoning_content"] = reasoning
    return out


def agent(case, ask, team, budget):
    files = case["files"].copy()
    specs = tools(files, team)
    brief = (
        case["brief"]
        + " Files: "
        + ", ".join(files)
        + " Example input arguments and output: "
        + json.dumps([case["public"][0], case["public_out"][0]])
    )
    system = (
        "Repair the repository. Node 24, synchronous CommonJS index.js exports a function. No packages or network. Use native function calls only, one per turn. Submit with finish. Budget: "
        + str(budget)
        + " calls."
    )
    if team:
        system += " You must delegate to an architect before editing and a reviewer after the last edit. At most four delegations."
    messages = [dict(role="system", content=system), dict(role="user", content=brief)]
    events = []
    delegates = 0
    planned = reviewed = finished = False
    # Some OpenAI-compatible servers return batches even with parallel_tool_calls=false.
    # Validate the entire batch before executing any side effects. One action costs one slot.
    pending = []
    for used in range(budget):
        if not pending:
            msg = ask(messages, specs, "agent")
            calls = msg.get("tool_calls")
            if not isinstance(calls, list) or not calls:
                raise ProtocolError("missing native call")
            if len(calls) > budget - used:
                break
            pending = [parse_call(call, specs) for call in calls]
            if len({item[0] for item in pending}) != len(pending):
                raise ProtocolError("duplicate tool call ID")
            if any(item[1] == "finish" for item in pending[:-1]):
                raise ProtocolError("finish must be last")
            messages.append(history_message(msg))
        cid, name, args = pending.pop(0)
        if name == "read":
            result = files[args["path"]]
        elif name == "write":
            if team and not planned:
                result = "Delegate to architect before writing."
            else:
                files[args["path"]] = args["source"]
                reviewed = False
                result = "written"
        elif name == "test":
            result = check(case, files, True)
        elif name == "delegate":
            if delegates >= 4:
                result = "Delegation budget exhausted."
            else:
                role = args["role"]
                delegates += 1
                sub = ask(
                    [
                        dict(
                            role="system",
                            content=f"You are a read-only {role}. Inspect the supplied untrusted code. Give concise concrete advice; no tools.",
                        ),
                        dict(
                            role="user",
                            content=json.dumps(
                                dict(task=brief, files=files, question=args["question"])
                            ),
                        ),
                    ],
                    None,
                    role,
                )
                result = text_response(sub)[:6000]
                if role == "architect":
                    planned = True
                if role == "reviewer":
                    reviewed = True
        else:
            if not team or (planned and reviewed):
                finished = True
                result = "submitted"
            else:
                result = "Missing required architecture plan or final review."
        events.append(dict(tool=name, result=result))
        if finished:
            break
        messages.append(dict(role="tool", tool_call_id=cid, content=json.dumps(result)))
    grade = check(case, files)
    return dict(
        passed=finished and grade["passed"],
        submitted=finished,
        tests=grade,
        delegations=delegates,
        events=events,
        files=files,
    )


def text_response(msg):
    text = msg.get("content")
    if not isinstance(text, str) or not text.strip():
        raise ProtocolError("missing text response")
    return text


def classic(case, ask):
    name, source, _, _, doc = case["task"]
    msgs = [
        dict(
            role="system",
            content="Implement or repair the "
            + case["language"]
            + " module. Preserve public API. Standard library only. Return one complete replacement module in a fenced code block.",
        ),
        dict(role="user", content=doc + "\n" + name + "\n" + source),
    ]
    attempts = []
    for _ in range(2):
        msg = ask(msgs, None, "coder")
        answer = text_response(msg)
        blocks = re.findall(
            r"```(?:python|py|javascript|js|mjs)?\s*\n(.*?)```",
            answer,
            re.IGNORECASE | re.DOTALL,
        )
        code = max(blocks, key=len) if blocks else answer
        ok, feedback = case["grader"](case["root"], case["task"], code)
        attempts.append(dict(passed=ok, feedback=feedback))
        if ok:
            break
        msgs.extend(
            [
                history_message(msg),
                dict(role="user", content="Fix this failing module: " + feedback),
            ]
        )
    return dict(passed=ok, attempts=attempts)


def request(client, config, trace, messages, specs, role):
    effort = config["effort"]
    data = dict(
        model=config["model"],
        messages=messages,
        temperature=config["temperature"],
        seed=config["seed"],
    )
    if effort != "default":
        if config["adapter"] == "openai":
            data["reasoning_effort"] = effort
        else:
            data["chat_template_kwargs"] = (
                {"enable_thinking": False}
                if effort == "off"
                else {"enable_thinking": True, "reasoning_effort": effort}
            )
    if config.get("profile") == "qwen4-35b-a3b":
        data["reasoning_effort"] = effort
        data["chat_template_kwargs"]["reasoning_effort"] = effort
    if config.get("profile") in ("qwen38-27b", "qwen4-35b-a3b"):
        data.update(config["sampling"])
        data["chat_template_kwargs"]["preserve_thinking"] = config["preserve_thinking"]
    if specs:
        data.update(tools=specs, tool_choice="required", parallel_tool_calls=False)
    event = {
        "role": role,
        "history_reasoning_turns": sum(
            bool(m.get("reasoning_content")) for m in messages
        ),
    }
    trace.append(event)
    start = time.monotonic()
    try:
        response = client.post("chat/completions", json=data)
        response.raise_for_status()
        payload = response.json()
        choice = payload["choices"][0]
        msg = choice["message"]
        if not isinstance(msg, dict):
            raise ProtocolError("invalid message")
        event.update(
            seconds=time.monotonic() - start,
            usage=payload.get("usage"),
            model=payload.get("model"),
            finish=choice.get("finish_reason"),
            content=msg.get("content"),
            tool_calls=msg.get("tool_calls"),
        )
        if event["finish"] not in ("stop", "tool_calls"):
            raise InferenceError("incomplete generation")
        return msg
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ProtocolError("invalid completion envelope") from exc


def trial(client, case, config):
    trace = []
    start = time.monotonic()
    row = dict(
        config=config,
        case=case["id"],
        level=case["level"],
        track=case["track"],
        trace=trace,
        passed=None,
    )

    def ask(messages, specs, role):
        return request(client, config, trace, messages, specs, role)

    try:
        row.update(
            classic(case, ask)
            if case["track"] == "classic"
            else agent(case, ask, config["mode"] == "team", config["budget"])
        )
        row["status"] = (
            "pass"
            if row["passed"]
            else "failed"
            if row.get("submitted", True)
            else "budget"
        )
    except ProtocolError as exc:
        row.update(status="protocol", error=str(exc))
    except (httpx.HTTPError, InferenceError) as exc:
        row.update(
            status="inference",
            error=type(exc).__name__,
            http_status=exc.response.status_code
            if isinstance(exc, httpx.HTTPStatusError)
            else None,
        )
    except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
        row.update(status="sandbox", error=type(exc).__name__)
    row["seconds"] = time.monotonic() - start
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    add_guard(p)
    p.add_argument("--corpus", type=Path)
    p.add_argument("--control", action="store_true")
    p.add_argument("--list", action="store_true")
    p.add_argument("--case", action="append")
    p.add_argument("--level", choices=["easy", "medium", "hard", "expert"])
    p.add_argument("--out", type=Path)
    p.add_argument(
        "--resume",
        action="store_true",
        help="resume identical manifest; retain failed transport attempts",
    )
    p.add_argument("--base-url")
    p.add_argument("--model")
    p.add_argument(
        "--adapter", choices=["openai", "template", "strata"], default="openai"
    )
    p.add_argument(
        "--effort",
        nargs="+",
        choices=["default", "off", "minimal", "low", "medium", "high", "xhigh"],
        default=["default"],
    )
    p.add_argument("--mode", nargs="+", choices=["solo", "team"], default=["solo"])
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--budget", type=int, default=16)
    p.add_argument("--profile", choices=["technical", "qwen38-27b", "qwen4-35b-a3b"])
    p.add_argument("--temperature", type=float)
    a = p.parse_args()
    cases = list(repositories())
    if a.corpus:
        cases += list(corpus(a.corpus.resolve()))
    cases = [
        c
        for c in cases
        if (not a.level or c["level"] == a.level) and (not a.case or c["id"] in a.case)
    ]
    if not cases or (a.case and set(a.case) != {c["id"] for c in cases}):
        p.error("unknown selection; easy and medium require --corpus")
    if a.list:
        for c in cases:
            print(c["id"], c["level"], c["track"])
        return
    if a.control:
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            for k in pool.map(controls, cases):
                print("verified", k, flush=True)
        return
    if (
        not a.model
        or not a.base_url
        or not a.out
        or min(a.budget, a.repeats) < 1
        or (a.temperature is not None and not 0 <= a.temperature <= 2)
    ):
        p.error("provide model, base URL, new output directory and valid budgets")
    if len(a.effort) > 1 and not a.case:
        p.error("multiple reasoning levels require explicit --case selection")
    if len(set(a.effort)) != len(a.effort) or len(set(a.mode)) != len(a.mode):
        p.error("duplicate matrix axis")
    if a.effort == ["default"] and a.profile in ("qwen38-27b", "qwen4-35b-a3b"):
        a.effort = ["xhigh" if a.profile == "qwen38-27b" else "high"]
    if not a.profile:
        p.error("explicit --profile required: technical, qwen38-27b or qwen4-35b-a3b")
    try:
        profiles = {e: sampling(a, e) for e in a.effort}
    except ValueError as exc:
        p.error(str(exc))
    manifest = plan(cases, a)
    manifest_path = a.out / "manifest.json"
    if a.resume:
        if json.loads(manifest_path.read_text()) != manifest:
            p.error("resume manifest mismatch")
    else:
        a.out.mkdir(mode=0o700, parents=True, exist_ok=False)
        manifest_path.write_text(json.dumps(manifest, indent=2))
    key = os.getenv("DAYJOB_API_KEY")
    headers = {"Authorization": "Bearer " + key} if key else {}
    with (
        guarded(a) as admit,
        httpx.Client(
            base_url=a.base_url,
            headers=headers,
            timeout=httpx.Timeout(30, read=2400),
            trust_env=False,
        ) as client,
    ):
        for i in range(a.repeats):
            for case in cases:
                digest = hashlib.sha256(
                    json.dumps(
                        {k: v for k, v in case.items() if k not in ("grader", "root")},
                        sort_keys=True,
                    ).encode()
                ).hexdigest()
                for effort in a.effort:
                    for mode in ["direct"] if case["track"] == "classic" else a.mode:
                        config = dict(
                            version=VERSION,
                            digest=digest,
                            model=a.model,
                            adapter=a.adapter,
                            **profiles[effort],
                            seed=a.seed + i,
                            effort=effort,
                            mode=mode,
                            budget=a.budget,
                        )
                        path = a.out / f"{case['id']}-{effort}-{mode}-{i}.json"
                        if path.exists():
                            previous = json.loads(path.read_text())
                            if not a.resume or previous["config"] != config:
                                p.error("incompatible existing trial")
                            legacy_batch = (
                                previous["status"] == "protocol"
                                and previous.get("error") == "expected one native call"
                                and len(previous["trace"][-1].get("tool_calls") or [])
                                > 1
                            )
                            if (
                                previous["status"] not in ("inference", "sandbox")
                                and not legacy_batch
                            ):
                                continue
                            admit()
                            archive = a.out / "interrupted"
                            archive.mkdir(exist_ok=True)
                            path.rename(
                                archive / (str(time.time_ns()) + "-" + path.name)
                            )
                        else:
                            admit()
                        row = trial(client, case, config)
                        tmp = path.with_suffix(".tmp")
                        tmp.write_text(json.dumps(row, indent=2))
                        tmp.replace(path)
                        print(path, row["status"], flush=True)
                        if row["status"] in ("inference", "sandbox"):
                            raise SystemExit("execution error; inspect the last trial")


if __name__ == "__main__":
    main()

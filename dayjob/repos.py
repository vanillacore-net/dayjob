"""Synthetic repositories. Candidate code never runs in the benchmark process."""

import json
import subprocess
import uuid
from pathlib import Path

IMAGE = "docker.io/library/node:24-bookworm-slim"
RUN = r"""const fs=require('fs');const d=JSON.parse(fs.readFileSync(0,'utf8'));
for(const [n,v] of Object.entries(d.files)) fs.writeFileSync(n,v);
const fn=require('./'+d.entry);const out=d.inputs.map(args=>{
  try {const value=fn(...args); return value===undefined?{__dayjob_error:'undefined'}:value;}
  catch {return {__dayjob_error:'exception'};}
});
process.stdout.write(JSON.stringify(out));"""


def execute(files, inputs, entry):
    name = "dayjob-" + uuid.uuid4().hex
    cmd = [
        "podman",
        "run",
        "--rm",
        "--name",
        name,
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=16m",
        "-w",
        "/tmp",
        "--pids-limit=32",
        "--memory=256m",
        "--cpus=1",
        "--ulimit=cpu=6:7",
        "--ulimit=fsize=1048576:1048576",
        "--timeout=12",
        "-i",
        IMAGE,
        "sh",
        "-c",
        'node -e "$1" >out 2>err && { printf "ok:"; head -c 1000000 out; } || head -c 600 err',
        "run",
        RUN,
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=json.dumps(dict(files=files, inputs=inputs, entry=entry)).encode(),
            capture_output=True,
            timeout=25,
        )
    except subprocess.TimeoutExpired:
        subprocess.run(["podman", "rm", "-f", name], capture_output=True, timeout=10)
        raise
    if proc.returncode in (125, 126, 127):
        raise RuntimeError(proc.stderr[-250:].decode(errors="replace"))
    if proc.stdout.startswith(b"ok:"):
        try:
            out = json.loads(proc.stdout[3:])
            if isinstance(out, list) and len(out) == len(inputs):
                return out
        except (ValueError, RecursionError):
            pass
    return [{'__dayjob_error': 'invalid output'} for _ in inputs]


def architecture():
    # Adapter, domain policy, and composition are tested independently.
    for key, field, rule, expr, policy in [
        (
            "freight",
            "grams",
            "Shipping cents: zero for 0g, otherwise 250 plus 75 per started 500g.",
            "x===0?0:250+75*Math.ceil(x/500)",
            lambda x: 0 if not x else 250 + 75 * ((x + 499) // 500),
        ),
        (
            "capacity",
            "users",
            "Server count: 8 users per server rounded up, plus a spare if users exceed 24.",
            "Math.ceil(x/8)+(x>24?1:0)",
            lambda x: (x + 7) // 8 + int(x > 24),
        ),
        (
            "billing",
            "minutes",
            "Free first 15 minutes, then 30 cents per started 10 minutes, capped at 900 cents.",
            "Math.min(900,30*Math.ceil(Math.max(0,x-15)/10))",
            lambda x: min(900, 30 * ((max(0, x - 15) + 9) // 10)),
        ),
        (
            "inventory",
            "stock",
            "Below 20 units order enough full cartons of 12 to reach 80. Return carton count, otherwise zero.",
            "x<20?Math.ceil((80-x)/12):0",
            lambda x: ((80 - x) + 11) // 12 if x < 20 else 0,
        ),
    ]:
        gold = {
            "index.js": "const parse=require('./adapter'),policy=require('./policy');module.exports=r=>policy(parse(r))",
            "adapter.js": f"module.exports=r=>Number(r.{field}??r.value)",
            "policy.js": "module.exports=x=>" + expr,
        }
        xs = [
            0,
            1,
            7,
            8,
            9,
            14,
            15,
            16,
            19,
            20,
            24,
            25,
            26,
            79,
            80,
            315,
            316,
            499,
            500,
            501,
            1001,
        ]
        items = [
            {field: str(x), "value": 99} if i % 2 == 0 else {"value": x}
            for i, x in enumerate(xs)
        ]
        yield dict(
            id=key,
            track="architecture",
            level="expert",
            language="javascript",
            brief=f"Implement replaceable CommonJS modules. adapter.js exports a function converting record.{field} (preferred, including zero) or legacy record.value to a number. Inputs are nonnegative integers or decimal integer strings. policy.js exports a pure numeric function. {rule} index.js must compose both functions on a single record, returning the policy result unchanged. Each layer is independently tested, including replacement adapters and policies.",
            files={k: "module.exports=()=>-1" for k in gold},
            gold=gold,
            public=[[v] for v in items[:2]],
            public_out=[policy(x) for x in xs[:2]],
            hidden=[[v] for v in items[2:]],
            hidden_out=[policy(x) for x in xs[2:]],
            contracts=[
                ("adapter.js", {}, [[v] for v in items], xs),
                ("policy.js", {}, [[x] for x in xs], [policy(x) for x in xs]),
                (
                    "index.js",
                    {
                        "adapter.js": "module.exports=r=>r.probe+13",
                        "policy.js": "module.exports=x=>x*17",
                    },
                    [[{"probe": x}] for x in xs],
                    [(x + 13) * 17 for x in xs],
                ),
            ],
        )


def repositories():
    for key, c in json.loads(
        Path(__file__).with_name("travel.json").read_text()
    ).items():
        for suffix in ("", "_out"):
            c["regression" + suffix] = c["hidden" + suffix][-2:]
            c["hidden" + suffix] = c["hidden" + suffix][:-2]
        yield dict(id=key, language="javascript", track="travel", level="hard", **c)
    yield from architecture()


def check(case, files, public=False):
    result = {}

    def test(label, entry, modules, args, expected):
        actual = execute(modules, args, entry)
        misses = [
            i
            for i, v in enumerate(expected)
            if json.dumps(actual[i], sort_keys=True) != json.dumps(v, sort_keys=True)
        ]
        result[label] = {"passed": len(expected) - len(misses), "total": len(expected)}
        if label == "public" and misses:
            i = misses[0]
            result[label].update(
                input=args[i], expected=expected[i], actual=str(actual[i])[:400]
            )

    for part in ("public", "regression", "hidden"):
        if part in case:
            test(part, "index.js", files, case[part], case[part + "_out"])
        if public:
            break
    if not public:
        for entry, stubs, args, expected in case.get("contracts", []):
            test(entry, entry, {entry: files[entry], **stubs}, args, expected)
    result["passed"] = all(v["passed"] == v["total"] for v in result.values())
    return result

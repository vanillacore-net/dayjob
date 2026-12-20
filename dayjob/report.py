"""One suite report with per-task, per-call and context-size measurements."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import median


def summarize_calls(calls):
    report = {"calls": len(calls)}
    for key in ("prefill_tps", "decode_tps", "ttft_s", "visible_s", "wall_s"):
        values = [c[key] for c in calls if c.get(key) is not None]
        report[key] = {"n": len(values), "median": median(values) if values else None}
    counts = []
    for c in calls:
        total = c.get("prompt_tokens")
        cached = c.get("cached_tokens")
        new = c.get("new_tokens")
        if total is None:
            continue
        if cached is None and new is not None:
            cached = total - new
        if (
            cached is not None
            and 0 <= cached <= total
            and (new is None or total == new + cached)
        ):
            counts.append((total, cached))
    total = sum(x for x, _ in counts)
    cached = sum(y for _, y in counts)
    report["input"] = {
        "n": len(counts),
        "total": total,
        "cached": cached,
        "new": total - cached,
        "cache_fraction": cached / total if total else None,
    }
    return report


def ds4_times(path):
    """Index completed single-slot requests only. Never guess from TTFT."""
    times = defaultdict(list)
    if not path.exists():
        return times
    pending = None
    pattern = re.compile(
        r"ds4-server: chat ctx=(\d+)\.\.(\d+):(\d+) .*?prompt done ([\d.]+)s"
    )
    end = re.compile(
        r"ds4-server: chat ctx=(\d+)\.\.(\d+):(\d+) .*?gen=(\d+) .*?finish=\S+ ([\d.]+)s"
    )
    with path.open(errors="replace") as source:
        for line in source:
            if "prompt start" in line:
                pending = None
            if m := pattern.search(line):
                pending = m.groups()
            if pending and (m := end.search(line)):
                if pending[:3] == m.groups()[:3]:
                    cached, total, new = map(int, pending[:3])
                    if total - cached == new and float(pending[3]) > 0:
                        times[total, cached, int(m[4])].append(
                            (float(m[5]), float(pending[3]))
                        )
                pending = None
    return times


def enrich(call, times):
    total, cached = call.get("prompt_tokens"), call.get("cached_tokens")
    if total is None or cached is None or not 0 <= cached <= total:
        return
    call.setdefault("new_tokens", total - cached)
    key = total, cached, call.get("generated_tokens")
    matches = [
        duration
        for wall, duration in times.get(key, [])
        if abs(wall - call.get("wall_s", -1)) < 0.5
    ]
    if len(matches) == 1 and call.get("prefill_tps") is None and total > cached:
        call["prefill_tps"] = (total - cached) / matches[0]
        call["prefill_source"] = "ds4 prompt done"
    for phase, tokens, rate in [
        ("prefill", total - cached, "prefill_tps"),
        ("decode", call.get("generated_tokens"), "decode_tps"),
    ]:
        if tokens is not None and call.get(rate) and call[rate] > 0:
            call[phase + "_s"] = tokens / call[rate]


def summarize(folder):
    rows = [
        json.loads(path.read_text(encoding="utf8"))
        for path in sorted(folder.glob("*/result.json"))
    ]
    times = ds4_times(folder / "engine.log")
    tasks = []
    by_suite = defaultdict(list)
    for row in rows:
        case = row.get("case", {})
        steps = row.get("calls", [])
        for step in steps:
            enrich(step, times)
        suite = case.get("suite", "unknown")
        by_suite[suite].extend(steps)
        tasks.append(
            {
                "id": case.get("id"),
                "suite": suite,
                "status": row["status"],
                "seconds": row.get("seconds"),
                "metrics": summarize_calls(steps),
                "steps": steps,
            }
        )
    calls = [c for r in rows for c in r.get("calls", [])]
    probes = {}
    for path in sorted(folder.glob("performance*.jsonl")):
        for line in path.read_text().splitlines():
            sample = json.loads(line)
            enrich(sample, times)
            group = f"{sample['target']}/{sample['phase']}"
            tasks.append(
                {
                    "id": f"context/{group}/{sample.get('repeat', 0)}",
                    "suite": "context",
                    "status": "error" if sample.get("error") else "measured",
                    "seconds": sample.get("wall_s"),
                    "metrics": summarize_calls([sample]),
                    "steps": [sample],
                }
            )
            probes.setdefault(group, []).append(sample)
    groups = {}
    for key, samples in probes.items():
        valid = [
            s
            for s in samples
            if s.get("answer_ok") and s.get("finish") != "length" and not s.get("error")
        ]
        groups[key] = {**summarize_calls(valid), "invalid": len(samples) - len(valid)}
    return {
        "cases": len(rows),
        "context_cases": len(tasks) - len(rows),
        "tasks": tasks,
        "by_suite": {key: summarize_calls(value) for key, value in by_suite.items()},
        "errors": sum(r["status"] == "error" for r in rows),
        "no_evidence": sum(r["status"] == "no_evidence" for r in rows),
        "work": summarize_calls(calls),
        "probes": groups,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    if not args.folder.is_dir():
        p.error("expected a run directory")
    print(json.dumps(summarize(args.folder), indent=2))


if __name__ == "__main__":
    main()

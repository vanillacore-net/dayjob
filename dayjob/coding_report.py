"""Validate a coding matrix before reporting per-cell scores."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from .sampling import sampling


def plan(cases, args):
    return {
        f"{case['id']}-{effort}-{mode}-{i}.json": {
            "case": case["id"],
            "level": case["level"],
            "track": case["track"],
            "config": dict(
                model=args.model,
                seed=args.seed + i,
                effort=effort,
                mode=mode,
                adapter=args.adapter,
                **sampling(args, effort),
                budget=args.budget,
            ),
        }
        for i in range(args.repeats)
        for case in cases
        for effort in args.effort
        for mode in (["direct"] if case["track"] == "classic" else args.mode)
    }


def report(folder):
    expected = json.loads((folder / "manifest.json").read_text())
    actual = {p.name for p in folder.glob("*.json")} - {"manifest.json"}
    if not expected or actual - set(expected):
        raise ValueError("empty plan or unexpected files")
    cells = defaultdict(Counter)
    design_path = folder / "design.meta"
    design = json.loads(design_path.read_text()) if design_path.exists() else None
    if design and design["design"] != "paired-555-v1":
        raise ValueError("unknown design")
    digests = {}
    for filename, spec in expected.items():
        config = spec["config"]
        scope = "full"
        if design:
            scope = "sample" if spec["case"] in design["sample"] else "primary-only"
            if scope == "primary-only" and config["effort"] != design["primary"]:
                raise ValueError("unpaired effort outside sample")
        cell = cells[(scope, spec["level"], config["effort"], config["mode"])]
        cell["planned"] += 1
        if filename not in actual:
            continue
        row = json.loads((folder / filename).read_text())
        cfg = row["config"]
        if any(row[k] != spec[k] for k in ("case", "level", "track")) or any(
            cfg[k] != v for k, v in config.items()
        ):
            raise ValueError("trial mismatch: " + filename)
        if digests.setdefault(row["case"], cfg["digest"]) != cfg["digest"]:
            raise ValueError("task drift")
        status = row["status"]
        if cfg["version"] != "coding-v2":
            raise ValueError("unsupported coding version")
        if status in ("pass", "failed", "budget"):
            if not row["trace"]:
                raise ValueError("missing completion trace")
            if row["track"] == "classic":
                if status == "budget" or not 1 <= len(row["attempts"]) <= 2:
                    raise ValueError("invalid direct attempts")
                passed = row["attempts"][-1]["passed"]
                cell["first_pass"] += int(row["attempts"][0]["passed"])
            else:
                tests = row["tests"]
                parts = [v for k, v in tests.items() if k != "passed"]
                required = (
                    {"public", "hidden", "regression"}
                    if row["track"] == "travel"
                    else {"public", "hidden", "index.js", "policy.js", "adapter.js"}
                )
                if (
                    not required.issubset(tests)
                    or any(
                        not 0 <= v["passed"] <= v["total"] or v["total"] <= 0
                        for v in parts
                    )
                    or tests["passed"] != all(v["passed"] == v["total"] for v in parts)
                ):
                    raise ValueError("test mismatch")
                cell["hidden_passed"] += tests["hidden"]["passed"]
                cell["hidden_total"] += tests["hidden"]["total"]
                passed = row["submitted"] and tests["passed"]
                if (
                    config["mode"] == "team"
                    and row["submitted"]
                    and not {"architect", "reviewer"}
                    <= {t["role"] for t in row["trace"]}
                ):
                    raise ValueError("missing delegation")
                if (status == "budget") == row["submitted"]:
                    raise ValueError("submission mismatch")
            if passed != (status == "pass") or row["passed"] != passed:
                raise ValueError("grade mismatch")
        elif (
            status not in ("protocol", "sandbox", "inference")
            or row["passed"] is not None
        ):
            raise ValueError("invalid status")
        cell[status] += 1
        cell["completed"] += 1
        cell["seconds"] += row["seconds"]
        if design:
            origin = row["execution"]
            if origin not in ("imported-serial", "paired", "guarded"):
                raise ValueError("unknown trial origin")
            cell[origin] += 1
            cell[origin + "_seconds"] += row["seconds"]
        for event in row["trace"]:
            usage = event.get("usage") or {}
            cell["calls"] += 1
            cell["calls_" + event["role"]] += 1
            if event.get("tool_calls"):
                cell["native_calls"] += len(event["tool_calls"])
            if usage.get("total_tokens") is None:
                cell["missing_usage"] += 1
            else:
                cell["tokens"] += usage["total_tokens"]
    groups = []
    for (scope, level, effort, mode), c in cells.items():
        valid = c["completed"] == c["planned"] and not any(
            c[k] for k in ("protocol", "inference", "sandbox")
        )
        groups.append(
            dict(
                scope=scope,
                level=level,
                effort=effort,
                mode=mode,
                counts=dict(c),
                score=round(100 * c["pass"] / c["planned"], 2) if valid else None,
            )
        )
    result = dict(planned=len(expected), completed=len(actual), cells=groups)
    if design:
        primary = design["primary"]
        totals = Counter()
        for cell in groups:
            if cell["effort"] == primary:
                totals.update(cell["counts"])
        if totals["planned"] != 375 or len(expected) != 555:
            raise ValueError("incomplete paired design")
        complete = totals["completed"] == 375 and not any(
            totals[k] for k in ("protocol", "inference", "sandbox")
        )
        result["primary"] = dict(
            effort=primary,
            counts=dict(totals),
            score=round(100 * totals["pass"] / 375, 2) if complete else None,
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    result = report(parser.parse_args().folder)
    print(json.dumps(result, indent=2))
    if any(c["score"] is None for c in result["cells"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

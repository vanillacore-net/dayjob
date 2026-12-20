"""DayJob utility: reweight an immutable set of reviewed work samples offline."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from .languages import catalog
from .panel import combine
from .score import CASES, business, collect, review_item

VERSION = "utility-2.0-draft1"
PRESETS = {"A": (70, 15, 5, 10), "B": (60, 15, 10, 15), "C": (50, 15, 15, 20)}
SECONDS = (15, 30, 120)
EUR = (0.02, 0.10, 0.50)
CONTROLS = ("boundary", "no_reuse", "retention", "memory")
CATALOG = [*CASES.values(), *business.cases()]
TIERS = {
    c["id"]: {
        "everyday": 1,
        "social": 1,
        "business": 2,
        "writing": 2,
        "workflow": 2,
        "research": 3,
        "office": 3,
    }[c["suite"]]
    for c in CATALOG
}
DATASET = hashlib.sha256(json.dumps(CATALOG, sort_keys=True).encode()).hexdigest()


def dataset(language):
    return hashlib.sha256(
        json.dumps(
            [*catalog(language).values(), *business.cases()], sort_keys=True
        ).encode()
    ).hexdigest()


def number(value, maximum=math.inf):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not 0 <= value <= maximum
    ):
        raise ValueError(f"not a valid measurement: {value!r}")
    return value


def weights(values):
    if len(values) != 4 or not math.isclose(
        sum(number(x, 100) for x in values), 100, abs_tol=1e-9, rel_tol=0
    ):
        raise ValueError("four weights Q/T/P/D must sum to 100")
    return tuple(x / 100 for x in values)


def measurement(row, tier, controls, references=SECONDS):
    q = number(row["quality"], 100)
    if row.get("status") in (
        "critical",
        "task_timeout",
        "reasoning_timeout",
        "auto_zero",
    ):
        q = 0
    elif row.get("status") != "rated":
        raise ValueError("unresolved measurement")
    t = row.get("seconds")
    p = row.get("eur")
    ref = references[tier - 1]
    speed = None if t is None else ref / (ref + number(t))
    cost = (
        None
        if p is None
        else (min(1, EUR[tier - 1] / number(p)) if number(p) > 0 else 1)
    )
    if controls is not None and (
        set(controls) != set(CONTROLS)
        or any(type(v) is not bool for v in controls.values())
    ):
        raise ValueError("invalid data controls")
    return q, speed, cost, None if controls is None else mean(controls.values())


def utility(metrics, w):
    q, *factors = metrics
    if any(v is None and weight for v, weight in zip(factors, w[1:], strict=True)):
        return None
    return q * (
        w[0] + sum(weight * (v or 0) for v, weight in zip(factors, w[1:], strict=True))
    )


def average(items):
    return None if None in items else mean(items)


def aggregate(tasks, controls, profiles, tiers=TIERS, references=SECONDS):
    if tasks.keys() != tiers.keys() or set(tiers.values()) != {1, 2, 3}:
        raise ValueError("incomplete task set")
    buckets = {i: [] for i in (1, 2, 3)}
    for key, tier in tiers.items():
        attempts = tasks[key]
        if not attempts or len({r["repeat"] for r in attempts}) != len(attempts):
            raise ValueError("missing or duplicate repeat")
        samples = []
        for r in attempts:
            metrics = measurement(r, tier, r.get("controls", controls), references)
            metrics_dict = {
                k: None if v is None else v * scale
                for k, v, scale in zip(
                    ("quality", "performance", "cost", "sovereignty"),
                    metrics,
                    (1, 100, 100, 100),
                    strict=True,
                )
            }
            samples.append(
                {
                    **metrics_dict,
                    **{name: utility(metrics, w) for name, w in profiles.items()},
                }
            )
        buckets[tier].append({k: average([s[k] for s in samples]) for k in samples[0]})
    groups = {
        i: {k: average([r[k] for r in rows]) for k in rows[0]}
        for i, rows in buckets.items()
    }
    return {k: average([g[k] for g in groups.values()]) for k in groups[1]}, groups


def paired(run, profiles, selected):
    variants = run.get("alternatives", {})
    if not variants:
        return None
    ids = run["comparison_ids"]
    tiers = {k: TIERS[k] for k in ids}
    if len(ids) != len(tiers) or run["effort"] in variants:
        raise ValueError("duplicate comparison")
    base = {k: run["tasks"][k] for k in ids}
    out = {}
    for effort, tasks in [(run["effort"], base), *variants.items()]:
        if tasks.keys() != base.keys() or any(
            {r["repeat"] for r in rows} != {r["repeat"] for r in base[k]}
            for k, rows in tasks.items()
        ):
            raise ValueError("unpaired comparison")
        scores, _ = aggregate(tasks, run["controls"], profiles, tiers)
        for field in ("seconds", "eur"):
            by_case = {
                k: average([r.get(field) for r in rows]) for k, rows in tasks.items()
            }
            scores[field] = average(
                [
                    average([v for k, v in by_case.items() if tiers[k] == i])
                    for i in (1, 2, 3)
                ]
            )
        ref = out.get(run["effort"], {}).get("values", scores)
        out[effort] = {
            "values": scores,
            "delta": {
                k: None if v is None or ref[k] is None else v - ref[k]
                for k, v in scores.items()
            },
        }
    best = {}
    for name in profiles:
        vals = {k: v["values"][name] for k, v in out.items()}
        best[name] = (
            None
            if None in vals.values()
            else [
                k
                for k, v in vals.items()
                if math.isclose(v, max(vals.values()), abs_tol=1e-10)
            ]
        )
    return {
        "tasks": len(ids),
        "levels": out,
        "best": best,
        "selected_best": best[selected],
    }


def rounded(value):
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [rounded(v) for v in value]
    return round(value, 2) if isinstance(value, float) else value


def evaluate(document, selected="B", custom=None):
    lang = document.get("language", "de")
    if document["dataset"] != dataset(lang) or document["version"] != VERSION:
        raise ValueError("incompatible measurements")
    if type(document["repeats"]) is not int or document["repeats"] < 1:
        raise ValueError("invalid repeat count")
    ratios = dict(PRESETS)
    if custom is not None:
        ratios["custom"] = custom
        selected = "custom"
    profiles = {k: weights(v) for k, v in ratios.items()}
    results = []
    seen = set()
    contexts = {
        (r.get("fixture"), tuple(sorted(r.get("judges", []))))
        for r in document["models"]
    }
    if len(contexts) > 1:
        raise ValueError("incompatible fixtures or judges")
    for run in document["models"]:
        if run.get("language", lang) != lang:
            raise ValueError("language mismatch")
        if run["model"] in seen:
            raise ValueError("duplicate candidate")
        seen.add(run["model"])
        tasks = run["tasks"]
        if any(
            {x["repeat"] for x in r} != set(range(document["repeats"]))
            for r in tasks.values()
        ):
            raise ValueError("incomplete repetitions")
        scores, groups = aggregate(tasks, run["controls"], profiles)
        results.append(
            dict(
                model=run["model"],
                effort=run["effort"],
                score=scores[selected],
                profile=run.get("profile"),
                judges=run.get("judges"),
                fixture=run.get("fixture"),
                scores=scores,
                tiers=groups,
                reasoning=paired(run, profiles, selected),
                attempts=sum(map(len, tasks.values())),
                seconds=average_total(tasks, "seconds"),
                eur=average_total(tasks, "eur"),
                legacy_quality=run.get("legacy_quality"),
            )
        )
    if not results:
        raise ValueError("no results")
    results.sort(
        key=lambda r: r["score"] if r["score"] is not None else -1, reverse=True
    )
    return rounded(
        dict(
            version=VERSION,
            dataset=dataset(lang),
            language=lang,
            scope=document["scope"],
            basis=document["basis"],
            selected=selected,
            weights=ratios,
            reference_seconds=SECONDS,
            reference_eur=EUR,
            results=results,
        )
    )


def average_total(tasks, field):
    values = [average([r.get(field) for r in rows]) for rows in tasks.values()]
    return None if None in values else sum(values)


def from_panel(
    folder, extension, reviewers, model, effort, controls, eur, fees=None, subset=None
):
    rows, missing = collect(folder, extension)
    expected = set(TIERS if subset is None else subset)
    rows = [r for r in rows if r["case"]["id"] in expected]
    if not rows or len(rows) != len(expected):
        raise ValueError("missing results")
    if fees is not None and set(fees) != expected:
        raise ValueError("incomplete fees")
    if len({r.get("profile") for r in rows}) != 1:
        raise ValueError("mixed execution profiles")
    panel = combine(rows, reviewers)
    tasks = {}
    for row in rows:
        if row.get("requested_options") is not None and row["status"] == "error":
            raise ValueError("unresolved run error")
        if row.get("template_effort") != effort:
            raise ValueError("effort mismatch")
        k = row["case"]["id"]
        vote = panel["cases"][k]
        tasks[k] = [
            dict(
                repeat=0,
                quality=vote["mean"],
                seconds=row["seconds"],
                eur=eur if fees is None else fees[k],
                status="auto_zero" if review_item(row)["failed"] else "rated",
            )
        ]
    return dict(
        model=model,
        candidate=rows[0]["model"],
        language=next(
            (
                x["case"].get("language", "de")
                for x in rows
                if x["case"]["suite"] not in ("business", "writing")
            ),
            None,
        ),
        profile=rows[0].get("profile"),
        judges=sorted(reviewers),
        fixture=next(
            (x.get("fixture_sha256") for x in rows if x["case"]["suite"] == "research"),
            None,
        ),
        effort=effort,
        controls=controls,
        legacy_quality=panel["quality"],
        tasks=tasks,
    )


def markdown(result):
    def fmt(x):
        return "—" if x is None else f"{x:.2f}"

    lines = [
        "# DayJob Score / 100 — " + result["selected"],
        result["scope"],
        result["basis"],
        "| Model | Effort | Score | A | B | C | Quality | Performance | T1 | T2 | T3 |\n|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in result["results"]:
        nums = [
            r["score"],
            *(r["scores"][k] for k in ("A", "B", "C", "quality", "performance")),
            *(r["tiers"][i][result["selected"]] for i in (1, 2, 3)),
        ]
        lines[-1] += (
            "\n| "
            + r["model"]
            + " | "
            + r["effort"]
            + " | "
            + " | ".join(map(fmt, nums))
            + " |"
        )
    for r in result["results"]:
        if r["reasoning"]:
            lines.append(
                "## "
                + r["model"]
                + " — paired reasoning ("
                + str(r["reasoning"]["tasks"])
                + " tasks)"
            )
            lines.append(
                "| Effort | Q | ΔQ | Seconds | Δs | EUR | A | B | C | Selected | ΔScore |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
            )
            for level, pair in r["reasoning"]["levels"].items():
                v = pair["values"]
                d = pair["delta"]
                w = result["selected"]
                lines[-1] += (
                    "\n| "
                    + level
                    + " | "
                    + " | ".join(
                        map(
                            fmt,
                            [
                                v["quality"],
                                d["quality"],
                                v["seconds"],
                                d["seconds"],
                                v["eur"],
                                v["A"],
                                v["B"],
                                v["C"],
                                v[w],
                                d[w],
                            ],
                        )
                    )
                    + " |"
                )
    lines += [
        "Weights Q/T/P/D (%): " + json.dumps(result["weights"]),
        "Reference seconds: " + str(SECONDS) + "; EUR: " + str(EUR) + ". " + VERSION,
    ]
    return "\n\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("measurements", type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--weights", choices=PRESETS, default="B")
    g.add_argument("--custom", type=float, nargs=4, metavar=("Q", "T", "P", "D"))
    p.add_argument("--markdown", action="store_true")
    args = p.parse_args()
    result = evaluate(
        json.loads(args.measurements.read_text()), args.weights, args.custom
    )
    print(
        markdown(result).rstrip()
        if args.markdown
        else json.dumps(result, indent=2, ensure_ascii=False)
    )


if __name__ == "__main__":
    main()

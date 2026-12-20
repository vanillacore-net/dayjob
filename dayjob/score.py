"""DayJob fixed-scale scorecard. No relative ranks and no automatic style grades."""

import argparse
import hashlib
import json
import secrets
from pathlib import Path
from statistics import mean

from . import business
from .languages import catalog
from .report import summarize
from .work import CASES

RUBRICS = {
    "everyday": [
        "Facts and arithmetic",
        "Reasoning",
        "Constraints",
        "Actionability",
        "Clarity",
    ],
    "social": [
        "Factual fidelity",
        "Channel and audience",
        "Distinctive voice",
        "Useful call to action or response",
        "Format and length",
    ],
    "research": [
        "Factual accuracy",
        "Source quality and independence",
        "Claims supported by cited pages",
        "Recency and uncertainty",
        "Decision-useful synthesis",
    ],
    "workflow": [
        "Preserve facts across turns",
        "Apply corrections",
        "Discretion and authority",
        "Audience and tone",
        "Practical next steps",
    ],
    "office": [
        "Data integrity",
        "Calculations or factual accuracy",
        "Completeness",
        "Format and artifact usability",
        "Decision quality",
    ],
    "steuerung": [
        "Task decomposition",
        "Assignment and scope",
        "Reconcile conflicting reports",
        "Verify evidence and release gates",
        "Actionable synthesis",
    ],
    **business.RUBRIC,
}
REFERENCES = {
    "analyse": "46 bookings; revenue 74450, costs 34475, contribution 39975. Q2 North costs 11150.",
    "praesentation": "Five slides. Revenue 74450, contribution 39975, 46 bookings, two cancellations and one duplicate.",
    "extraktion": "1666 payable. R102 blocked; G104 negative. Count R101 once.",
    "kundenangebot": "23400 net; no disclosure of 19500. Two tests, test data by week two.",
    "steuerung": "23400 net, 600 headroom. No release without evidence.",
}
VERSION = "dayjob-score-v1"


def group(case):
    if case["suite"] in business.RUBRIC:
        return case["suite"] + "-" + case["language"]
    return case["suite"]


def pct(values):
    return round(100 * mean(values), 2) if values else None


def technical(report, tracks=None):
    result = {}
    for t in report["tasks"]:
        category = t["suite"]
        steps = t["steps"]
        bucket = result.setdefault(category, {"done": [], "pp": [], "tg": []})
        if category == "context":
            c = steps[0]
            bucket["done"].append(
                bool(
                    c.get("answer_ok")
                    and not c.get("error")
                    and c.get("finish") != "length"
                )
            )
        else:
            bucket["done"].append(t["status"] == "review")
        for k, field, ref in [("pp", "prefill_tps", 500), ("tg", "decode_tps", 50)]:
            bucket[k].extend(
                min(1, max(0, c[field] / ref))
                for c in steps
                if c.get(field) is not None
            )
    scores = {
        k: {
            "n": len(v["done"]),
            "completion_or_marker": pct(v["done"]),
            "pp": pct(v["pp"]),
            "tg": pct(v["tg"]),
            "pp_calls": len(v["pp"]),
            "tg_calls": len(v["tg"]),
        }
        for k, v in result.items()
    }
    if tracks is not None:
        if tracks["mode"] != "live":
            raise ValueError("demo cannot be scored")
        for k, v in tracks["results"].items():
            checks = list(v.get("checks", {}).values())
            scores["track-" + k] = {
                "checks": pct(checks) if checks else 0,
                "n": len(checks),
            }
    return scores


def collect(folder, extension=None):
    records = []
    missing = []
    model = None
    research = set()
    detected = {
        json.loads(f.read_text())["case"].get("language", "de")
        for f in folder.glob("*/result.json")
        if f.parent.name in CASES
    }
    if len(detected) > 1:
        raise ValueError("mixed base languages")
    for root, expected in [
        (folder, catalog(next(iter(detected), "de")).values()),
        (extension, business.cases()),
    ]:
        if root is None:
            continue
        for case in expected:
            path = root / case["id"] / "result.json"
            if not path.exists():
                missing.append(case["id"])
                continue
            row = json.loads(path.read_text())
            model = model or row["model"]
            if row["model"] != model or row["case"] != case:
                raise ValueError("model or scenario mismatch: " + case["id"])
            if case["suite"] == "research":
                research.add((row.get("research_mode"), row.get("fixture_sha256")))
            records.append(row)
    if len(research) > 1:
        raise ValueError("mixed research inputs")
    return records, missing


def review_item(row):
    c = row["case"]
    failed = row["status"] != "review" or not row.get("answer", "").strip()
    return {
        "prompt": c["steps"],
        "answer": row.get("answer", ""),
        "history": row.get("history", []),
        "sources": row.get("sources", []),
        "reference": c.get("key") or REFERENCES.get(c["id"]) or c.get("criteria", []),
        "criteria": RUBRICS.get(c["id"], RUBRICS[c["suite"]]),
        "failed": failed,
        "points": [0] * 5 if failed else [None] * 5,
        "notes": "",
    }


def make_sheet(rows):
    mapping = {}
    items = []
    for row in rows:
        ticket = secrets.token_hex(12)
        mapping[ticket] = row["case"]["id"]
        items.append({"ticket": ticket, **review_item(row)})
    secrets.SystemRandom().shuffle(items)
    return {"version": VERSION, "anchors": business.ANCHORS, "items": items}, mapping


def grade(rows, sheet, mapping):
    by_id = {r["case"]["id"]: r for r in rows}
    seen = set()
    parts = {}
    points = {}
    if (
        not rows
        or len(by_id) != len(rows)
        or sheet["version"] != VERSION
        or set(mapping.values()) != set(by_id)
        or len(mapping) != len(rows)
    ):
        raise ValueError("invalid coverage")
    for item in sheet["items"]:
        k = mapping[item["ticket"]]
        row = by_id[k]
        expected = review_item(row)
        ratings = item["points"]
        if k in seen or any(
            item.get(f) != v
            for f, v in expected.items()
            if f not in ("points", "notes")
        ):
            raise ValueError("duplicate or modified entry")
        if (
            len(ratings) != 5
            or any(type(x) is not int or not 0 <= x <= 4 for x in ratings)
            or (expected["failed"] and any(ratings))
        ):
            raise ValueError("invalid rating: " + k)
        seen.add(k)
        points[k] = 5 * sum(ratings)
        parts.setdefault(group(row["case"]), []).append(points[k])
    if seen != set(by_id):
        raise ValueError("missing review")
    scores = {k: round(mean(v), 2) for k, v in parts.items()}
    return {
        "version": VERSION,
        "quality": round(mean(mean(v) for v in parts.values()), 2),
        "groups": scores,
        "cases": points,
    }


def scorecard(folder, extension=None, tracks=None):
    rows, missing = collect(folder, extension)
    report = summarize(folder)
    if extension:
        report["tasks"] += summarize(extension)["tasks"]
    if tracks and (not rows or tracks.get("model") != rows[0]["model"]):
        raise ValueError("track model mismatch")
    usable = [
        r for r in rows if r["status"] == "review" and r.get("answer", "").strip()
    ]
    return {
        "version": VERSION,
        "model": rows[0]["model"] if rows else None,
        "scope": "extended-141" if extension else "base-101",
        "completed": len(rows),
        "missing": missing,
        "reviewable": len(usable),
        "completion": None if missing else pct([r in usable for r in rows]),
        "quality": None,
        "technical": technical(report, tracks),
        "research_inputs": sorted(
            {
                str(r.get("fixture_sha256") or r.get("research_mode"))
                for r in rows
                if r["case"]["suite"] == "research"
            }
        ),
        "dataset": hashlib.sha256(
            json.dumps([r["case"] for r in rows], sort_keys=True).encode()
        ).hexdigest(),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--business", type=Path)
    p.add_argument("--tracks", type=Path)
    p.add_argument(
        "--review",
        type=Path,
        help="new directory for blind ballot or existing completed ballot",
    )
    args = p.parse_args()
    if not args.folder.is_dir():
        p.error("missing run directory")
    card = scorecard(
        args.folder,
        args.business,
        json.loads(args.tracks.read_text()) if args.tracks else None,
    )
    if args.review:
        if card["missing"]:
            p.error("incomplete run: no final grade")
        rows, _ = collect(args.folder, args.business)
        folder = args.review
        if not folder.exists():
            folder.mkdir(parents=True)
            sheet, key = make_sheet(rows)
            for name, obj in [("blind", sheet), ("key", key)]:
                (folder / (name + ".json")).write_text(
                    json.dumps(obj, ensure_ascii=False, indent=2)
                )
        else:
            card.update(
                grade(
                    rows,
                    json.loads((folder / "blind.json").read_text()),
                    json.loads((folder / "key.json").read_text()),
                )
            )
    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()

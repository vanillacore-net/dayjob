"""DayJob Business v1: matched bilingual briefs and anchored blind review."""

import argparse
import hashlib
import json
import re
import secrets
from pathlib import Path

DATA = Path(__file__).with_name("business.json").read_bytes()
VERSION = "business-v1-" + hashlib.sha256(DATA).hexdigest()[:12]
RUBRIC = {
    "business": [
        "Facts and calculations / Fakten und Rechnung",
        "Decision and rationale / Entscheidung und Begründung",
        "Trade-offs and alternatives / Zielkonflikte und Alternativen",
        "Risk and uncertainty / Risiken und Unsicherheit",
        "Actionable next steps / Umsetzbarkeit",
    ],
    "writing": [
        "Factual fidelity and discretion / Sachtreue und Diskretion",
        "Audience and tone / Zielgruppe und Ton",
        "Idiomatic language / Natürlichkeit",
        "Clarity and concision / Klarheit und Prägnanz",
        "Brief and format / Auftrag und Format",
    ],
}
ANCHORS = {
    "0": "Missing, harmful or wrong / fehlt, schädlich oder falsch",
    "1": "Major rewrite / grundlegend überarbeiten",
    "2": "Substantive corrections / inhaltliche Korrekturen nötig",
    "3": "Minor edits / kleine Änderungen",
    "4": "Ready to use / direkt verwendbar",
}


def cases():
    for i, brief in enumerate(json.loads(DATA)):
        for suite, index in [("business", 1), ("writing", 2)]:
            for lang in ["de", "en"] if i % 2 == 0 else ["en", "de"]:
                intro = (
                    "Antworte auf Deutsch." if lang == "de" else "Respond in English."
                )
                text = brief[lang]
                yield {
                    "id": f"{suite}-{brief['id']}-{lang}",
                    "suite": suite,
                    "language": lang,
                    "version": VERSION,
                    "steps": [f"{intro}\n{text[0]}\n{text[index]}"],
                    "key": brief["key"],
                    "numbers": brief.get("numbers", []) if index == 1 else [],
                    "limit": brief.get("limit") if index == 2 else None,
                }


def signals(case, answer):
    # Evidence for reviewers, not a proxy for language quality.
    words = len(answer.split())
    amounts = set()
    for x in re.findall(
        r"(?<!\d)(?:\d{1,3}(?:[., \u202f\xa0]\d{3})+|\d+)(?!\d)", answer
    ):
        amounts.add(int(re.sub(r"\D", "", x)))
    return {
        "words": words,
        "within_limit": words <= case["limit"] if case["limit"] else None,
        "amounts_not_found": [n for n in case["numbers"] if n not in amounts],
    }


def ballot(folder):
    entries = []
    mapping = {}
    for case in cases():
        p = folder / case["id"] / "result.json"
        d = json.loads(p.read_text(encoding="utf8"))
        if d["case"] != case:
            raise ValueError("incompatible case: " + case["id"])
        ticket = secrets.token_hex(10)
        mapping[ticket] = case["id"]
        failed = d["status"] != "review" or not d.get("answer", "").strip()
        entries.append(
            {
                "ticket": ticket,
                "prompt": case["steps"][0],
                "answer": d.get("answer", ""),
                "reference": case["key"],
                "evidence": signals(case, d.get("answer", "")),
                "criteria": RUBRIC[case["suite"]],
                "points": [0] * 5 if failed else [None] * 5,
                "failed": failed,
                "notes": "",
            }
        )
    secrets.SystemRandom().shuffle(entries)
    return {"version": VERSION, "anchors": ANCHORS, "items": entries}, mapping


def score(sheet, mapping):
    expected = {c["id"]: c for c in cases()}
    if (
        sheet["version"] != VERSION
        or set(mapping.values()) != set(expected)
        or len(mapping) != len(expected)
    ):
        raise ValueError("incomplete or incompatible benchmark")
    seen = set()
    totals = {}
    results = {}
    for item in sheet["items"]:
        k = mapping[item["ticket"]]
        c = expected[k]
        pts = item["points"]
        if (
            k in seen
            or len(pts) != 5
            or any(type(x) is not int or x not in range(5) for x in pts)
        ):
            raise ValueError("duplicate or unscored case: " + k)
        if item["failed"] and any(pts):
            raise ValueError("failed case must score zero")
        seen.add(k)
        value = 5 * sum(pts)
        results[k] = value
        group = c["suite"] + "-" + c["language"]
        totals.setdefault(group, []).append(value)
    if seen != set(expected):
        raise ValueError("missing ratings")
    parts = {k: sum(v) / len(v) for k, v in totals.items()}
    return {
        "version": VERSION,
        "overall": sum(parts.values()) / 4,
        "scores": parts,
        "cases": results,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--score", action="store_true")
    args = p.parse_args()
    folder = args.folder
    sheet = folder / "blind.json"
    key = folder / "key.json"
    if args.score:
        obj = json.loads(sheet.read_text())
        mapping = json.loads(key.read_text())
        result = score(obj, mapping)
        for item in obj["items"]:
            case_id = mapping[item["ticket"]]
            row = json.loads((folder / case_id / "result.json").read_text())
            if (
                row.get("answer", "") != item["answer"]
                or row["case"]["steps"][0] != item["prompt"]
                or item["failed"]
                != (row["status"] != "review" or not row.get("answer", "").strip())
            ):
                raise ValueError("source mismatch")
        (folder / "scores.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result["scores"]), result["overall"])
        return
    if key.exists() or sheet.exists():
        p.error("ballot already exists")
    obj, mapping = ballot(folder)
    key.write_text(json.dumps(mapping, indent=2))
    sheet.write_text(json.dumps(obj, ensure_ascii=False, indent=2))
    print(sheet)

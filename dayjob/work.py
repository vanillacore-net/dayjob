"""Run the German work samples. Quality is reviewed, not inferred from HTTP 200."""

import argparse
import ipaddress
import json
import os
import socket
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .research import investigate

CASES = {
    row["id"]: row
    for row in json.loads(
        Path(__file__).with_name("scenarios.json").read_text(encoding="utf8")
    )
}


def fetch(query, read=False, news=False):
    if read:
        url = urlsplit(query)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.port not in (443, None)
        ):
            raise ValueError("not a public HTTPS page")
        if not all(
            ipaddress.ip_address(a[4][0]).is_global
            for a in socket.getaddrinfo(url.hostname, 443)
        ):
            raise ValueError("nonpublic address")
        key = os.getenv("DAYJOB_SCRAPE_KEY")
        response = httpx.post(
            os.environ["DAYJOB_SCRAPE_URL"],
            json={"url": query, "formats": ["markdown"], "onlyMainContent": True},
            headers={"Authorization": "Bearer " + key} if key else {},
            timeout=50,
        )
        data = response.raise_for_status().json()["data"]
        return {"url": query, "body": data["markdown"][:5500]}
    params = {"q": query, "language": "de-DE", "format": "json"}
    if news:
        params.update(categories="news", time_range="week")
    data = (
        httpx.get(os.environ["DAYJOB_SEARCH_URL"], params=params, timeout=25)
        .raise_for_status()
        .json()
    )
    return [
        {k: str(x.get(k, ""))[:320] for k in ("url", "title", "content")}
        for x in data["results"]
        if x.get("url", "").startswith("https://")
    ][:8]


def execute(case, ask, folder, search=fetch):
    steps = case["steps"]
    name = case["id"]
    suite = case["suite"]
    history = []
    notes = []
    opened = []
    if suite == "research":
        answer = investigate(name, steps[0], ask, search, notes, opened)
        if not any(x.get("body") for x in opened):
            return {
                "status": "no_evidence",
                "answer": answer,
                "search": notes,
                "sources": opened,
            }
    elif suite == "office":
        from .artifacts import office

        answer = office(name, ask, folder, steps[0])
    else:
        for step in steps:
            answer = ask(
                "".join(f"Auftrag: {q}\nAntwort: {a}\n" for q, a in history) + step
            )
            history.append((step, answer))
    return {
        "status": "review",
        "answer": answer,
        "history": history,
        "search": notes,
        "sources": opened,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--list", action="store_true")
    p.add_argument("--model")
    p.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    p.add_argument("--out", type=Path)
    p.add_argument("--case", choices=CASES, action="append")
    p.add_argument(
        "--suite", choices=["all", *sorted({x["suite"] for x in CASES.values()})]
    )
    args = p.parse_args()
    selected = [
        v
        for k, v in CASES.items()
        if (not args.case or k in args.case) and args.suite in (None, "all", v["suite"])
    ]
    if args.list:
        for row in selected:
            print(row["id"], row["suite"], row["steps"][0][:72])
        return 0
    if not (args.model and args.out and selected and (args.case or args.suite)):
        p.error("select --model, --out and --case or --suite")
    if any(c["suite"] == "research" for c in selected) and not all(
        os.getenv(k) for k in ("DAYJOB_SEARCH_URL", "DAYJOB_SCRAPE_URL")
    ):
        p.error("configure DAYJOB_SEARCH_URL and DAYJOB_SCRAPE_URL for live research")
    key = os.getenv("DAYJOB_API_KEY")
    failed = False
    args.out.mkdir(parents=True, exist_ok=False)
    with httpx.Client(
        timeout=900, headers={"Authorization": "Bearer " + key} if key else {}
    ) as client:

        def ask(prompt):
            result = (
                client.post(
                    args.base_url.rstrip("/") + "/chat/completions",
                    json={
                        "model": args.model,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                .raise_for_status()
                .json()
            )
            choice = result["choices"][0]
            answer = choice["message"]["content"]
            if (
                choice.get("finish_reason") == "length"
                or not answer
                or not answer.strip()
            ):
                raise ValueError("incomplete answer")
            return answer.strip()

        for case in selected:
            folder = args.out / case["id"]
            folder.mkdir()
            start = time.monotonic()
            try:
                result = execute(case, ask, folder)
            except Exception as exc:  # noqa: BLE001 - record failure and continue the suite
                result = {"status": "error", "error": type(exc).__name__}
            result.update(
                model=args.model, case=case, seconds=round(time.monotonic() - start, 3)
            )
            (folder / "result.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
            )
            print(case["id"], result["status"], result["seconds"], flush=True)
            failed |= result["status"] != "review"
    return int(failed)

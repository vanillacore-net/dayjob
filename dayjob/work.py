"""Run localized work samples. Quality is reviewed, not inferred from HTTP 200."""

import argparse
import ipaddress
import json
import os
import socket
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .business import cases as business_cases
from .frozen import Frozen
from .languages import catalog, localized
from .perf import Chat, sweep
from .report import summarize
from .research import investigate

CASES = {
    row["id"]: row
    for row in json.loads(
        Path(__file__).with_name("scenarios.json").read_text(encoding="utf8")
    )
}


def fetch(query, read=False, news=False, language="de"):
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
    params = {
        "q": query,
        "language": {"de": "de-DE", "en": "en-US"}[language],
        "format": "json",
    }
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


def execute(case, ask, folder, search=fetch, frozen=None):
    steps = case["steps"]
    name = case["id"]
    suite = case["suite"]
    history = []
    notes = []
    opened = []
    lang = case.get("language", "de")
    if suite == "research":
        if lang == "en" and search is fetch:
            from functools import partial

            search = partial(fetch, language=lang)
        if frozen:
            search = frozen.for_case(name)
        answer = investigate(
            name,
            steps[0],
            lambda text: ask(localized(text, lang)),
            search,
            notes,
            opened,
            frozen.now if frozen else None,
        )
        if not any(x.get("body") for x in opened):
            return {
                "status": "no_evidence",
                "answer": answer,
                "search": notes,
                "sources": opened,
            }
    elif suite == "office":
        from .artifacts import office

        answer = office(name, lambda text: ask(localized(text, lang)), folder, steps[0])
    else:
        for step in steps:
            answer = ask(
                "".join(
                    (
                        f"Task: {q}\nAnswer: {a}\n"
                        if lang == "en"
                        else f"Auftrag: {q}\nAntwort: {a}\n"
                    )
                    for q, a in history
                )
                + step
            )
            history.append((step, answer))
    return {
        "status": "review",
        "answer": answer,
        "history": history,
        "search": notes,
        "sources": opened,
    }


def measured_case(case, folder, frozen, measure):
    calls = []

    def ask(prompt):
        capture = []
        metrics = measure(prompt, capture=capture)
        metrics.pop("answer_ok", None)
        total, cached = metrics.get("prompt_tokens"), metrics.get("cached_tokens")
        if total is not None and cached is not None and 0 <= cached <= total:
            metrics.setdefault("new_tokens", total - cached)
        calls.append(metrics)
        if metrics.get("finish") == "length" or not capture or not capture[0].strip():
            raise ValueError("incomplete answer")
        return capture[0].strip()

    start = time.monotonic()
    try:
        result = execute(case, ask, folder, frozen=frozen)
    except Exception as exc:  # noqa: BLE001 - record failure and continue the suite
        result = {"status": "error", "error": type(exc).__name__}
    result.update(calls=calls, seconds=round(time.monotonic() - start, 3), case=case)
    if case["suite"] == "research":
        result["research_mode"] = "frozen" if frozen else "live"
        if frozen:
            result["fixture_sha256"] = frozen.digest
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--list", action="store_true")
    p.add_argument("--language", choices=["en", "de"], default="en")
    p.add_argument(
        "--frozen",
        type=Path,
        help="Mock search and scraping from a local JSON fixture; no web fallback",
    )
    p.add_argument("--model")
    p.add_argument(
        "--template-effort",
        help="Set chat_template_kwargs.reasoning_effort on compatible servers",
    )
    p.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    p.add_argument("--out", type=Path)
    p.add_argument("--case", choices=CASES, action="append")
    p.add_argument(
        "--suite",
        choices=[
            "all",
            "business-writing",
            *sorted({x["suite"] for x in CASES.values()}),
        ],
    )
    args = p.parse_args()
    selected = [
        v
        for k, v in catalog(args.language).items()
        if (not args.case or k in args.case) and args.suite in (None, "all", v["suite"])
    ]
    if args.suite == "business-writing":
        if args.case:
            p.error("business-writing runs all matched pairs; omit --case")
        selected = list(business_cases())
    if args.list:
        for row in selected:
            print(row["id"], row["suite"], row["steps"][0].replace("\n", " ")[:72])
        return 0
    if not (args.model and args.out and selected and (args.case or args.suite)):
        p.error("select --model, --out and --case or --suite")
    frozen = Frozen(args.frozen) if args.frozen else None
    if frozen:
        if frozen.language != args.language:
            p.error("fixture language mismatch")
        missing = [
            c["id"]
            for c in selected
            if c["suite"] == "research" and c["id"] not in frozen.pages
        ]
        if missing:
            p.error("missing frozen sources for: " + ", ".join(missing))
    elif any(c["suite"] == "research" for c in selected) and not all(
        os.getenv(k) for k in ("DAYJOB_SEARCH_URL", "DAYJOB_SCRAPE_URL")
    ):
        p.error("configure DAYJOB_SEARCH_URL and DAYJOB_SCRAPE_URL for live research")
    key = os.getenv("DAYJOB_API_KEY")
    failed = False
    args.out.mkdir(parents=True, exist_ok=False)
    with httpx.Client(
        timeout=httpx.Timeout(30.0, read=None),
        headers={"Authorization": "Bearer " + key} if key else {},
    ) as client:
        chat = Chat(client, args.model, args.template_effort)
        chat.endpoint = args.base_url.rstrip("/") + "/chat/completions"
        if args.suite == "all" and not args.case:
            try:
                client.base_url = args.base_url.removesuffix("/").removesuffix("/v1")
                sweep(
                    args.model,
                    chat.count,
                    chat.measure,
                    args.out / "performance.jsonl",
                    language=args.language,
                )
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                print("Calibration unavailable:", type(exc).__name__)
                failed = True

        for case in selected:
            folder = args.out / case["id"]
            folder.mkdir()
            result = measured_case(case, folder, frozen, chat.measure)
            result.update(model=args.model, template_effort=args.template_effort)
            (folder / "result.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
            )
            print(case["id"], result["status"], result["seconds"], flush=True)
            failed |= result["status"] != "review"
    report = summarize(args.out)
    report.update(
        model=args.model,
        template_effort=args.template_effort,
        language="de+en" if args.suite == "business-writing" else args.language,
    )
    (args.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return int(failed)

"""Run the 555-trial paired coding design, preserving full-matrix evidence."""

import argparse
import concurrent.futures
import fcntl
import hashlib
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import httpx

from .classic import corpus
from .coding import VERSION, trial
from .coding_report import plan
from .repos import repositories

# random.Random(42).sample on each sorted stratum; freeze IDs for all candidates.
SAMPLE = frozenset(
    "python-fix75 python-fix109 python-fix10 python-fix91 python-dot_dsl python-beer_song python-pig_latin python-paasio javascript-zipper javascript-connect javascript-beer-song javascript-palindrome-products commands artifacts billing inventory".split()
)
PROFILES = {
    "qwen38-27b": ("template", "xhigh", ["off", "low", "medium", "xhigh"]),
    "qwen4-35b-a3b": ("strata", "high", ["off", "low", "high", "xhigh"]),
}


def compact_plan(full, primary):
    selected = {
        f: s
        for f, s in full.items()
        if s["config"]["effort"] == primary or s["case"] in SAMPLE
    }
    if (
        len(full) != 1500
        or len(selected) != 555
        or len({s["case"] for s in selected.values()}) != 113
    ):
        raise ValueError("unexpected corpus or matrix")
    return selected


def atomic(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def prepare(args):
    adapter, primary, levels = PROFILES[args.profile]
    options = SimpleNamespace(
        profile=args.profile,
        model=args.model,
        adapter=adapter,
        effort=levels,
        seed=42,
        temperature=None,
        budget=16,
        mode=["solo", "team"],
        repeats=3,
    )
    cases = {c["id"]: c for c in [*repositories(), *corpus(args.corpus.resolve())]}
    full = plan(list(cases.values()), options)
    if json.loads((args.source / "manifest.json").read_text()) != full:
        raise ValueError("source manifest mismatch")
    selected = compact_plan(full, primary)
    configs = {}
    for key, c in cases.items():
        configs[key] = hashlib.sha256(
            json.dumps(
                {k: v for k, v in c.items() if k not in ("grader", "root")},
                sort_keys=True,
            ).encode()
        ).hexdigest()
    pending = []
    reuse = []
    for filename, spec in selected.items():
        cfg = dict(spec["config"], digest=configs[spec["case"]], version=VERSION)
        dest = args.out / filename
        source = args.source / filename
        if dest.exists() or source.exists():
            path = dest if dest.exists() else source
            row = json.loads(path.read_text())
            if row["config"] != cfg or any(
                row[k] != spec[k] for k in ("case", "level", "track")
            ):
                raise ValueError("incompatible observation " + filename)
            if (
                path == source
                and row["status"] == "inference"
                and row.get("error") in ("ConnectTimeout", "ConnectError")
                and len(row["trace"]) == 1
            ):
                pending.append((dest, cases[spec["case"]], cfg))
            elif path == source:
                reuse.append((dest, row))
        else:
            pending.append((dest, cases[spec["case"]], cfg))
    return primary, selected, reuse, pending


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "out", "corpus"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--profile", choices=PROFILES, required=True)
    p.add_argument("--base-url", required=True)
    p.add_argument("--workers", type=int, choices=[1, 2], default=2)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    if args.source.resolve() == args.out.resolve():
        p.error("new output directory required")
    if args.check:
        primary, selected, reuse, pending = prepare(args)
        print(primary, len(selected), len(reuse), len(pending))
        return
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (args.out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        primary, selected, reuse, pending = prepare(args)
        meta = dict(
            design="paired-555-v1",
            primary=primary,
            workers=args.workers,
            sample=sorted(SAMPLE),
            source=str(args.source.resolve()),
            endpoint_sha256=hashlib.sha256(args.base_url.encode()).hexdigest(),
        )
        meta_path = args.out / "design.meta"
        manifest = args.out / "manifest.json"
        if manifest.exists():
            if (
                json.loads(manifest.read_text()) != selected
                or json.loads(meta_path.read_text()) != meta
            ):
                raise ValueError("resume mismatch")
        else:
            atomic(meta_path, meta)
            atomic(manifest, selected)
        for dest, row in reuse:
            row["execution"] = "imported-serial"
            atomic(dest, row)
        print(
            "primary",
            primary,
            "imported",
            len(reuse),
            "remaining",
            len(pending),
            flush=True,
        )
        key = os.getenv("DAYJOB_API_KEY")
        headers = {"Authorization": "Bearer " + key} if key else {}

        def execute(job):
            dest, case, cfg = job
            for attempt in range(3):
                row = trial(client, case, cfg)
                if (
                    attempt == 2
                    or row.get("error") not in ("ConnectTimeout", "ConnectError")
                    or len(row["trace"]) != 1
                ):
                    break
                archive = args.out / "interrupted"
                archive.mkdir(exist_ok=True)
                atomic(archive / (str(time.time_ns()) + "-" + dest.name), row)
                time.sleep(10 * (attempt + 1))
            row.update(execution="paired", workers=args.workers, ended_at=time.time())
            atomic(dest, row)
            print(dest.name, row["status"], flush=True)
            if row["status"] == "sandbox" or row.get("http_status") in (
                400,
                401,
                403,
                404,
            ):
                raise RuntimeError("check backend or sandbox")

        # Prioritize the primary profile and complete the first seed before repeats.
        pending.sort(
            key=lambda job: (
                job[2]["seed"],
                job[2]["effort"] != primary,
                job[1]["track"] != "classic",
            )
        )
        with (
            httpx.Client(
                base_url=args.base_url,
                headers=headers,
                timeout=httpx.Timeout(30, read=2400),
                trust_env=False,
            ) as client,
            concurrent.futures.ThreadPoolExecutor(args.workers) as pool,
        ):
            jobs = iter(pending)
            active = {
                pool.submit(execute, j)
                for j in [next(jobs, None) for _ in range(args.workers)]
                if j
            }
            while active:
                done, active = concurrent.futures.wait(
                    active, return_when=concurrent.futures.FIRST_COMPLETED
                )
                for future in done:
                    future.result()
                for _ in done:
                    job = next(jobs, None)
                    if job:
                        active.add(pool.submit(execute, job))


if __name__ == "__main__":
    main()

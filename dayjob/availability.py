"""Local mutual exclusion and an independent production route probe for coding runs."""

import fcntl
import os
import time
from contextlib import contextmanager
from pathlib import Path

import httpx


@contextmanager
def exclusive():
    root = Path.home() / ".cache" / "dayjob"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / "coding.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            raise RuntimeError(
                "another coding runner is active on this host for this user"
            ) from e
        yield


def probe(client, public_id, expected_id):
    response = client.post(
        "chat/completions",
        json={
            "model": public_id,
            "messages": [{"role": "user", "content": "Reply only OK"}],
            "max_tokens": 64,
            "reasoning_effort": "off",
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    response.raise_for_status()
    payload = response.json()
    if (
        payload.get("model") != expected_id
        or payload["choices"][0]["message"]["content"].strip() != "OK"
    ):
        raise RuntimeError("production model or completion mismatch")


def add_guard(parser):
    parser.add_argument(
        "--production-url", help="Independent production gateway /v1 endpoint"
    )
    parser.add_argument(
        "--production-id", help="Stable public model ID behind that gateway"
    )
    parser.add_argument(
        "--route-check",
        type=Path,
        help="Operator-provided executable verifying independent backend placement",
    )
    parser.add_argument(
        "--window-minutes", type=int, help="Admission window, not a per-request timeout"
    )


@contextmanager
def guarded(args):
    import subprocess

    if (
        not args.production_id
        or not args.production_url
        or not args.route_check
        or not args.window_minutes
        or args.window_minutes < 1
    ):
        raise ValueError(
            "live coding requires a verified production route and an explicit admission window"
        )
    endpoint = httpx.URL(args.production_url)
    if (
        endpoint.scheme != "https"
        or endpoint.userinfo
        or endpoint.host == httpx.URL(args.base_url).host
    ):
        raise ValueError("require a separate HTTPS gateway endpoint")
    key = os.environ["DAYJOB_PRODUCTION_KEY"]
    if not key.strip():
        raise ValueError("empty production credential")
    with (
        exclusive(),
        httpx.Client(
            base_url=endpoint,
            headers={"Authorization": "Bearer " + key},
            timeout=15,
            trust_env=False,
        ) as prod,
    ):
        end = time.monotonic() + 60 * args.window_minutes

        def admit():
            if time.monotonic() >= end:
                raise SystemExit("admission window ended")
            subprocess.run(
                [
                    str(args.route_check.resolve()),
                    args.production_id,
                    args.model,
                    args.base_url,
                ],
                env={
                    k: v
                    for k, v in os.environ.items()
                    if k not in ("DAYJOB_PRODUCTION_KEY", "DAYJOB_API_KEY")
                },
                check=True,
                timeout=15,
            )
            probe(prod, args.production_id, args.model)
            if time.monotonic() >= end:
                raise SystemExit("admission window ended")

        yield admit

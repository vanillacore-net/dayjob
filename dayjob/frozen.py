"""Deterministic, case-scoped mock of search and scrape. Never falls back to HTTP."""

import json
from datetime import datetime
from hashlib import sha256
from pathlib import Path


def preview(page):
    """Use editorial snippets when supplied, otherwise excerpt the source itself."""
    snippet = page.get("snippet")
    if isinstance(snippet, str) and snippet.strip():
        return snippet.strip()
    body = " ".join(page["body"].split())
    if len(body) <= 90:
        return body
    return (body[:90].rsplit(" ", 1)[0] or body[:90]) + "…"


class Frozen:
    def __init__(self, path):
        data = Path(path).read_bytes()
        self.digest = sha256(data).hexdigest()
        fixture = json.loads(data)
        self.now = datetime.fromisoformat(fixture["as_of"])
        if self.now.tzinfo is None:
            raise ValueError("as_of requires a UTC offset")
        self.language = fixture.get("language", "de")
        self.pages = fixture["cases"]
        for name, pages in self.pages.items():
            if not pages or len({p["url"] for p in pages}) != len(pages):
                raise ValueError(f"empty or duplicate sources: {name}")
            for page in pages:
                for field in ("url", "title", "body"):
                    if not isinstance(page[field], str) or not page[field].strip():
                        raise ValueError(f"missing {field}: {name}")

    def for_case(self, name):
        pages = {p["url"]: p for p in self.pages[name]}

        def fetch(query, read=False, news=False):
            if read:
                return {"url": query, "body": pages[query]["body"]}
            # Fixed ranking isolates source choice and synthesis from search quality.
            return [
                {"title": p["title"], "url": p["url"], "content": preview(p)}
                for p in pages.values()
            ]

        return fetch

"""One WorkDay run with a predeclared, balanced reasoning comparison subset."""

import argparse
import json
import os
import re
from pathlib import Path

import httpx

from .frozen import Frozen
from .languages import catalog
from .perf import Chat
from .recipes import FAMILIES
from .recipes import recipe as vendor_recipe
from .sampling import SOURCE, qwen_parameters
from .utility import CATALOG, TIERS, dataset
from .work import measured_case

SAMPLE = (
    "entscheidung",
    "social00",
    "business-discount-de",
    "writing-discount-en",
    "web00",
    "analyse",
)
ALLOWED = {
    "temperature",
    "top_p",
    "top_k",
    "min_p",
    "presence_penalty",
    "repeat_penalty",
    "frequency_penalty",
    "reasoning_effort",
    "chat_template_kwargs",
    "max_tokens",
    "max_completion_tokens",
}


def qwen38(model):
    # The vendor default is xhigh. Reuse the validated llama.cpp sampling recipe.
    levels = {}
    for key in ("off", "low", "medium", "xhigh"):
        params = qwen_parameters(key)
        opts = {
            "enable_thinking": key != "off",
            "preserve_thinking": params["preserve_thinking"],
        }
        if key != "off":
            opts["reasoning_effort"] = key
        levels[key] = dict(
            temperature=params["temperature"],
            chat_template_kwargs=opts,
            **params["sampling"],
        )
    return dict(model=model, source=SOURCE, recommended="xhigh", levels=levels)


def schedule(recipe, language="de"):
    levels = recipe["levels"]
    base = recipe["recommended"]
    if not recipe.get("source") or not recipe.get("model") or base not in levels:
        raise ValueError("missing recipe provenance, model or recommendation")
    if len({json.dumps(x, sort_keys=True) for x in levels.values()}) != len(levels):
        raise ValueError("duplicate reasoning settings")
    for key, options in levels.items():
        if (
            not re.fullmatch("[a-z0-9_-]+", key)
            or not isinstance(options, dict)
            or set(options) - ALLOWED
        ):
            raise ValueError("invalid level or unsupported option")
    ids = list(levels)
    offset = 0
    for case in [*catalog(language).values(), *CATALOG[101:]]:
        if case["id"] not in SAMPLE:
            yield case, base
            continue
        shift = offset % len(ids)
        offset += 1
        for key in ids[shift:] + ids[:shift]:
            yield case, key


def run(client, recipe, folder, frozen, language="de"):
    jobs = list(schedule(recipe, language))
    if frozen.language != language:
        raise ValueError("fixture language mismatch")
    base = recipe["recommended"]
    if {TIERS[k] for k in SAMPLE} != {1, 2, 3}:
        raise ValueError("missing tier")
    if not all(c["id"] in frozen.pages for c in CATALOG if c["suite"] == "research"):
        raise ValueError("missing fixtures")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = dict(
        recipe=recipe,
        dataset=dataset(language),
        language=language,
        fixture=frozen.digest,
        comparison_ids=SAMPLE,
        jobs=[(c["id"], level) for c, level in jobs],
    )
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    for case, level in jobs:
        suite = "business" if case["suite"] in ("business", "writing") else "base"
        target = folder / level / suite / case["id"]
        target.mkdir(parents=True)
        chat = Chat(client, recipe["model"])
        chat.endpoint = "chat/completions"
        chat.options = recipe["levels"][level]
        row = measured_case(case, target, frozen, chat.measure)
        row.update(
            model=recipe["model"],
            template_effort=level,
            profile=recipe["source"],
            requested_options=chat.options,
        )
        (target / "result.json").write_text(json.dumps(row, ensure_ascii=False))
        print(case["id"], level, row["status"], flush=True)
        if row["status"] == "error":
            raise RuntimeError("incomplete run: inspect " + str(target))
    return base


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--recipe", type=Path)
    source.add_argument("--qwen38-27b", metavar="MODEL_ALIAS")
    source.add_argument("--family", choices=FAMILIES)
    p.add_argument("--model")
    p.add_argument("--language", choices=["en", "de"], default="en")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--frozen", required=True, type=Path)
    p.add_argument("--base-url", required=True)
    a = p.parse_args()
    key = os.getenv("DAYJOB_API_KEY")
    with httpx.Client(
        base_url=a.base_url.rstrip("/") + "/",
        headers={"Authorization": "Bearer " + key} if key else {},
        trust_env=False,
        timeout=600,
    ) as client:
        if a.family:
            if not a.model:
                p.error("--family requires --model")
            recipe = vendor_recipe(a.family, a.model)
        else:
            recipe = (
                json.loads(a.recipe.read_text()) if a.recipe else qwen38(a.qwen38_27b)
            )
        run(client, recipe, a.out, Frozen(a.frozen), a.language)


if __name__ == "__main__":
    main()

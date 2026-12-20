"""Pinned recipe families for the Mac Studio candidates. Never infer support from a name alone."""

FAMILIES = {
    "muse": (
        "meta-models/Muse-Glimmer-1.5-30B-GGUF",
        "xhigh",
        ["low", "medium", "high", "xhigh"],
    ),
    "qwen38-flash": (
        "Qwen/Qwen3.8-Flash-Next",
        "xhigh",
        ["off", "low", "medium", "xhigh"],
    ),
    "qwen4": ("Qwen/Qwen4-35B-A3B", "high", ["off", "low", "high", "xhigh"]),
    "hy4": ("tencent/Hy4-Flash", "high", ["high", "no_think"]),
    "glm53": ("zai-org/GLM-5.3-Flash", "max", ["low", "high", "max"]),
    "hydra": ("perplexity-ai/hydra-1-flash", "max", ["low", "high", "max"]),
    "deepseek-v4-flash": ("deepseek-ai/DeepSeek-V4-Flash", "high", ["high", "max"]),
    "step37": ("stepfun-ai/Step-3.7-Flash", "default", ["default"]),
}


def recipe(family, model):
    repo, default, levels = FAMILIES[family]
    out = {}
    for key in levels:
        opts = {"chat_template_kwargs": {"reasoning_effort": key}}
        if family.startswith("qwen"):
            off = key == "off"
            opts.update(
                temperature=0.7 if off else 1.0,
                top_p=0.8 if off else 0.95,
                top_k=20,
                min_p=0.0,
                presence_penalty=1.5 if off else 0.0,
                repeat_penalty=1.0,
            )
            opts["chat_template_kwargs"].update(
                enable_thinking=not off, preserve_thinking=not off
            )
        elif family == "muse":
            opts.update(
                temperature=1.0,
                top_p=0.95,
                top_k=64,
                min_p=0.0,
                repeat_penalty=1.0,
                presence_penalty=0.0,
            )
        elif family == "hy4":
            opts.update(temperature=0.9, top_p=1.0)
        elif family in ("glm53", "hydra"):
            opts.update(temperature=1.0, top_p=0.95, top_k=0, min_p=0.0)
            if family == "glm53":
                opts["chat_template_kwargs"]["clear_thinking"] = True
        elif family == "deepseek-v4-flash":
            opts = dict(temperature=1.0, top_p=1.0, reasoning_effort=key)
        elif family == "step37":
            opts = {}
        out[key] = opts
    return dict(
        model=model,
        source="https://huggingface.co/" + repo,
        recommended=default,
        levels=out,
    )

"""Explicit coding profiles, independent of server sampling defaults."""

SOURCE = "https://huggingface.co/Qwen/Qwen3.8-27B#best-practices"


def sampling(args, effort):
    profile = getattr(args, "profile", "technical")
    if profile == "technical":
        return {
            "profile": profile,
            "temperature": args.temperature if args.temperature is not None else 0,
        }
    if profile == "qwen4-35b-a3b":
        from .recipes import recipe

        if args.adapter != "strata" or args.temperature is not None or args.repeats < 3:
            raise ValueError(
                "Qwen4 requires --adapter strata, three or more repeats and no override"
            )
        vendor = recipe("qwen4", args.model)
        if effort not in vendor["levels"]:
            raise ValueError("Qwen4 supports off, low, high and xhigh")
        params = vendor["levels"][effort]
        opts = params.pop("chat_template_kwargs")
        params["repetition_penalty"] = params.pop("repeat_penalty")
        return dict(
            profile=profile,
            source=vendor["source"],
            temperature=params.pop("temperature"),
            sampling=params,
            preserve_thinking=opts["preserve_thinking"],
        )
    if (
        profile != "qwen38-27b"
        or args.adapter != "template"
        or args.temperature is not None
    ):
        raise ValueError(
            "qwen38-27b requires --adapter template and no temperature override"
        )
    if effort not in ("off", "low", "medium", "xhigh"):
        raise ValueError("Qwen3.8: select off, low, medium or xhigh explicitly")
    if args.repeats < 3:
        raise ValueError("DayJob quality protocol requires at least three repeats")
    return qwen_parameters(effort)


def qwen_parameters(effort):
    if effort not in ("off", "low", "medium", "xhigh"):
        raise ValueError("unsupported Qwen3.8 reasoning level")
    off = effort == "off"
    return dict(
        profile="qwen38-27b",
        source=SOURCE,
        temperature=0.7 if off else 1.0,
        sampling=dict(
            top_p=0.80 if off else 0.95,
            top_k=20,
            min_p=0.0,
            presence_penalty=1.5 if off else 0.0,
            repeat_penalty=1.0,
        ),
        preserve_thinking=not off,
    )

"""Import reviewed DayJob work runs, never raw texts, as portable utility inputs."""

import argparse
import json
from pathlib import Path

from .utility import VERSION, dataset, evaluate, from_panel


def export(config, root):
    models = []
    for spec in config["models"]:
        model = spec["model"]

        def load(run, subset=None, model=model, spec=spec):
            return from_panel(
                root / run["base"],
                root / run["business"],
                {k: root / v for k, v in run["judges"].items()},
                model,
                run["effort"],
                spec["controls"],
                spec.get("eur"),
                run.get("fees"),
                subset,
            )

        main = load(spec)
        if "alternatives" in spec:
            main["comparison_ids"] = spec["comparison_ids"]
            main["alternatives"] = {}
            for run in spec["alternatives"]:
                alt = load(run, main["comparison_ids"])
                if (
                    alt["candidate"] != main["candidate"]
                    or alt["language"] != main["language"]
                    or alt["judges"] != main["judges"]
                    or alt["profile"] != main["profile"]
                    or (alt["fixture"] and alt["fixture"] != main["fixture"])
                ):
                    raise ValueError("incompatible paired inputs")
                if alt["effort"] in main["alternatives"]:
                    raise ValueError("duplicate effort")
                main["alternatives"][alt["effort"]] = {
                    k: alt["tasks"][k] for k in main["comparison_ids"]
                }
        models.append(main)
    doc = dict(
        version=VERSION,
        dataset=dataset(models[0]["language"]),
        language=models[0]["language"],
        scope=config["scope"],
        basis=config["basis"],
        repeats=1,
        models=models,
    )
    evaluate(doc)
    return doc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    args = p.parse_args()
    print(
        json.dumps(
            export(json.loads(args.config.read_text()), args.config.parent),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

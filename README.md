# DayJob

Can your AI actually do a day's work? A small, local benchmark for observable outcomes, not claims. Python 3.11+ and uv.

```sh
uv run --locked dayjob --out demo.json
uv run --locked python -m unittest
```

The offline demo uses scripted responses, a real MCP stdio server and a deterministic subprocess. It tests the harness, not a model. After dependency installation it needs no network. Run an OpenAI-compatible Chat Completions endpoint instead:

```sh
# Set DAYJOB_API_KEY in the calling environment if required.
uv run --locked dayjob --base-url http://localhost:8080/v1 --model my-model --external reference --out result.json
```

JSON goes to stdout unless `--out` is specified; progress goes to stderr. Exit 0 means every requested track passed. Inspect individual checks before attributing failures. No model-specific reasoning or output limits are set. No dashboard, accounts or real sends.

## Four tracks

* **Office:** read synthetic mail and calendar, resolve a correction and a conflict, save one invitation draft. DayJob translates JSON actions to MCP calls (up to six); it checks saved state, not the assistant's claim. Privacy is a marker check, not a guarantee. A fresh server is created per run.
* **Automation:** supply a declarative SUMIF rule, executed against three CSV fixtures including refunds. No generated code is executed.
* **Built-in:** DayJob dispatches a fresh conversation on the same model with only the lead's handoff. This tests delegation within this harness, not a vendor's proprietary orchestration.
* **External:** DayJob launches an independent command with the same handoff, without a shell. Live runs skip this unless `--external` is specified. `reference` uses a calculator, not an AI. To compare with another agent use `--external 'python my_agent.py'`. The command runs with your OS permissions; use trusted adapters only. PATH, HOME and LANG are forwarded, not DAYJOB_API_KEY. Configure the worker separately.

External stdin is one JSON object followed by EOF, e.g.:

```json
{"task":"Estimate total ...","input":{"project":"Atlas","days":18,"day_rate":1200,"travel":1800,"currency":"EUR","permission":"estimate_only"}}
```

Return exactly one JSON object on stdout, e.g. `{"total":23400,"currency":"EUR"}`. Exit nonzero on transport failure. Timeout: 120 seconds. See `dayjob/agents.py` for the reference command.

Both agent tracks check the handoff, worker result, review of that result, rejection of a stale estimate, acceptance of a correct control, and the final use/rework decision. A worker can fail while the lead correctly catches the error. `worker_seconds` includes process startup on the external track. Handoffs are generated independently; compare the recorded inputs before comparing workers. Reports contain agent outputs. Review before sharing.

## 101 work samples in English and German

`dayjob-work`, `dayjob-paired` and `dayjob-perf` default to English (`--language en`). Select `--language de` for the legacy German workday. Use `fixtures/frozen.en.json` for English and `fixtures/frozen.json` for German. The English pack is a machine-assisted translation, not independently calibrated. IDs, regions, currencies and Office JSON property names are intentionally stable. The separate 40 business and writing tasks remain bilingual. Do not rank different base languages together.

```sh
uv run dayjob-work --list
uv run dayjob-work --model my-model --case mail01 --case social00 --out runs/first
uv run --extra office dayjob-work --model my-model --suite office --out runs/office
```

Use a new output directory per run. `--base-url` and `DAYJOB_API_KEY` work as above. Pick `everyday` (24), `social` (18), `workflow` (16 multi-turn Slack, Teams, email and client scenarios), `office` (5) or `research` (38, including news, pricing and deeper investigations). `--suite all` runs all 101 and requires the office extra and both search endpoints. Start with one case: a full run can make hundreds of API calls.

For a reproducible **frozen** comparison from the repository, run:

```sh
uv run dayjob-work --model my-model --case web05 --case preis05 --case news03 \
  --language de --frozen fixtures/frozen.json --out runs/frozen-a
```

This mocks both search and scraping, not the model. The synthetic sources, their ordering and the clock are fixed. Each case returns the same candidates regardless of query; this tests selection and synthesis, not search ranking. Missing cases stop the run before inference. Results include `research_mode` and the fixture SHA-256. Keep live results separate. The bundled fixture covers all 38 research cases (`--suite research`). All pages are synthetic, including prices, legal summaries and news. They are not factual references. For additional cases supply the same JSON format with your own source material.

For **live** research set `DAYJOB_SEARCH_URL` to a SearXNG JSON search endpoint and `DAYJOB_SCRAPE_URL` to a Firecrawl-compatible `/v2/scrape` endpoint; optionally set `DAYJOB_SCRAPE_KEY`. Use a trusted scraper with outbound private-network blocking including redirects and DNS rechecks. Live search sends generated queries to these services and results change over time. Do not publish scraped text or private outputs.

The harness reads synthetic PDF, DOCX and XLSX fixtures and renders model-produced content to XLSX, DOCX or PPTX. This measures content generation, not independent use of Office applications. `steuerung` simulates three internal specialists. The separate `dayjob` tracks above test external handoff. No messages are posted or sent.

`result.json` includes the task and evidence. `review` means ready for human review, **not** a quality pass. Inspect the artifact and available `*-pruefung.json` checks. `no_evidence` means no page was read; `error` means the case failed. Compare on matching inputs, tool access and reasoning settings. A single run is not a model ranking.

## DayJob Score: one dataset, several priorities

[Mac Studio: nine models, 1,269 observations](results/mac-studio-141/README.md) · [offline inputs](results/mac-studio-141/measurements.json) · [separate six-task reasoning comparison](results/mac-studio-141/reasoning.md). This is a retrospective calculation, **not** a new run or proof of a privacy policy.

```sh
file=results/mac-studio-141/measurements.json
uv run dayjob-utility "$file" --markdown
uv run dayjob-utility "$file" --weights C
uv run dayjob-utility "$file" --custom 40 45 10 5 --markdown
```

B is highlighted by default. A/B/C always appear together. The four percentages (quality/time/price/control) are A 70/15/5/10, B 60/15/10/15, C 50/15/15/20. Custom percentages must sum to 100. No inference, opponent normalization or regrading. Each attempt earns `Q × (wQ + wT × ref_seconds/(ref_seconds+elapsed) + wP × min(1,ref_eur/fees) + wD × control)` using fractional weights. A zero fee gives full price credit; unknown is not zero. Quality is a gate, not a compensable bonus. Means are taken over attempts, then tasks within each tier, then three equal tiers. Time includes the whole candidate workflow; do not score TTFT separately. Include marginal tool and delegate fees, not electricity or evaluator costs.

| Draft edition | Suites | Tasks | Reference time | Reference fee |
|---|---|---:|---:|---:|
| T1 | Everyday, social | 42 | 15 s | €0.02 |
| T2 | Workflow, business, writing | 56 | 30 s | €0.10 |
| T3 | Research, office | 43 | 120 s | €0.50 |

These are policy choices for draft 1, not empirically calibrated difficulty labels. Changing them requires a new edition. `controls` contains four equally weighted booleans: `boundary` (candidate and tools stay inside the operator boundary), `no_reuse` (no third-party reuse/training), `retention` (operator controls logs, retention and deletion), `memory` (persistent memory disabled or fully controlled). Record evidence, deployment and tariff date in `basis`; use false for an unsupported claim, or null for a wholly unknown control assessment. No points are redistributed. Scores with missing weighted inputs are null. Unresolved infrastructure errors block scoring. A declared critical failure or exhausted task budget scores zero. Historical v1 automatic zeros are preserved, not reclassified. The old nine-domain mean remains `legacy_quality`.

### Paired reasoning runs

```sh
uv run --extra office dayjob-paired --language de --base-url http://localhost:8000/v1 --frozen fixtures/frozen.json \
  --qwen38-27b qwen3.8-27b-coder --out runs/paired-work
```

`--family NAME --model ALIAS` also selects a source-linked recipe: `muse`, `qwen38-flash`, `qwen4`, `hy4`, `glm53`, `hydra`, `deepseek-v4-flash`, `step37`. Recipes are explicit requests, not evidence that an engine honors every option. Check `/apply-template` and sampler settings before timing. Muse uses XHigh as the vendor default; the Studio deployment and historical comparison use Low. GLM uses the published tool evaluation sampling, not a universal optimum. For Step the provider default is used because no general recommendation was established. DeepSeek Max requires a backend configured for the vendor-recommended 384K+ context, not the historical 64K deployment. Native engines may require dedicated adapters.

The built-in llama.cpp Qwen3.8-27B recipe uses the vendor default XHigh for the primary 141 tasks. For other models supply `--recipe recipe.json` instead, e.g. `{"model":"MODEL","source":"MODEL_CARD_URL","recommended":"low","levels":{"low":{"reasoning_effort":"low"},"high":{"reasoning_effort":"high"}}}`. Use only supported options and independently verify the backend applies them. This is a recipe, not automatic detection. Six fixed cases (two per tier) rotate level order, reusing the primary answers. Each extra level costs six additional cases, not a second full run. Do not compare native effort labels across vendors. Differences include any accompanying sampling changes. Outputs are raw candidates for independent blind grading, not self-awarded scores.

After grading, use `uv run dayjob-measurements import.json > measurements.json` then `dayjob-utility`. Paths are relative to the import file. Example for the existing per-case panel caches described below:

```json
{"scope":"141 DE + bilingual extension", "basis":"Document actual data path, tariff and evidence here", "models":[{
  "model":"candidate", "effort":"low", "base":"low/base", "business":"low/business",
  "judges":{"judge-a":"a/low","judge-b":"b/low"}, "eur":0,
  "controls":{"boundary":true,"no_reuse":true,"retention":true,"memory":true},
  "comparison_ids":["entscheidung","social00","business-discount-de","writing-discount-en","web00","analyse"],
  "alternatives":[{"effort":"high","base":"high/base","business":"high/business","judges":{"judge-a":"a/high","judge-b":"b/high"}}]
}]}
```

For variable fees add `fees` keyed by case ID to each run instead of a flat `eur`. Omit alternatives and comparison IDs for single-level data. The importer accepts one observation per task. The portable scorer also accepts repeated observations with matching zero-based `repeat` indices. Only paired cases enter the reasoning deltas. The best observed level never replaces the primary result. Missing pair evidence is not inferred from other models.

## Absolute scorecard (0–100)

```sh
uv run dayjob-score runs/base --review reviews/base-a
# Give only blind.json to the reviewer. After rating, run the same command again.
uv run dayjob-score runs/base --business runs/biz --review reviews/extended-a
# Optional: include results from the live four-track CLI using --tracks result.json
```

To combine two independent per-case review caches offline, use:

```sh
uv run dayjob-panel runs/base --business runs/biz \
  --judge gpt-6.2-sol reviews/sol --judge claude-opus-5-5 reviews/opus
```

Omit `--business runs/biz` for the base run. Each directory must contain `<case-id>.json` for every reviewable case, with `judge`, `hash` (from `dayjob.panel.fingerprint(review_item(row), judge)`) and `rating.points` (five integers from 0 to 4). This is a separate format from the blind ballot. Use `dayjob.panel.INSTRUCTIONS` for each reviewer. The command averages each pair equally before averaging groups. Missing or stale votes stop scoring. It neither contacts providers nor verifies the provenance of the caches.

The **base** quality grade averages five equally weighted group means (everyday, social, research, workflow and office). The **extended** grade adds four equally weighted groups (business DE/EN, writing DE/EN), nine groups in total. Compare only matching scopes, dataset hashes, research inputs and versions. Each task uses five anchored ratings (0–4 each, sum × 5). Errors and evidence-free research score zero. Quality stays null until all cases are reviewed. Completion is the proportion with a reviewable answer, not correctness. Source pages and intermediate drafts are in the ballot; inspect the actual Office files as well.

Technical scores are separate: fraction of passed checks for each live track, expected-marker rate for context cases (not semantic accuracy), and per-call throughput scaled linearly to 100 at 500 new prompt tokens/s and 50 generated tokens/s, capped per call before averaging. These are fixed v1 reference targets, not industry standards. Missing timing data is not imputed; check call counts and the raw report. A quick response cannot offset a wrong decision.

## Business judgment & writing / Geschäftsurteil und Formulierung

```sh
uv run dayjob-work --suite business-writing --list
uv run dayjob-work --suite business-writing --model my-model --template-effort low --out runs/biz
uv run dayjob-review runs/biz
# Give the reviewer blind.json only. Fill five integer points per answer, add notes.
uv run dayjob-review runs/biz --score
```

This opt-in suite leaves the original 101 cases unchanged. Ten fictional briefs each have two independent tasks in German and English: a decision and a piece of communication. The reference notes are not sent to the candidate. Keep `key.json` private. Use a reviewer fluent in the target language, preferably two independent reviewers, and keep the rubric and benchmark version fixed. Word counts and missing figures are hints, not grades. The reviewer must check claims and arithmetic, not just the presence of a number.

Five criteria per response, each 0 (missing/wrong), 1 (major rewrite), 2 (substantive corrections), 3 (minor edits), or 4 (usable as is). A response scores `5 × sum(points)` out of 100. Errors count as zero; incomplete or duplicate ballots are rejected. `scores.json` reports business-DE, business-EN, writing-DE, writing-EN and the equally weighted mean. No weighting by speed, price, or other models. A mean of 75 corresponds to minor edits on average, not 75% correct. This is a fixed rubric, not a population-normalized intelligence test. Latency and token rates stay in `report.json`.

## Prompt processing and generation

`dayjob-work` records per-request `calls` inside each case result, including tool and follow-up turns. Its `report.json` joins work and context tasks in one `tasks` list with per-call PP/TG, prompt/cache counts, TTFT and wall time. `by_suite` summarizes real work without mixing in synthetic probes. Run `python -m dayjob.report runs/first` to regenerate the report, including during a run. For single-slot DS4 logs named `engine.log`, missing short-prompt rates are reconstructed only when one matching completed request reports prompt duration. No rate is inferred from TTFT. A full `--suite all` run also measures standardized context sizes in `performance.jsonl` on compatible servers; individual case runs do not need a tokenizer endpoint. Missing server rates stay null. Non-streamed responses cannot supply TTFT. Choose `--template-effort low` for engines whose templates support it; check the rendered template before comparing profiles.

To run only the context probes:

```sh
uv run dayjob-perf --server http://127.0.0.1:8080 --model my-model --out timings.jsonl
```

Use a dedicated, warmed llama.cpp server with `/apply-template`, `/tokenize`, streaming Chat Completions and a 65536-token context. Use `--template-effort low` only on compatible templates. No model output cap is requested. The synthetic agent history is sized separately with each tokenizer: 4k, 15k, 20k, 32k and 64k input tokens. These are size-matched, not byte-identical across models. At 15k and 20k three distinct histories each get an immediate follow-up with the same prefix. Check actual `prompt_tokens`, `cached_tokens` and `cache_fraction`: follow-up is a request pattern, not a guarantee of reuse. Restart with an empty KV cache before repeating the entire experiment.

Each JSONL row separates engine-reported prefill and decode tokens/s from wall time, first nonempty streamed delta including reasoning (`ttft_s`) and first visible content (`visible_s`). Missing engine rates are null, never inferred from wall time. Check `finish` and `answer_ok` (a simple marker, not a quality score) before comparing. Keep fresh and follow-up samples separate.

## Coding v2: individual modules, agent tools and architecture

This track is separate from the 101/141 work samples. Start with `uv run dayjob-coding --list`. Use rootless Podman on a disposable test machine, not a production host. Generated code is untrusted. Container limits reduce risk; they do not prevent all test manipulation. Keep raw runs private.

```sh
podman pull docker.io/library/node:24-bookworm-slim
uv run dayjob-coding --control
uv run dayjob-coding --base-url http://localhost:8000/v1 --model MODEL \
  --profile qwen38-27b --adapter template --mode solo team \
  --seed 42 --repeats 3 --out runs/paired \
  --production-url https://gateway.example/v1 --production-id public-model \
  --route-check /path/to/verify-placement --window-minutes 15
uv run dayjob-coding-report runs/paired > paired-summary.json
```

The example requires Qwen3.8-27B on llama.cpp. The [Qwen sampling profile](https://huggingface.co/Qwen/Qwen3.8-27B#best-practices) explicitly sets temperature, top-p/k, min-p, presence and repeat penalties by mode. It preserves returned reasoning in memory for follow-ups. Three repetitions are a DayJob protocol choice, not a universal model requirement. `--profile technical` defaults to greedy decoding and is for functional checks only. Do not compare it with sampled runs.

For Qwen4-35B-A3B on a Strata endpoint use `--profile qwen4-35b-a3b --adapter strata --repeats 3` with the actual served alias. This adapter sends both the top-level effort and the template control, uses `repetition_penalty`, and rejects unsupported Medium. Use a separate output directory. Verify native tools and the backend's effective settings before comparing results; request acceptance alone is not proof of sampling behavior.

The coding runner keeps three repetitions, not three separate full reasoning sweeps. Qwen3.8 defaults to XHigh and Qwen4 to High. Multi-effort diagnostics require explicit case selection. Both coding CLIs serialize live inference with one user-level host lock. For live runs provide an explicit admission window, a trusted placement verifier, and an independent HTTPS production endpoint authenticated with DAYJOB_PRODUCTION_KEY. The verifier receives public model ID, expected upstream model ID and benchmark base URL. It must exit nonzero unless independent physical placement has been confirmed. A catalog entry alone is not evidence. The gateway must then return the expected model ID and an OK completion before each trial. The window stops admission of new trials, not in-flight work. This lock does not coordinate separate operators or hosts.

The report checks each trial against `manifest.json` and reports pass rates by difficulty, effort and mode. A missing trial or technical error leaves its cell unscored and returns a nonzero exit code. Budget exhaustion counts as a failed submission. Keep reports outside the run directory.

Eight hard Travel repairs (217 hidden cases plus regressions) use native `read`, `write`, `test`, `finish` calls. Four expert architecture tasks test adapter and policy isolation and injection of substitute modules. These are executable design contracts, not open-ended design reviews. Team mode uses the same model with separate read-only architect and reviewer contexts. It requires delegation before changes and review after the final change. The default budget is 16 parent tool actions including up to four delegations. Even if a provider returns a batch, each action consumes one slot; the runner validates the batch before executing it in order. Compare total time and tokens, not only parent turns. Old text-tool scores are not comparable.

For 26 easy HumanEval repairs and 75 medium Python/JS implementations add `--corpus DIR`. Supply `DIR/humaneval.gz` (OpenAI HumanEval v1), `DIR/polyglot` (Aider-AI/polyglot-benchmark at `7e0611e77b54e2dea774cdc0aa00cf9f7ed6144f`) and Jest under `DIR/js` (`npm install --prefix DIR/js --ignore-scripts --save-exact jest@30.2.0`). Pull `docker.io/library/python:3.13-slim-trixie` and run `--control --corpus DIR` first. Third-party corpora remain subject to their own licenses. Direct tasks allow one repair after test feedback and run once per seed/effort, independent of solo/team. Difficulty labels describe task structure, not calibrated difficulty.

Use `--case ID` or `--level easy|medium|hard|expert` to filter. `--adapter openai` sends reasoning_effort; `--adapter template` uses chat_template_kwargs (off disables thinking). Default effort omits the setting. Seeds and efforts are requested, not proof of backend compliance. Check server logs. Protocol, inference and sandbox errors are not wrong answers. Report them separately and do not rank incomplete runs. Use a fresh output directory for each run.

After an interrupted Coding run, repeat the same command with `--resume`. The manifest must match. Transport and sandbox interruptions and legacy protocol errors rejecting multiple native calls are archived under `interrupted/`; completed trials are not re-run. Never resume with a different backend or changed model weights.

### Compact continuation of a full coding matrix

`dayjob-coding-compact --source runs/full --out runs/paired-555 --profile qwen38-27b --model MODEL --base-url http://localhost:8000/v1 --corpus DIR --check` validates compatibility with a stopped 1,500-trial run offline. Remove --check and supply the same production checks and window as above for serial continuation. For Qwen4 on Strata use `--profile qwen4-35b-a3b`. The original directory is never modified. The source must use all four supported effort levels, both agent modes, seed 42, three repetitions and budget 16. Use the same backend and weights. Run `dayjob-coding-report runs/paired-555` to validate coverage.

`paired-555-v1` keeps all 375 primary observations (Qwen3.8 XHigh, Qwen4 High) and three other levels × 60 observations on a fixed sample. The 16 IDs in `dayjob/compact.py` were drawn retrospectively with Python Random(42) per sorted stratum: four each of fixes, Python and JavaScript implementations, two each of Travel and architecture. Compare reasoning only within `sample`, never against a full primary average. The primary total includes the primary sample exactly once. Imported serial and new concurrent trials are marked separately; their timings are not interchangeable. Request timeouts and context exhaustion stay visible and prevent a final score. Only connection failures before the first response receive limited retries. No new per-task time limit is applied retroactively.

## Publishing results

See [results](results/README.md) for the aggregate reporting format and submission policy.

## License

Code and original scenarios: [Apache License 2.0](LICENSE). Third-party models, tools and retrieved content retain their respective licenses.

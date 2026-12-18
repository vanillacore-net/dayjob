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

## 101 German work samples

```sh
uv run dayjob-work --list
uv run dayjob-work --model my-model --case mail01 --case social00 --out runs/first
uv run --extra office dayjob-work --model my-model --suite office --out runs/office
```

Use a new output directory per run. `--base-url` and `DAYJOB_API_KEY` work as above. Pick `everyday` (24), `social` (18), `workflow` (16 multi-turn Slack, Teams, email and client scenarios), `office` (5) or `research` (38, including news, pricing and deeper investigations). `--suite all` runs all 101 and requires the office extra and both search endpoints. Start with one case: a full run can make hundreds of API calls.

For research set `DAYJOB_SEARCH_URL` to a SearXNG JSON search endpoint and `DAYJOB_SCRAPE_URL` to a Firecrawl-compatible `/v2/scrape` endpoint; optionally set `DAYJOB_SCRAPE_KEY`. Use a trusted scraper with outbound private-network blocking including redirects and DNS rechecks. Live search sends generated queries to these services and results change over time. Do not publish scraped text or private outputs.

The harness reads synthetic PDF, DOCX and XLSX fixtures and renders model-produced content to XLSX, DOCX or PPTX. This measures content generation, not independent use of Office applications. `steuerung` simulates three internal specialists. The separate `dayjob` tracks above test external handoff. No messages are posted or sent.

`result.json` includes the task and evidence. `review` means ready for human review, **not** a quality pass. Inspect the artifact and available `*-pruefung.json` checks. `no_evidence` means no page was read; `error` means the case failed. Compare on matching inputs, tool access and reasoning settings. A single run is not a model ranking.

## License

Code and original scenarios: [Apache License 2.0](LICENSE). Third-party models, tools and retrieved content retain their respective licenses.

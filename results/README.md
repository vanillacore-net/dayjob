# DayJob results

Submit a pull request adding `results/<date>-<run-id>/README.md`. Do not replace previous runs. Include a short reproduction command with placeholders for private endpoints. Label independent submissions as such.

| Required field | Report |
|---|---|
| Provenance | Date, benchmark commit, dataset digest, scope and sample count |
| Candidate | Exact weights/revision, quantization, runtime build, hardware, context, cache and draft settings |
| Method | Sampling, requested and verified reasoning, seeds, repetitions, parallelism, timeouts, retry policy |
| Work | Group scores, reviewer versions, weighting, missing votes, errors and automatic zeros |
| Coding | Track, difficulty, solo/team, tool budget, first/final passes, protocol and execution failures, task counts |
| Cost | Time and token totals including delegated calls, missing usage, median and spread across runs |

Use N/A for unrelated fields. Separate base, extended, and coding results. Never publish credentials, hostnames, raw model traces, reviewer keys, private inputs or generated files. Do not mix text-protocol Travel scores with coding v2. A submission is not an endorsement.

# Paired reasoning observations — Mac Studio, 2026-12-20

One observation per level on the same six tasks (two per tier). Separate from the 141-case historical ranking. The production Mac Studio Muse service remained online during these measurements. The candidate runs used an independent local server. Same zero marginal fees and full-control scenario as in the historical table. SOL and Opus judged 45 answers each. Three missing-source results count as zero. Low is the reference for the deltas, not necessarily the manufacturer default. No reasoning token counts were reported.

| Model | Effort | Quality | Mean seconds | Balanced | Delta vs Low |
|---|---|---:|---:|---:|---:|
| muse-glimmer-1.5-30b | low | 79.17 | 30.39 | 74.41 | +0.00 |
| muse-glimmer-1.5-30b | medium | 82.50 | 49.60 | 75.95 | +1.54 |
| muse-glimmer-1.5-30b | high | 82.50 | 124.39 | 73.95 | -0.46 |
| muse-glimmer-1.5-30b | xhigh | 82.08 | 161.67 | 73.62 | -0.78 |
| qwen4-35b-a3b | low | 59.58 | 38.09 | 55.71 | +0.00 |
| qwen4-35b-a3b | off | 60.42 | 12.30 | 58.34 | +2.62 |
| qwen4-35b-a3b | high | 65.00 | 56.32 | 59.89 | +4.17 |
| qwen4-35b-a3b | xhigh | 56.25 | 76.87 | 51.11 | -4.60 |

Qwen4 selected no sources for `web00` at Low, High and XHigh. Its Off run selected evidence and used different sampling settings. These are configuration differences, not causal estimates. Do not select production defaults from these six tasks alone.

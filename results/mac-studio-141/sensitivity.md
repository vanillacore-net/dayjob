# Sensitivity check — historical Mac Studio runs

Counterfactuals, not additional measurements. B with half and twice the reference seconds; A/B/C with three of four data controls instead of four; custom 40/45/10/5 with full control. Fees remain zero.

| Model | B ×0.5 time refs | B ×2 time refs | A D75 | B D75 | C D75 | Custom |
|---|---:|---:|---:|---:|---:|---:|
| muse-glimmer-1.5-30b | 69.96 | 73.31 | 69.78 | 68.82 | 67.86 | 61.56 |
| hy4-flash-sq64 | 64.82 | 67.45 | 64.09 | 63.16 | 62.23 | 49.28 |
| qwen3.8-flash-next | 62.96 | 66.12 | 62.77 | 61.90 | 61.02 | 53.64 |
| qwen3.8-flash-next-ds4 | 62.87 | 66.01 | 62.73 | 61.87 | 61.00 | 54.63 |
| hydra-1-flash | 61.05 | 64.04 | 60.83 | 59.98 | 59.13 | 52.03 |
| glm-5.3-flash | 59.27 | 62.20 | 59.06 | 58.23 | 57.41 | 50.19 |
| qwen4-35b-a3b | 58.93 | 61.59 | 58.71 | 57.90 | 57.10 | 52.28 |
| deepseek-v4-flash | 57.92 | 60.41 | 57.34 | 56.51 | 55.68 | 44.50 |
| step-3.7-flash-metal | 55.86 | 58.45 | 55.51 | 54.73 | 53.94 | 45.66 |

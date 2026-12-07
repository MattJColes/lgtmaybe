---
description: Archived lgtmaybe 2.8.5 model benchmark results from September 2026, kept for historical comparison.
---

# Model Benchmark Archive

These results are archived. They come from the 24 September 2026 benchmark on
lgtmaybe 2.8.5, which used the original breadth and long horizon suites. Current
guidance uses the validated suites on lgtmaybe 3.x and lives in
[Choose a review model](../how-to/choose-a-review-model.md).

Do not compare these scores with the 3.x results. The suites, the scoring and
the lgtmaybe version all differ. Completeness here counts review calls, not
recovered review [lenses](glossary.md#lens).

## Small Changes: Breadth

| Model | Score | Recall | Precision | False positives | Clean pass |
|---|---:|---:|---:|---:|---:|
| `google/gemini-3.8-flash` | **60.9%** | 62.9% | 79.3% | 12 | 22.2% |
| `x-ai/grok-4.7` † | 55.7% | 62.9% | 70.1% | 20 | 11.1% |
| `z-ai/glm-5.3-flash` † | 55.1% | 62.9% | 70.0% | 21 | 11.1% |
| `moonshotai/kimi-k3` † | 52.0% | 65.7% | 63.3% | 27 | 0.0% |
| `openai/gpt-6-sol` | 50.0% | 60.0% | 62.9% | 26 | 11.1% |
| `openai/gpt-6-luna` † | 50.0% | 42.9% | 70.5% | 13 | 22.2% |
| `z-ai/glm-5.3` † | 49.9% | 64.3% | 67.6% | 22 | 11.1% |
| `xiaomi/mimo-v2.6-flash` † | 46.2% | 62.9% | 61.3% | 29 | 0.0% |
| `qwen/qwen3.8-flash` † | 45.4% | 62.9% | 59.5% | 32 | 11.1% |
| `openai/gpt-6-astra` | 27.7% | 44.3% | 66.7% | 16 | 44.4% |
| `anthropic/claude-opus-5.5` | 6.0% | 1.4% | 100.0% | 0 | 100.0% |

† Provisional: some borderline findings remain unadjudicated. Clean pass is
the share of nine clean changes on which the model returned no findings. Opus's
perfect precision and clean pass came from finding almost none of the planted
bugs. Astra's score was limited in part by 45.3% completeness.

## Large Diffs: Long Horizon

| Model | Score | Recall | Precision | False positives |
|---|---:|---:|---:|---:|
| `google/gemini-3.8-flash` | **71.4%** | 87.5% | 75.7% | 9 |
| `openai/gpt-6-luna` | 64.6% | 84.4% | 69.2% | 12 |
| `openai/gpt-6-sol` | 30.6% | 78.1% | 29.8% | 59 |
| `moonshotai/kimi-k3` | 30.4% | 100.0% | 37.6% | 53 |
| `qwen/qwen3.8-flash` | 28.3% | 78.1% | 58.1% | 18 |
| `openai/gpt-6-astra` | 25.5% | 56.2% | 40.0% | 27 |
| `z-ai/glm-5.3-flash` | 24.3% | 59.4% | 48.7% | 20 |
| `x-ai/grok-4.7` | 21.9% | 65.6% | 36.2% | 37 |
| `xiaomi/mimo-v2.6-flash` | 21.5% | 71.9% | 44.2% | 29 |
| `z-ai/glm-5.3` | 8.1% | 81.2% | 12.4% | 183 |
| `anthropic/claude-opus-5.5` | 0.0% | 0.0% | 100.0% | 0 |

Kimi found all 32 planted bugs but added 53 false positives. The low scores
for Qwen Flash and Xiaomi also reflect completeness below 50%: many of their
review calls produced no parseable findings. The [benchmark results][results] show
per-case recall, token use, truncation, and wall time.

[results]: https://github.com/MattJColes/lgtmaybe-benchmarks/blob/main/RESULTS.md

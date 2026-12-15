---
description: Archived lgtmaybe 3.x and 2.8.5 model benchmark results, kept for historical comparison.
---

# Model Benchmark Archive

These results are archived. Current guidance uses lgtmaybe 4.x and lives in
[Choose a review model](../how-to/choose-a-review-model.md).

Do not compare scores between lgtmaybe 4.x, 3.x and 2.8.5. The suites, the
scoring and the lgtmaybe version all differ.

## lgtmaybe 3.x Results

These results come from lgtmaybe 3.1.3 to 3.1.8 runs between 2 and
12 December 2026. They used the first validated suites.

- **Breadth (small changes):** 32 runnable changes across seven programming
  languages, GitHub Actions, and Terraform. Nine of them are clean.
- **Long horizon (large diffs):** Four Python changes of increasing size with
  the same eight planted bugs, plus one large clean change.

Each model reviews each suite three times, and the tables show the median.
Compare scores within a suite, never across suites.

The score is F0.5, which weights precision above recall, multiplied by
completeness. Completeness is the share of review
[lenses](../reference/glossary.md#lens) that returned parseable findings after
lgtmaybe's retries. A finding that matches no planted bug counts as a false
positive, even if it might help on real code.

### Small Changes on lgtmaybe 3.x

| Model | Score | Recall | Precision | False positives | Clean pass |
|---|---:|---:|---:|---:|---:|
| `us.anthropic.claude-sonnet-5-5` | **90.8%** | 91.4% | 91.4% | 6 | 77.8% |
| `anthropic/claude-fable-5.2` | 89.2% | 92.9% | 89.2% | 8 | 77.8% |
| `anthropic/claude-opus-4.7` | 89.1% | 90.0% | 88.9% | 8 | 77.8% |
| `us.anthropic.claude-opus-5-5` | 85.9% | 91.4% | 84.6% | 12 | 66.7% |
| `anthropic/claude-opus-4.8` | 84.2% | 90.0% | 83.1% | 13 | 77.8% |
| `anthropic/claude-opus-4.6` | 83.5% | 74.3% | 84.8% | 10 | 66.7% |
| `anthropic/claude-opus-5` | 83.3% | 88.6% | 82.1% | 14 | 55.6% |
| `google/gemini-4-neon` | 82.2% | 85.7% | 81.3% | 14 | 77.8% |
| `z-ai/glm-5.4` | 81.2% | 78.6% | 82.6% | 12 | 66.7% |
| `anthropic/claude-sonnet-5` | 80.9% | 81.4% | 80.8% | 14 | 77.8% |
| `thinkingmachines/inkling-2-mini` | 80.2% | 85.7% | 79.5% | 16 | 77.8% |
| `us.amazon.ergo-1.0` | 77.6% | 78.6% | 79.1% | 15 | 88.9% |
| `qwen/qwen4-max` | 77.3% | 78.6% | 77.0% | 17 | 55.6% |
| `deepseek/deepseek-v4.1-flash-1017` | 77.3% | 75.7% | 77.3% | 17 | 66.7% |
| `z-ai/glm-5.3-flash` | 76.7% | 72.9% | 80.6% | 12 | 77.8% |
| `anthropic/claude-haiku-5.5` | 75.4% | 67.1% | 77.3% | 15 | 77.8% |
| `moonshotai/kimi-k3.1-pro` | 75.1% | 72.9% | 75.7% | 17 | 77.8% |
| `anthropic/claude-sonnet-4.6` | 74.8% | 65.7% | 77.4% | 14 | 66.7% |
| `thinkingmachines/inkling-2-small` | 74.7% | 87.1% | 80.8% | 15 | 77.8% |
| `qwen/qwen3.8-27b` | 72.1% | 64.3% | 75.8% | 15 | 66.7% |
| `ukisai/Swift-Qwen4-35B-A3B` | 71.5% | 70.0% | 71.8% | 20 | 66.7% |
| `RadixArk/Qwen4-35B-A3B-NVFP4` | 71.4% | 74.3% | 71.1% | 22 | 66.7% |
| `local-inference-lab/Qwen4-35B-A3B-NVFP4` | 69.7% | 78.6% | 70.0% | 24 | 66.7% |
| `openai/gpt-6.3-astra` | 68.2% | 68.6% | 69.4% | 22 | 88.9% |
| `qwen/qwen3.8-flash` | 68.0% | 65.7% | 69.5% | 19 | 66.7% |
| `minimax/minimax-m4` | 67.5% | 50.0% | 73.6% | 14 | 77.8% |
| `openai/gpt-6.2-sol` | 66.6% | 62.9% | 68.3% | 20 | 77.8% |
| `openai/gpt-6-luna` | 63.8% | 42.9% | 75.0% | 10 | 77.8% |
| `thinkingmachines/inkling-small` | 56.6% | 51.4% | 72.5% | 14 | 66.7% |
| `google/gemma-4-26b-a4b-it` | 55.3% | 64.3% | 64.2% | 24 | 66.7% |

Clean pass is the share of the nine clean changes on which the model returned
no findings. Inkling 2 Small has recall close to the top, but about 10% of its
lenses returned nothing, which pulled its score down.

### Large Diffs on lgtmaybe 3.x

| Model | Score | Recall | Precision | False positives |
|---|---:|---:|---:|---:|
| `anthropic/claude-sonnet-4.6` | **84.7%** | 65.6% | 91.3% | 2 |
| `anthropic/claude-opus-4.6` | 76.9% | 75.0% | 77.4% | 7 |
| `us.anthropic.claude-sonnet-5-5` | 76.7% | 84.4% | 75.0% | 9 |
| `anthropic/claude-opus-4.8` | 73.9% | 81.2% | 71.8% | 11 |
| `google/gemini-4-neon` | 70.5% | 96.9% | 66.0% | 16 |
| `anthropic/claude-haiku-5.5` | 69.4% | 68.8% | 67.6% | 12 |
| `anthropic/claude-opus-4.7` | 69.1% | 81.2% | 66.7% | 13 |
| `anthropic/claude-sonnet-5` | 68.6% | 87.5% | 65.1% | 15 |
| `google/gemma-4-26b-a4b-it` | 67.3% | 46.9% | 77.8% | 4 |
| `us.anthropic.claude-opus-5-5` | 66.3% | 81.2% | 63.4% | 15 |
| `z-ai/glm-5.4` | 66.3% | 84.4% | 63.4% | 15 |
| `qwen/qwen3.8-flash` | 62.5% | 71.9% | 61.1% | 14 |
| `deepseek/deepseek-v4.1-flash-1017` | 61.3% | 84.4% | 57.8% | 19 |
| `RadixArk/Qwen4-35B-A3B-NVFP4` | 61.1% | 68.8% | 61.1% | 14 |
| `thinkingmachines/inkling-2-small` | 59.1% | 84.4% | 61.4% | 17 |
| `anthropic/claude-opus-5` | 56.8% | 81.2% | 53.2% | 22 |
| `ukisai/Swift-Qwen4-35B-A3B` (int8 KV) | 56.6% | 75.0% | 53.3% | 21 |
| `google/gemma-4-31b-it` | 55.9% | 68.8% | 56.7% | 13 |
| `us.amazon.ergo-1.0` | 55.8% | 90.6% | 50.9% | 28 |
| `z-ai/glm-5.3-flash` | 55.0% | 75.0% | 52.4% | 20 |
| `thinkingmachines/inkling-small` | 55.0% | 81.2% | 52.4% | 20 |
| `qwen/qwen3.8-27b` | 52.6% | 78.1% | 49.0% | 25 |
| `qwen/qwen4-max` | 52.5% | 87.5% | 47.5% | 32 |
| `thinkingmachines/inkling-2-mini` | 48.0% | 75.0% | 46.3% | 29 |
| `openai/gpt-6-luna` | 45.9% | 56.2% | 43.9% | 23 |
| `anthropic/claude-fable-5.2` | 44.4% | 84.4% | 39.7% | 41 |
| `openai/gpt-6.3-astra` | 36.4% | 50.0% | 34.0% | 31 |
| `minimax/minimax-m4` | 38.9% | 71.9% | 34.8% | 43 |
| `amazon/ergo-1.0` (OpenRouter) | 37.6% | 65.6% | 41.2% | 30 |
| `moonshotai/kimi-k3.1-pro` | 37.5% | 65.6% | 33.9% | 41 |
| `openai/gpt-6.2-sol` | 27.2% | 46.9% | 24.6% | 46 |

Sonnet 5.5, Opus 5.5, Ergo on Bedrock, GPT-6 Luna, Kimi and GPT-6.2 Sol were
measured once, before the suite moved to three repeats, so their scores are noisier.
Two runs of the same model can differ by more than ten points. Treat models
within a few points of each other as tied.

Newer Claude models do not score higher on large diffs. Sonnet 4.6 reports
fewer bugs than most but almost never a wrong one, so it leads this suite.
Fable 5.2 and Opus 5 find as many bugs as the best but add far more false
positives.

Most models below 50% fail on precision, not recall. Kimi, MiniMax, and GPT-6.2
Sol each added more than 40 false positives. Inkling 2 Mini also loops: many of
its review calls run until they reach the output cap.

Of the smaller models measured on lgtmaybe 3.1.8, Qwen3.8 27B scores best on
small changes. Gemma 4 26B A4B scores best on large diffs, ahead of several
cloud models, because it rarely reports a wrong bug. Inkling Small and
Gemma 4 26B lose points on small changes because some of their review calls
reach the 16,384-token output cap. Gemma 4 31B and Meta Muse Glimmer 30B have no
small-change score: their review calls repeat output until they reach the cap,
even at 32,768 tokens. Muse Glimmer also fails on large diffs.

Ergo scored much lower through OpenRouter than through Bedrock. About 44% of
its OpenRouter review calls reached the output cap, against none on Bedrock.
Use Ergo through Bedrock.

Gemini Neon was measured through `~google/gemini-neon-latest`, which pointed to
`google/gemini-4-neon` on 7 December 2026. Use the fixed name so that a newer
release does not change your reviews without notice.

### Local Models on lgtmaybe 3.x

Both measured local models are Qwen4 35B-A3B in NVFP4, so they need an NVIDIA
Blackwell GPU. Both were benchmarked on a 48 GB card; smaller cards work with
a shorter context window.

| | `ukisai/Swift-Qwen4-35B-A3B` | `RadixArk/Qwen4-35B-A3B-NVFP4` |
|---|---|---|
| Server | Basalt, `--kv nvfp4` | vLLM |
| Small changes | 70.4% | 71.4% |
| Large diffs | 59.9% | 61.1% |
| Speed, 1 review / 8 reviews | **607 / 1,310 tok/s** | 221 / 896 tok/s |
| Calls that hit the output cap | none | about 30% on large diffs |
| Smallest GPU | 16 GB (experts move to RAM) | 48 GB measured; smaller untested |

**Start with Swift on Basalt.** It scores the same as RadixArk on both suites,
runs about twice as fast, and never loops. Run it with Basalt's NVFP4 KV cache
(`--kv nvfp4`): Swift was trained for NVFP4, and with the int8 cache it scored
56.6% on large diffs, against 59.9% with NVFP4. Small changes score the same on either cache.

Point lgtmaybe at either server's OpenAI-compatible endpoint:

```bash
OPENAI_COMPATIBLE_API_KEY=<key> lgtmaybe review \
  --provider openai-compatible \
  --model ukisai/Swift-Qwen4-35B-A3B \
  --api-base http://127.0.0.1:8000/v1
```

Basalt requires the API key on any address beyond localhost; vLLM needs it only
if you started it with `--api-key`.

Settings:

- **Reasoning effort.** It does not change Swift's scores: `low`, `high` and
  `xhigh` all land within a few points, and `low` takes half the time. On
  RadixArk, `low` was the only setting that reduced looping.
- **Speculative decoding.** Use Basalt's default DFlash 2 drafter, or vLLM's
  multi-token prediction with three tokens (Qwen's 7 December 2026 MTP
  weights). Neither changes the findings.

On these suites the local models score close to Claude Sonnet 4.6 on small
changes (74.8%) and to DeepSeek V4.1 Flash on large diffs (61.3%).

## lgtmaybe 2.8.5 Results

These results come from the 24 September 2026 benchmark, which used the original
breadth and long horizon suites. Completeness here counts review calls, not
recovered review [lenses](glossary.md#lens).

### Small Changes on lgtmaybe 2.8.5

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

### Large Diffs on lgtmaybe 2.8.5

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

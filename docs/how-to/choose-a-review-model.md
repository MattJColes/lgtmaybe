---
description: Choose a cloud or local lgtmaybe review model using measured lgtmaybe 3.x results on small changes and large diffs.
---

# Choose a Review Model

**Start with Claude Sonnet 5.5.** It has the best score on small changes and
stays near the top on large diffs.

```bash
lgtmaybe review --provider bedrock --model us.anthropic.claude-sonnet-5-5
```

If Sonnet does not suit your budget or provider, pick by need:

| Need | Model | Small changes | Large diffs |
|---|---|---:|---:|
| Best reviews | `us.anthropic.claude-sonnet-5-5` | 90.8% | 76.7% |
| Best on large diffs | `anthropic/claude-sonnet-4.6` | 74.8% | 84.7% |
| Strong non-Anthropic model | `google/gemini-4-neon` | 82.2% | 70.5% |
| Lower cost, any diff size | `anthropic/claude-haiku-5.5` | 75.4% | 69.4% |
| Lowest cost, small changes | `thinkingmachines/inkling-2-mini` | 80.2% | 48.0% |
| Local | `ukisai/Swift-Qwen4-35B-A3B` (NVFP4 KV cache) | 70.4% | 59.9–62.5% |

These results come from a synthetic corpus, not your repository. Try the
candidates on recent pull requests before you choose a team default. See
[Review with OpenRouter](review-with-openrouter.md) for OpenRouter setup.

## What the Suites Measure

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

## Cloud Models

The tables include local models too, so you can compare them on the same suites.

### Small Changes: Breadth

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

### Large Diffs: Long Horizon

| Model | Score | Range | Recall | Precision | False positives |
|---|---:|---|---:|---:|---:|
| `anthropic/claude-sonnet-4.6` | **84.7%** | 84.7% all three | 65.6% | 91.3% | 2 |
| `anthropic/claude-opus-4.6` | 76.9% | 76.9% all three | 75.0% | 77.4% | 7 |
| `us.anthropic.claude-sonnet-5-5` | 76.7% | 1 run | 84.4% | 75.0% | 9 |
| `anthropic/claude-opus-4.8` | 73.9% | 66.7-74.5% | 81.2% | 71.8% | 11 |
| `google/gemini-4-neon` | 70.5% | 61.5-72.7% | 96.9% | 66.0% | 16 |
| `anthropic/claude-haiku-5.5` | 69.4% | 62.5-73.5% | 68.8% | 67.6% | 12 |
| `anthropic/claude-opus-4.7` | 69.1% | 52.3-75.0% | 81.2% | 66.7% | 13 |
| `anthropic/claude-sonnet-5` | 68.6% | 60.2-72.9% | 87.5% | 65.1% | 15 |
| `google/gemma-4-26b-a4b-it` | 67.3% | 62.5-71.4% | 46.9% | 77.8% | 4 |
| `us.anthropic.claude-opus-5-5` | 66.3% | 1 run | 81.2% | 63.4% | 15 |
| `z-ai/glm-5.4` | 66.3% | 61.4-68.6% | 84.4% | 63.4% | 15 |
| `qwen/qwen3.8-flash` | 62.5% | 62.5-69.8% | 71.9% | 61.1% | 14 |
| `deepseek/deepseek-v4.1-flash-1017` | 61.3% | 55.9-62.5% | 84.4% | 57.8% | 19 |
| `RadixArk/Qwen4-35B-A3B-NVFP4` | 61.1% | 58.4-65.6% | 68.8% | 61.1% | 14 |
| `thinkingmachines/inkling-2-small` | 59.1% | 52.4-61.2% | 84.4% | 61.4% | 17 |
| `anthropic/claude-opus-5` | 56.8% | 47.4-61.4% | 81.2% | 53.2% | 22 |
| `ukisai/Swift-Qwen4-35B-A3B` (int8 KV) | 56.6% | 51.3-59.1% | 75.0% | 53.3% | 21 |
| `google/gemma-4-31b-it` | 55.9% | 41.4-65.8% | 68.8% | 56.7% | 13 |
| `us.amazon.ergo-1.0` | 55.8% | 1 run | 90.6% | 50.9% | 28 |
| `z-ai/glm-5.3-flash` | 55.0% | 46.9-63.8% | 75.0% | 52.4% | 20 |
| `thinkingmachines/inkling-small` | 55.0% | 50.0-68.5% | 81.2% | 52.4% | 20 |
| `qwen/qwen3.8-27b` | 52.6% | 51.8-53.6% | 78.1% | 49.0% | 25 |
| `qwen/qwen4-max` | 52.5% | 48.9-61.4% | 87.5% | 47.5% | 32 |
| `thinkingmachines/inkling-2-mini` | 48.0% | 40.9-48.2% | 75.0% | 46.3% | 29 |
| `openai/gpt-6-luna` | 45.9% | 1 run | 56.2% | 43.9% | 23 |
| `anthropic/claude-fable-5.2` | 44.4% | 41.7-46.7% | 84.4% | 39.7% | 41 |
| `openai/gpt-6.3-astra` | 36.4% | 34.7-37.5% | 50.0% | 34.0% | 31 |
| `minimax/minimax-m4` | 38.9% | 3 single runs, 36.7-40.4% | 71.9% | 34.8% | 43 |
| `amazon/ergo-1.0` (OpenRouter) | 37.6% | 36.3-49.7% | 65.6% | 41.2% | 30 |
| `moonshotai/kimi-k3.1-pro` | 37.5% | 1 run | 65.6% | 33.9% | 41 |
| `openai/gpt-6.2-sol` | 27.2% | 1 run | 46.9% | 24.6% | 46 |

Range shows the lowest and highest of three reviews. A model marked "1 run"
was measured before the suite moved to three repeats, so its score is noisier.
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

## Local Models

Both measured local models are Qwen4 35B-A3B in NVFP4, so they need an NVIDIA
Blackwell GPU. Both were benchmarked on a 48 GB card; smaller cards work with
a shorter context window.

| | `ukisai/Swift-Qwen4-35B-A3B` | `RadixArk/Qwen4-35B-A3B-NVFP4` |
|---|---|---|
| Server | Basalt, `--kv nvfp4` | vLLM |
| Small changes | 70.4% | 71.4% |
| Large diffs | 59.9–62.5% (two runs) | 61.1% |
| Speed, 1 review / 8 reviews | **607 / 1,310 tok/s** | 221 / 896 tok/s |
| Calls that hit the output cap | none | about 30% on large diffs |
| Smallest GPU | 16 GB (experts move to RAM) | 48 GB measured; smaller untested |

**Start with Swift on Basalt.** It scores the same as RadixArk on both suites,
runs about twice as fast, and never loops. Run it with Basalt's NVFP4 KV cache
(`--kv nvfp4`): Swift was trained for NVFP4, and with the int8 cache it scored
50.0–59.1% on large diffs across twelve repeats, against 59.9–63.8% across six
with NVFP4. Small changes score the same on either cache.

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

See [Run locally](run-locally.md) for hardware guidance and for ollama,
llama.cpp and vLLM setup.

## Source and Limits

These results come from lgtmaybe 3.1.3 to 3.1.7 runs between 2 and
12 December 2026. The [benchmark repository][bench] holds the live leaderboard,
[complete results][results], reproducible commands, and the raw results. The
[model benchmark archive](../reference/model-benchmark-archive.md) keeps the
older lgtmaybe 2.8.5 results.

The corpus is synthetic. It does not measure price, availability, data
handling, or how a model performs on your codebase.

[bench]: https://github.com/MattJColes/lgtmaybe-benchmarks
[results]: https://github.com/MattJColes/lgtmaybe-benchmarks/blob/main/RESULTS.md

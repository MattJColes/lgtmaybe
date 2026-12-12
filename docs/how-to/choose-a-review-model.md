---
description: Choose a cloud or local lgtmaybe review model using measured lgtmaybe 3.x results on small changes and large diffs.
---

# Choose a Review Model

**Start with Claude Sonnet 5.5.** It led both benchmark suites on lgtmaybe 3.x,
with the best precision and the fewest false positives.

```bash
lgtmaybe review --provider bedrock --model us.anthropic.claude-sonnet-5-5
```

If Sonnet does not suit your budget or provider, pick by need:

| Need | Model | Small changes | Large diffs |
|---|---|---:|---:|
| Best reviews | `us.anthropic.claude-sonnet-5-5` | 90.8% | 76.7% |
| Strong non-Anthropic model | `google/gemini-4-neon` | 82.2% | 70.5% |
| Lower cost, any diff size | `anthropic/claude-haiku-5.5` | 75.4% | 69.4% |
| Lowest cost, small changes | `thinkingmachines/inkling-2-mini` | 80.2% | 48.0% |
| Local, on one 48 GB GPU | `RadixArk/Qwen4-35B-A3B-NVFP4` | 71.4% | 61.1% |
| Local, fastest and fewest tokens | `ukisai/Swift-Qwen4-35B-A3B` | 71.5% | 56.6% |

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
| `us.anthropic.claude-opus-5-5` | 85.9% | 91.4% | 84.6% | 12 | 66.7% |
| `google/gemini-4-neon` | 82.2% | 85.7% | 81.3% | 14 | 77.8% |
| `thinkingmachines/inkling-2-mini` | 80.2% | 85.7% | 79.5% | 16 | 77.8% |
| `us.amazon.ergo-1.0` | 77.6% | 78.6% | 79.1% | 15 | 88.9% |
| `qwen/qwen4-max` | 77.3% | 78.6% | 77.0% | 17 | 55.6% |
| `deepseek/deepseek-v4.1-flash-1017` | 77.3% | 75.7% | 77.3% | 17 | 66.7% |
| `z-ai/glm-5.3-flash` | 76.7% | 72.9% | 80.6% | 12 | 77.8% |
| `anthropic/claude-haiku-5.5` | 75.4% | 67.1% | 77.3% | 15 | 77.8% |
| `moonshotai/kimi-k3.1-pro` | 75.1% | 72.9% | 75.7% | 17 | 77.8% |
| `thinkingmachines/inkling-2-small` | 74.7% | 87.1% | 80.8% | 15 | 77.8% |
| `ukisai/Swift-Qwen4-35B-A3B` | 71.5% | 70.0% | 71.8% | 20 | 66.7% |
| `RadixArk/Qwen4-35B-A3B-NVFP4` | 71.4% | 74.3% | 71.1% | 22 | 66.7% |
| `local-inference-lab/Qwen4-35B-A3B-NVFP4` | 69.7% | 78.6% | 70.0% | 24 | 66.7% |
| `minimax/minimax-m4` | 67.5% | 50.0% | 73.6% | 14 | 77.8% |
| `openai/gpt-6.2-sol` | 66.6% | 62.9% | 68.3% | 20 | 77.8% |
| `openai/gpt-6-luna` | 63.8% | 42.9% | 75.0% | 10 | 77.8% |

Clean pass is the share of the nine clean changes on which the model returned
no findings. Inkling 2 Small has recall close to the top, but about 10% of its
lenses returned nothing, which pulled its score down.

### Large Diffs: Long Horizon

| Model | Score | Range | Recall | Precision | False positives |
|---|---:|---|---:|---:|---:|
| `us.anthropic.claude-sonnet-5-5` | **76.7%** | 1 run | 84.4% | 75.0% | 9 |
| `google/gemini-4-neon` | 70.5% | 61.5-72.7% | 96.9% | 66.0% | 16 |
| `anthropic/claude-haiku-5.5` | 69.4% | 62.5-73.5% | 68.8% | 67.6% | 12 |
| `us.anthropic.claude-opus-5-5` | 66.3% | 1 run | 81.2% | 63.4% | 15 |
| `deepseek/deepseek-v4.1-flash-1017` | 61.3% | 55.9-62.5% | 84.4% | 57.8% | 19 |
| `RadixArk/Qwen4-35B-A3B-NVFP4` | 61.1% | 58.4-65.6% | 68.8% | 61.1% | 14 |
| `thinkingmachines/inkling-2-small` | 59.1% | 52.4-61.2% | 84.4% | 61.4% | 17 |
| `ukisai/Swift-Qwen4-35B-A3B` | 56.6% | 51.3-59.1% | 75.0% | 53.3% | 21 |
| `us.amazon.ergo-1.0` | 55.8% | 1 run | 90.6% | 50.9% | 28 |
| `z-ai/glm-5.3-flash` | 55.0% | 46.9-63.8% | 75.0% | 52.4% | 20 |
| `qwen/qwen4-max` | 52.5% | 48.9-61.4% | 87.5% | 47.5% | 32 |
| `thinkingmachines/inkling-2-mini` | 48.0% | 40.9-48.2% | 75.0% | 46.3% | 29 |
| `openai/gpt-6-luna` | 45.9% | 1 run | 56.2% | 43.9% | 23 |
| `minimax/minimax-m4` | 38.9% | 3 single runs, 36.7-40.4% | 71.9% | 34.8% | 43 |
| `amazon/ergo-1.0` (OpenRouter) | 37.6% | 36.3-49.7% | 65.6% | 41.2% | 30 |
| `moonshotai/kimi-k3.1-pro` | 37.5% | 1 run | 65.6% | 33.9% | 41 |
| `openai/gpt-6.2-sol` | 27.2% | 1 run | 46.9% | 24.6% | 46 |

Range shows the lowest and highest of three reviews. A model marked "1 run"
was measured before the suite moved to three repeats, so its score is noisier.
Two runs of the same model can differ by more than ten points. Treat models
within a few points of each other as tied.

Most models below 50% fail on precision, not recall. Kimi, MiniMax, and GPT-6.2
Sol each added more than 40 false positives. Inkling 2 Mini also loops: many of
its review calls run until they reach the output cap.

Ergo scored much lower through OpenRouter than through Bedrock. About 44% of
its OpenRouter review calls reached the output cap, against none on Bedrock.
Use Ergo through Bedrock.

Gemini Neon was measured through `~google/gemini-neon-latest`, which pointed to
`google/gemini-4-neon` on 7 December 2026. Use the fixed name so that a newer
release does not change your reviews without notice.

## Local Models

**Start with `RadixArk/Qwen4-35B-A3B-NVFP4` on vLLM.** It is the strongest
local model measured so far. It needs one 48 GB NVIDIA Blackwell GPU and about
20 GB of free host RAM.

```bash
lgtmaybe review \
  --provider openai-compatible \
  --model RadixArk/Qwen4-35B-A3B-NVFP4 \
  --api-base http://127.0.0.1:8000/v1
```

Its precision is close to the cheaper cloud models. Its weakness is looping:
about 30% of its long horizon review calls run until they reach the output cap.
lgtmaybe retries or splits those calls, so few lenses are lost, but each loop
costs review time.

Two vLLM settings matter for review quality and speed:

- **Multi-token prediction (MTP).** Qwen updated the MTP weights on
  7 December 2026. With the new weights, three speculative tokens gave
  221 tokens per second for one review and 896 across eight. MTP does not
  change the findings.
- **Reasoning effort.** Set `--reasoning-effort low` for breadth-style reviews.
  It was the only setting that reduced looping in our runs.

### Faster: Swift Qwen4 on Basalt

`ukisai/Swift-Qwen4-35B-A3B` is a Qwen4 35B-A3B build for the Basalt server, on
the same 48 GB Blackwell GPU. It ties RadixArk on small changes (71.5% vs
71.4%) and trails it on large diffs (56.6% vs 61.1%). On large diffs it finds
more planted bugs but adds more false positives.

It is much faster and does not loop. It used about half the output and reasoning
tokens of RadixArk, and none of its review calls reached the output cap. On
11 December 2026, Basalt v0.7.3 served it at 607 tokens per second for one
review and 1,310 across eight. Each request can use a 1,048,576-token context
window. Basalt requires an API key on any address beyond localhost, so pass it
with `OPENAI_COMPATIBLE_API_KEY`:

```bash
OPENAI_COMPATIBLE_API_KEY=<key> lgtmaybe review \
  --provider openai-compatible \
  --model ukisai/Swift-Qwen4-35B-A3B \
  --api-base http://127.0.0.1:8000/v1
```

Pick Swift when review time matters more than the last few points on large
diffs.

See [Run locally](run-locally.md) for hardware guidance and for ollama,
llama.cpp and vLLM setup.

## Source and Limits

These results come from lgtmaybe 3.1.3 to 3.1.5 runs between 2 and
11 December 2026. The [benchmark repository][bench] holds the live leaderboard,
[complete results][results], reproducible commands, and the raw results. The
[model benchmark archive](../reference/model-benchmark-archive.md) keeps the
older lgtmaybe 2.8.5 results.

The corpus is synthetic. It does not measure price, availability, data
handling, or how a model performs on your codebase.

[bench]: https://github.com/MattJColes/lgtmaybe-benchmarks
[results]: https://github.com/MattJColes/lgtmaybe-benchmarks/blob/main/RESULTS.md

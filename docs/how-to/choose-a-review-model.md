---
description: Choose Sonnet 5.5 for everyday reviews, Gemini 4 Neon for maximum recall, Haiku 5.5 for low cost or Swift-Qwen4 to run locally. Compare results on 40 real pull requests and two synthetic suites.
---

# Choose a Review Model

**Use Claude Sonnet 5.5 for everyday reviews.** It returned fewer comments
and finished about ten times faster than Gemini in our real PR benchmark.

```bash
lgtmaybe review --provider openrouter --model anthropic/claude-sonnet-5.5
```

**Choose Gemini 4 Neon for maximum recall.** It caught the most target
defects of the three models we tested. Use it when finding more bugs matters
more than review time or cost.

```bash
lgtmaybe review --provider vertex --model gemini-4-neon
```

**Choose Claude Haiku 5.5 when cost matters most.** It costs about 6% of
what Sonnet does per small PR and about 3% of what Neon does. Expect it to miss
more bugs and raise more false alarms than Sonnet on small changes. On the
newer larger-diff suite it missed too many bugs in the biggest changes, so use
Sonnet for large PRs.

```bash
lgtmaybe review --provider openrouter --model anthropic/claude-haiku-5.5
```

DeepSeek v4.1 Flash now scores close to Haiku on small changes for a little
less. It raises more false alarms, though, and does worse on larger diffs.

Meta Muse Ember costs about the same and ties Haiku on small changes. It
scores far higher on larger diffs, but litellm does not list it yet, so
lgtmaybe cannot fit its context window or detect its features.

**Choose Swift-Qwen4 to keep your code on your own machine.** It is our
default [local model](#local-models) because it stays fast on large PRs. Muse
Glimmer 1.5 scores higher, but took almost four times as long on them.

The Sonnet and Haiku examples use [OpenRouter](review-with-openrouter.md)
and the Gemini example uses [Vertex AI](review-with-vertex-wif.md). We
benchmarked them all on OpenRouter, where Gemini’s model ID is
`google/gemini-4-neon`. Haiku 5.5 and Muse Ember were scored on the synthetic
suites only, not on the real pull requests.

## Results on 40 Real Pull Requests

We ran the same [lgtmaybe reviewer](https://github.com/MattJColes/lgtmaybe/commit/6150c2036b92b49b7ad613a121eb6ee7adffb82b)
on 40 public PRs from 31 repositories. We selected one target per PR from
review comments. We also reviewed each PR after the repair as a control.
Recall is the share of targets found in the original PRs.

| Model | Targets found (recall) | Controls with false positives | Comments across 80 reviews | Median time | Est. cost per review |
|---|---:|---:|---:|---:|---:|
| Claude Sonnet 5.5 | 9/40 (22.5%) | 0/40 | 49 | 18 s | $0.12 |
| Gemini 4 Neon | 13/40 (32.5%) | 1/40 | 106 | 180 s | $0.71 |
| Qwen4 35B on Exodus (local) | 5/40 (12.5%) | 5/40 | 96 | 75 s | Unmetered |

We judged findings manually with model names hidden. Comments include advice
and other valid findings. A control can still have unrelated bugs. One Qwen4
review was incomplete. Hosted costs are estimates from OpenRouter balance
changes. Times depend on the provider and hardware.

Gemini caught five targets Sonnet missed. Sonnet caught one Gemini missed.
The difference was not statistically significant (Holm-adjusted p = 0.44).
A later audit questioned five targets all three missed. Excluding those pairs
raised recall to 13/35 (37.1%) for Gemini, 9/35 (25.7%) for Sonnet and 5/35
(14.3%) for Qwen4. The table keeps the original sample.

## Compare Models on Synthetic Changes

The scores below combine precision, recall and review completeness. Compare
them within each suite, separately from the real PR recall above. This summary
uses the older suites, breadth v3 and long horizon v3, because they cover the
most models. The [latest runs](#latest-runs-on-lgtmaybe-481) rerun five of them.
The newest [local results](#local-models-on-lgtmaybe-4120) use lgtmaybe 4.12.0.

| Need | Model | Small changes | Est. cost / small PR | Larger diffs | Est. cost / 1k lines |
|---|---|---:|---:|---:|---:|
| Highest synthetic scores | `google/gemini-4-neon` | 81.2% | $0.20 | 100.0% | $2.94 |
| Everyday reviews | `anthropic/claude-sonnet-5.5` | 77.0% | $0.11 | 93.8% | $1.47 |
| Mid-price | `z-ai/glm-5.4` | 72.8% | $0.042 | 87.5% | $1.38 |
| Low cost, best on small changes | `anthropic/claude-haiku-5.5` | 67.2% | $0.0064 | 88.8% | $0.077 |
| Low cost, best on larger diffs | `meta/muse-ember` | 65.5% | $0.0059 | 98.0% | $0.086 |
| Local, fastest on large PRs | `ukisai/Swift-Qwen4-35B-A3B` | 65.5% | $0.0024 | 85.2% | $0.024 |
| Local, highest scores | `meta-models/Muse-Glimmer-1.5-30B-NVFP4` | 69.3% | $0.011 | 96.9% | $0.21 |

The two low-cost models cost about 3% of what Neon does. On small changes they
miss more bugs and raise more false alarms. They stayed strong on the older
larger-diff suite, but Haiku failed the large-PR check on the newer one. Muse
Ember has not been rerun.

Try the candidates on recent pull requests before you choose a team default.

## Latest Runs on lgtmaybe 4.8.1

On 20 December 2026 we reran five models on lgtmaybe 4.8.1, using newer
versions of both suites. Sonnet 5.5 still leads both. It is the only one of
the five that handles large PRs, and all five caught every test gap. The
tables are under [Cloud models](#cloud-models) and
[Local models](#local-models).

To compare like with like, we also rescored the new runs on just the 53 cases
the two breadth suites share. Four models scored within a few points of their
lgtmaybe 4.1.1 runs, which counts as a tie. DeepSeek v4.1 Flash gained 7
points, from 62.0% to 69.2%, because it raised 17 fewer false positives.
Swift-Qwen4 lost about 3 points, and Haiku left fewer clean changes alone.

Swift-Qwen4 has since been rerun on lgtmaybe 4.12.0, so the local tables show
that newer run.

The newer long-horizon suite has different cases, so its scores do not compare
with the older one.

## What the Suites Measure

- **Breadth v3 (small changes):** 53 cases across seven programming languages.
  Seventeen of them are clean. Most change fewer than 100 lines.
- **Breadth v3.1:** The same 53 cases plus 26 more, which check spec
  assertions and tests related to the change. It has 79 cases, 30 of them clean.
- **Long horizon v3 (larger diffs):** Four Python changes with 32 planted bugs that
  cross files, plus one clean change. The diffs run from about 540 to 2,270
  lines. Nothing here shows how a model copes with a longer pull request.
- **Long horizon v4.1:** Four new Python changes from about 750 to 4,820 lines,
  plus one clean change. They hold 32 implementation bugs and 8 missing tests. A
  model handles large PRs when it finds at least six of the eight bugs at every
  size. Test gaps never count towards that check.

Each model reviews each suite three times, and the tables show the median.
Compare scores within a suite, never across suites.

The score is F0.5, which weights precision twice as heavily as recall. It is
multiplied by completeness, the share of review
[lenses](../reference/glossary.md#lens) that returned parseable findings. A
finding that matches no planted bug counts as a false positive, even if it might
help on real code.

Recall in the breadth tables is balanced: each language and lens counts equally.
Clean pass is the share of clean changes on which the model returned no findings.

Treat models within a few points of each other as tied. Two runs of the same
model can differ by several points.

## How to Read the Costs

Synthetic suite costs are rough estimates from OpenRouter list prices on 15
December 2026. Later runs use the latest price recorded by their run date.
Prices never affect a score. Every model is priced this way, including local
ones, so you can compare them.

A dagger (†) marks best value: no other model in this guide scores at least as
well on that suite for less. The benchmark repository explains
[how the cost is estimated][cost].

## Cloud Models

A model is listed here if its weights are closed, or if it is too big to run on a
machine with 128 GB of memory.

### Small Changes: Breadth v3.1 on lgtmaybe 4.8.1

| Model | Score | Est. cost / small PR | Recall | Precision | False positives | Clean pass |
|---|---:|---:|---:|---:|---:|---:|
| `anthropic/claude-sonnet-5.5` | 77.1% | $0.10 † | 80.7% | 75.2% | 27 | 63.3% |
| `anthropic/claude-haiku-5.5` | 68.3% | $0.0063 † | 75.9% | 66.7% | 38 | 46.7% |
| `deepseek/deepseek-v4.1-flash-1214` | 67.2% | $0.0052 | 89.2% | 63.3% | 51 | 43.3% |
| `openai/gpt-6-luna` | 63.1% | $0.0035 | 63.3% | 63.1% | 37 | 70.0% |

### Larger Diffs: Long Horizon v4.1 on lgtmaybe 4.8.1

| Model | Score | Handles large PRs | Test gaps caught | Est. cost / 1k lines | Recall | Precision | False positives |
|---|---:|---|---:|---:|---:|---:|---:|
| `anthropic/claude-sonnet-5.5` | 90.1% | Yes | 8/8 | $0.75 † | 85.0% | 91.9% | 3 |
| `anthropic/claude-haiku-5.5` | 71.8% | No | 8/8 | $0.046 † | 67.5% | 73.0% | 10 |
| `deepseek/deepseek-v4.1-flash-1214` | 59.8% | No | 8/8 | $0.065 | 82.5% | 55.9% | 26 |
| `openai/gpt-6-luna` | 56.5% | No | 8/8 | $0.030 | 70.0% | 53.8% | 24 |

Recall here covers the 32 implementation bugs and the 8 test gaps.

### Small Changes: Breadth v3

| Model | Score | Est. cost / small PR | Recall | Precision | False positives | Clean pass | lgtmaybe |
|---|---:|---:|---:|---:|---:|---:|---|
| `google/gemini-4-neon` | 81.2% | $0.20 † | 96.4% | 78.1% | 23 | 76.5% | 4.1.0 |
| `anthropic/claude-opus-4.8` | 78.4% | $0.27 | 75.9% | 78.3% | 18 | 82.4% | 4.1.0 |
| `anthropic/claude-sonnet-5.5` | 77.0% | $0.11 † | 78.3% | 76.4% | 21 | 70.6% | 4.1.1 |
| `anthropic/claude-fable-5.2` | 76.8% | $0.46 | 85.5% | 75.2% | 25 | 88.2% | 4.1.0 |
| `anthropic/claude-sonnet-4.6` | 75.2% | $0.13 | 71.1% | 76.2% | 19 | 41.2% | 4.1.0 |
| `anthropic/claude-opus-5.5` | 74.8% | $0.21 | 94.0% | 71.6% | 31 | 52.9% | 4.1.1 |
| `anthropic/claude-opus-4.6` | 74.1% | $0.20 | 66.3% | 77.0% | 17 | 76.5% | 4.1.0 |
| `z-ai/glm-5.4` | 72.8% | $0.042 † | 77.1% | 71.7% | 26 | 70.6% | 4.1.1 |
| `google/gemini-4-carbon` | 69.0% | $0.19 | 91.6% | 65.0% | 42 | 52.9% | 4.1.0 |
| `anthropic/claude-sonnet-5` | 68.8% | $0.11 | 47.0% | 79.6% | 10 | 64.7% | 4.1.0 |
| `moonshotai/kimi-k3.1-pro` | 68.4% | $0.032 | 77.1% | 66.3% | 33 | 58.8% | 4.1.0 |
| `anthropic/claude-haiku-5.5` | 67.2% | $0.0064 † | 71.1% | 66.3% | 33 | 52.9% | 4.1.1 |
| `meta/muse-ember` | 65.5% | $0.0059 † | 77.1% | 63.2% | 39 | 70.6% | 4.1.0 |
| `anthropic/claude-opus-5` | 64.5% | $0.29 | 88.0% | 60.7% | 48 | 52.9% | 4.1.0 |
| `thinkingmachines/inkling-2-small` | 62.8% | $0.028 | 80.7% | 64.2% | 39 | 35.3% | 4.1.0 |
| `openai/gpt-6-luna` | 62.7% | $0.0036 | 56.6% | 64.5% | 28 | 70.6% | 4.1.1 |
| `deepseek/deepseek-v4.1-flash-1214` | 62.0% | $0.0040 | 89.2% | 57.5% | 57 | 41.2% | 4.1.1 |
| `amazon/ergo-1.0` | 57.9% | $0.12 | 77.1% | 55.0% | 54 | 41.2% | 4.1.0 |
| `qwen/qwen4-max` | 56.1% | $0.095 | 89.2% | 51.4% | 72 | 23.5% | 4.1.0 |
| `openai/gpt-6.2-sol` | 45.3% | $0.069 | 79.5% | 40.8% | 99 | 23.5% | 4.1.1 |

lgtmaybe 4.1.1 fixed a fault that dropped correct findings about a committed
[spec](../reference/glossary.md#spec-lens). Models marked 4.1.0 ran before that
fix. Most would probably find more on 4.1.1, so allow for that when you compare
the two versions.

GPT-6.3 Astra has no score here. Its run was stopped early because of time and
cost, after repeated calls reached the output cap.

### Larger Diffs: Long Horizon v3

| Model | Score | Est. cost / 1k lines | Recall | Precision | False positives |
|---|---:|---:|---:|---:|---:|
| `google/gemini-4-carbon` | 100.0% | $3.17 | 100.0% | 100.0% | 0 |
| `google/gemini-4-neon` | 100.0% | $2.94 † | 100.0% | 100.0% | 0 |
| `meta/muse-ember` | 98.0% | $0.086 † | 100.0% | 100.0% | 0 |
| `anthropic/claude-fable-5.2` | 95.2% | $6.85 | 100.0% | 94.1% | 2 |
| `anthropic/claude-sonnet-5.5` | 93.8% | $1.47 | 93.8% | 93.8% | 2 |
| `anthropic/claude-opus-5.5` | 92.3% | $2.90 | 100.0% | 91.2% | 3 |
| `moonshotai/kimi-k3.1-pro` | 88.9% | $0.77 | 100.0% | 86.5% | 5 |
| `anthropic/claude-haiku-5.5` | 88.8% | $0.077 † | 84.4% | 90.0% | 3 |
| `z-ai/glm-5.4` | 87.5% | $1.38 | 90.6% | 87.5% | 4 |
| `openai/gpt-6-luna` | 86.5% | $0.048 † | 84.4% | 87.1% | 4 |
| `deepseek/deepseek-v4.1-flash-1214` | 85.3% | $0.076 | 90.6% | 90.0% | 3 |
| `qwen/qwen4-max` | 83.3% | $1.26 | 100.0% | 80.0% | 8 |
| `amazon/ergo-1.0` | 81.7% | $0.88 | 100.0% | 80.0% | 8 |
| `anthropic/claude-sonnet-5` | 79.9% | $2.57 | 71.9% | 82.1% | 5 |
| `anthropic/claude-opus-5` | 77.5% | $4.74 | 96.9% | 73.8% | 11 |
| `thinkingmachines/inkling-2-small` | 70.5% | $0.45 | 81.2% | 74.3% | 9 |
| `anthropic/claude-opus-4.6` | 68.5% | $2.76 | 71.9% | 67.6% | 11 |
| `anthropic/claude-opus-4.8` | 53.2% | $3.52 | 62.5% | 51.3% | 19 |
| `anthropic/claude-sonnet-4.6` | 48.9% | $1.66 | 56.2% | 47.4% | 20 |
| `openai/gpt-6.2-sol` | 48.8% | $0.95 | 100.0% | 43.2% | 42 |
| `openai/gpt-6.3-astra` | 39.8% | $4.80 | 87.5% | 35.0% | 52 |

All of these runs used lgtmaybe 4.1.0. The 4.1.1 fix does not affect this suite,
because its cases contain no spec.

**This suite no longer separates the strongest models.** Several score close to
100%, so small gaps at the top mean little. Use the breadth score and the cost to
choose between them. The newer v4.1 suite is harder and spreads them out again.

## Local Models

A model is listed here if its weights are open and it fits in 128 GB of memory at
2 bits per weight or more. Some were measured through OpenRouter, so a compressed
copy on your own machine may score lower.

### Local Models on lgtmaybe 4.12.0

On 23 December 2026 we ran both models on Basalt 0.11.0. Each had the same 48 GB
NVIDIA card to itself and handled eight requests at once.

Small changes, on breadth v3.1:

| Model | Score | Est. cost / small PR | Recall | Precision | False positives | Clean pass |
|---|---:|---:|---:|---:|---:|---:|
| Muse Glimmer 1.5 30B NVFP4 | 72.5% | $0.011 † | 80.1% | 70.8% | 33 | 63.3% |
| `ukisai/Swift-Qwen4-35B-A3B` | 67.5% | $0.0015 † | 83.7% | 64.3% | 46 | 43.3% |

Larger diffs, on long horizon v4.1:

| Model | Score | Handles large PRs | Test gaps caught | Est. cost / 1k lines | Recall | Precision | False positives |
|---|---:|---|---:|---:|---:|---:|---:|
| Muse Glimmer 1.5 30B NVFP4 | 72.4% | No | 8/8 | $0.16 † | 82.5% | 70.2% | 14 |
| `ukisai/Swift-Qwen4-35B-A3B` | 69.4% | No | 7/8 | $0.012 † | 70.0% | 68.2% | 14 |

Time on that card:

| Model | Median small review | Small suite | Median large review | Large suite | Output speed, small / large |
|---|---:|---:|---:|---:|---:|
| Muse Glimmer 1.5 30B NVFP4 | 8 s | 39 min | 585 s | 2 h 32 min | 299 / 299 tok/s |
| `ukisai/Swift-Qwen4-35B-A3B` | 9 s | 49 min | 156 s | 44 min | 793 / 711 tok/s |

Muse generates tokens more slowly. On small changes it also writes 3.3 times
fewer of them, so it finishes sooner. On large PRs it writes 1.5 times more.

### Small Changes on Local Models

| Model | Score | Est. cost / small PR | Recall | Precision | False positives | Clean pass | lgtmaybe |
|---|---:|---:|---:|---:|---:|---:|---|
| `meta-models/Muse-Glimmer-1.5-30B-NVFP4` | 69.3% | $0.011 † | 79.5% | 67.0% | 34 | 64.7% | 4.1.1 |
| `ukisai/Swift-Qwen4-35B-A3B` | 65.5% | $0.0024 † | 86.7% | 61.7% | 46 | 41.2% | 4.1.1 |
| `z-ai/glm-5.3-flash` | 63.7% | $0.0017 † | 72.3% | 63.3% | 36 | 47.1% | 4.1.0 |
| `qwen/qwen3.8-27b` | 61.9% | $0.026 | 69.9% | 63.9% | 33 | 64.7% | 4.1.0 |
| `ukisai/Swift-1.5-Qwen3.8-Flash-Next-GGUF-IQ4_XS` | 59.6% | $0.0081 | 79.5% | 56.8% | 51 | 41.2% | 4.1.1 |
| `thinkingmachines/inkling-2-mini` | 56.1% | $0.0042 | 75.9% | 52.3% | 61 | 47.1% | 4.1.0 |
| `qwen/qwen3.5-9b` | 45.7% | $0.013 | 38.6% | 49.3% | 35 | 58.8% | 4.1.0 |
| `google/gemma-4-26b-a4b-it` | 45.0% | $0.024 | 63.9% | 47.8% | 60 | 58.8% | 4.1.0 |
| `openai/gpt-oss-120b` | 37.7% | $0.0038 | 50.6% | 35.5% | 80 | 47.1% | 4.1.0 |
| `mistralai/mistral-small-2603` | 28.0% | $0.016 | 54.2% | 25.5% | 140 | 11.8% | 4.1.0 |
| `openai/gpt-oss-20b` | 27.3% | $0.00090 † | 27.7% | 37.9% | 42 | 70.6% | 4.1.0 |

### Larger Diffs on Local Models

| Model | Score | Est. cost / 1k lines | Recall | Precision | False positives |
|---|---:|---:|---:|---:|---:|
| `meta-models/Muse-Glimmer-1.5-30B-NVFP4` | 96.9% | $0.21 | 96.9% | 96.9% | 1 |
| `ukisai/Swift-Qwen4-35B-A3B` | 85.2% | $0.024 † | 96.9% | 83.3% | 6 |
| `z-ai/glm-5.3-flash` | 67.3% | $0.044 | 93.8% | 63.6% | 16 |
| `thinkingmachines/inkling-2-mini` | 46.1% | $0.15 | 90.6% | 42.0% | 40 |
| `qwen/qwen3.8-27b` | 45.1% | $0.35 | 75.0% | 40.6% | 38 |
| `qwen/qwen3.6-35b-a3b` | 43.8% | $0.19 | 25.0% | 61.5% | 5 |
| `openai/gpt-oss-120b` | 41.7% | $0.055 | 50.0% | 40.0% | 24 |
| `ukisai/Swift-1.5-Qwen3.8-Flash-Next-GGUF-IQ4_XS` | 34.8% | $0.13 | 75.0% | 60.0% | 16 |
| `google/gemma-4-31b-it` | 32.3% | $0.14 | 28.1% | 37.5% | 14 |
| `google/gemma-4-26b-a4b-it` | 17.9% | $0.039 | 9.4% | 18.5% | 14 |
| `mistralai/mistral-small-2603` | 4.3% | $0.098 | 28.1% | 3.5% | 272 |
| `qwen/qwen3.5-9b` | 1.0% | $0.054 | 6.2% | 0.9% | 231 |

The Swift-Qwen4 result here comes from lgtmaybe 4.9.3.

**Start with Swift-Qwen4.** A large PR takes it about 2.5 minutes, against
almost 10 for Muse. Run it on Basalt with the NVFP4 KV cache (`--kv nvfp4`),
which needs an NVIDIA Blackwell GPU.

**Choose Muse Glimmer 1.5 when most of your PRs are small.** It scored higher
there, raised 13 fewer false positives and finished slightly sooner. It also
scored higher on larger diffs, if you can wait. We ran the
`jesdga/Muse-Glimmer-1.5-Basalt` build on Basalt with an int8 KV cache.

Neither model handles the largest PRs well. Use Sonnet 5.5 for those if your
code can leave your machine.

Point lgtmaybe at the server's OpenAI-compatible endpoint:

```bash
OPENAI_COMPATIBLE_API_KEY=<key> lgtmaybe review \
  --provider openai-compatible \
  --model ukisai/Swift-Qwen4-35B-A3B \
  --api-base http://127.0.0.1:8000/v1
```

Basalt requires the API key on any address beyond localhost.

**Swift Flash-Next is a weaker choice, even with more memory.** We ran
`ukisai/Swift-1.5-Qwen3.8-Flash-Next-GGUF-IQ4_XS` on llama.cpp on a Framework
Desktop (Ryzen AI Max+ 395, 128 GB). It scores below Swift-Qwen4 on both suites.
On larger diffs it completed only 62.0% of the review lenses, because many calls
reached the output cap and slow reviews ran into the one-hour review limit.
Faster hardware may finish more of them. Its licence limits commercial use, so read
it before using the model at work.

Three models are missing a score:

- **Gemma 4 31B** failed on small changes because its calls kept reaching the
  output cap.
- **GPT-OSS 20B** failed on larger diffs because it returned invalid JSON.
- **Qwen3.6 35B** has no small-change score because its run was stopped early.

See [Run locally](run-locally.md) for hardware guidance and for ollama,
llama.cpp and vLLM setup. The
[archive](../reference/model-benchmark-archive.md#local-models-on-lgtmaybe-3x)
compares servers, speed and settings for Qwen4.

## Why a Bigger Model Can Score Lower

A bigger model often finds more bugs, but it can also report more that is not a
planted bug. These pairs show it on small changes:

| Model | Score | Recall | False positives |
|---|---:|---:|---:|
| `anthropic/claude-sonnet-5.5` | 77.0% | 78.3% | 21 |
| `anthropic/claude-opus-5.5` | 74.8% | 94.0% | 31 |
| `openai/gpt-6-luna` | 62.7% | 56.6% | 28 |
| `openai/gpt-6.2-sol` | 45.3% | 79.5% | 99 |

Reviewing code rewards knowing what not to flag. The score weights precision
twice as heavily as recall, so extra false positives cost more than extra bugs
gain. If you would rather catch everything and skip some noise, compare recall as
well as the score.

The benchmark shows this pattern but not why the models behave this way.

## Source and Limits

These results come from lgtmaybe 4.1.0 and 4.1.1 runs on 15 to 19 December 2026,
and lgtmaybe 4.8.1 runs on 20 December 2026. The newer local runs used lgtmaybe
4.9.3 on 22 December and 4.12.0 on 23 December 2026.

The
[benchmark repository][bench] holds the live leaderboard,
[complete results][results], reproducible commands, and the raw results.

The suites changed for 4.x, with harder cases and different scoring. Do not
compare these scores with older ones. The
[model benchmark archive](../reference/model-benchmark-archive.md) keeps the
lgtmaybe 3.x and 2.8.5 results.

The corpus is synthetic. It does not measure availability, data handling, or how
a model performs on your codebase.

[bench]: https://github.com/MattJColes/lgtmaybe-benchmarks
[cost]: https://github.com/MattJColes/lgtmaybe-benchmarks#how-the-cost-is-estimated
[results]: https://github.com/MattJColes/lgtmaybe-benchmarks/blob/main/RESULTS.md

---
description: Choose Sonnet 5.5 for everyday reviews, Gemini 4 Neon for maximum recall, Haiku 5.5 for low cost or Swift-Qwen4 to run locally.
---

# Choose a Review Model

**Use Claude Sonnet 5.5 if you are not sure.** Both Sonnet versions
passed our [large-PR check](../reference/model-benchmarks.md#larger-diffs-long-horizon-v41).
Sonnet 5.6 caught more targets but raised 34 false alarms against 3 for 5.5.

The command below uses
[OpenRouter](review-with-openrouter.md). Set `OPENROUTER_API_KEY` first.

To keep the diff on your machine, skip to [Local Models](#local-models).

```bash
lgtmaybe review --provider openrouter --model anthropic/claude-sonnet-5.5
```

Choose by the trade-off that matters most to your team.

| You want | Use | Trade-off |
|---|---|---|
| The most bugs found | Gemini 4 Neon | About ten times slower than Sonnet, and dearer |
| A low cost | Claude Haiku 5.5 | Misses more bugs, so avoid it on large PRs |
| The lowest cost, small PRs only | DeepSeek v4.1 Flash | Raises more false alarms, and floods large PRs with them |
| Code kept on your machine | [Swift-Qwen4](#local-models) | Needs a GPU, and misses more bugs |

Then try your choice on a few recent pull requests. Benchmarks cannot tell you how
a model performs on your codebase.

## Cloud Models

| Model | Small changes | Larger diffs | Est. cost / small PR | Passes large-PR check |
|---|---:|---:|---:|---|
| `google/gemini-4-neon` | 81.2% | 100.0% | $0.20 | Not tested |
| `anthropic/claude-sonnet-5.5` | 77.0% | 93.8% | $0.11 | Yes |
| `anthropic/claude-haiku-5.5` | 67.2% | 88.8% | $0.0064 | No |
| `deepseek/deepseek-v4.1-flash-1214` | 62.0% | 85.3% | $0.0040 | No |

**Keep DeepSeek v4.1 Flash to small PRs.** The scores above are from older test
suites. In our latest runs it tied Haiku on small changes, for about a quarter of
the cost. On our largest test PR it left 60 to 94 comments per review.

These model IDs are for [OpenRouter](review-with-openrouter.md). You can also run
Gemini through [Vertex AI](review-with-vertex-wif.md):

```bash
lgtmaybe review --provider vertex --model gemini-4-neon
```

## Local Models

**Choose Swift-Qwen4 for speed or Muse Glimmer 1.5 for fewer false alarms.**
Both beat Swift Flash-Next and NemoChonk Nano on the
[newer suites](../reference/model-benchmarks.md#local-models-on-lgtmaybe-4120).
No local model passed the large-PR check.

The scores below use the older suites, as in the cloud table.

| Model | Small changes | Larger diffs | Median large review | Passes large-PR check |
|---|---:|---:|---:|---|
| `meta-models/Muse-Glimmer-1.5-30B-NVFP4` | 69.3% | 96.9% | 585 s | No |
| `ukisai/Swift-Qwen4-35B-A3B` | 65.5% | 85.2% | 156 s | No |
| `z-ai/glm-5.3-flash` | 63.7% | 67.3% | Not measured | Not tested |

Run Swift-Qwen4 on Basalt with `--kv nvfp4`. This needs an NVIDIA Blackwell GPU.

Muse is a good fit for small PRs. On large PRs it takes almost four times as long.

Point lgtmaybe at your server:

```bash
OPENAI_COMPATIBLE_API_KEY=<key> lgtmaybe review \
  --provider openai-compatible \
  --model ukisai/Swift-Qwen4-35B-A3B \
  --api-base http://127.0.0.1:8000/v1
```

Basalt requires the API key on any address beyond localhost. See
[Run locally](run-locally.md) for hardware and server setup.

## How to Read the Scores

- **A higher score is better.** It rewards finding planted bugs and takes marks
  off for false alarms.
- **Treat models within a few points as tied.** Two runs of the same model can
  differ by that much.
- **Compare down a column, never across.** Small changes and larger diffs are
  separate suites.
- **The large-PR check is a newer, harder test.** A model passes when it finds at
  least six of eight bugs at every size, up to about 4,800 changed lines.
- **Costs are estimates** from OpenRouter list prices.

[Model benchmark results](../reference/model-benchmarks.md) has every model we
tested, the results on 40 real pull requests, and how we measured them.

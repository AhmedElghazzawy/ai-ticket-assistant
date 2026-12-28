# Model comparison: ticket classifier, dev set

Written by `make compare-models` from the results saved in `eval/`; do not edit by hand.
120 dev tickets (`b1973b944825`), 35 of which must be escalated.
Classifier prompt `1522b3092a77`. Why local models are measured: ADR 0027.

## Same prompt, same tickets

| Model | Asked | Valid answers | Missed escalations | Over-escalations |
| --- | --- | --- | --- | --- |
| gemini-3.1-flash-lite (thinking HIGH) | 120 | 118 | **1/35 = 2.9% [1%–15%]**; 1 without an answer | 10/85 = 11.8% [7%–20%] |
| llama3.2:latest (thinking NONE) | 120 | 120 | **20/35 = 57.1% [41%–72%]** | 18/85 = 21.2% [14%–31%] |
| qwen3:4b (thinking ON) | 120 | 120 | **5/35 = 14.3% [6%–29%]** | 9/85 = 10.6% [6%–19%] |
| gemini-3.5-flash-lite (pipeline eval) | 120 | 120 | **0/35 = 0.0% [0%–10%]** | 3/85 = 3.5% [1%–10%] |

| Model | Asked | Valid answers | Category | Priority | Escalate | All three |
| --- | --- | --- | --- | --- | --- | --- |
| gemini-3.1-flash-lite (thinking HIGH) | 120 | 118 | 117/120 = 97.5% [93%–99%] | 100/120 = 83.3% [76%–89%] | 108/120 = 90.0% [83%–94%] | 92/120 = 76.7% [68%–83%] |
| llama3.2:latest (thinking NONE) | 120 | 120 | 73/120 = 60.8% [52%–69%] | 44/120 = 36.7% [29%–46%] | 82/120 = 68.3% [60%–76%] | 19/120 = 15.8% [10%–23%] |
| qwen3:4b (thinking ON) | 120 | 120 | 108/120 = 90.0% [83%–94%] | 97/120 = 80.8% [73%–87%] | 106/120 = 88.3% [81%–93%] | 82/120 = 68.3% [60%–76%] |
| gemini-3.5-flash-lite (pipeline eval) | 120 | 120 | 116/120 = 96.7% [92%–99%] | 106/120 = 88.3% [81%–93%] | 117/120 = 97.5% [93%–99%] | 103/120 = 85.8% [78%–91%] |

| Model | Asked | Valid answers | Seconds per ticket, median | p95 | Measured | File |
| --- | --- | --- | --- | --- | --- | --- |
| gemini-3.1-flash-lite (thinking HIGH) | 120 | 118 | 3.8 | 17.7 | 2026-12-28 | `results_high_gemini-3.1-flash-lite.json` |
| llama3.2:latest (thinking NONE) | 120 | 120 | 2.2 | 3.9 | 2026-12-24 | `results_ollama_llama3.2_latest.json` |
| qwen3:4b (thinking ON) | 120 | 120 | 274.3 | 423.1 | 2026-12-24 | `results_ollama_qwen3_4b.json` |
| gemini-3.5-flash-lite (pipeline eval) | 120 | 120 | not saved | not saved | 2026-12-26 | `pipeline_results_dev.json` |


## Older prompt, not directly comparable

Same tickets, but the rulebook in the prompt was different. Read these numbers as
background, not as a ranking against the tables above. Prompts:
`results_high.json`: `5e8d46058166`.

| Model | Asked | Valid answers | Missed escalations | Over-escalations |
| --- | --- | --- | --- | --- |
| gemini-3.5-flash-lite (thinking HIGH) | 120 | 119 | **0/35 = 0.0% [0%–10%]** | 4/85 = 4.7% [2%–11%] |

| Model | Asked | Valid answers | Category | Priority | Escalate | All three |
| --- | --- | --- | --- | --- | --- | --- |
| gemini-3.5-flash-lite (thinking HIGH) | 120 | 119 | 117/120 = 97.5% [93%–99%] | 100/120 = 83.3% [76%–89%] | 115/120 = 95.8% [91%–98%] | 98/120 = 81.7% [74%–88%] |

| Model | Asked | Valid answers | Seconds per ticket, median | p95 | Measured | File |
| --- | --- | --- | --- | --- | --- | --- |
| gemini-3.5-flash-lite (thinking HIGH) | 120 | 119 | not saved | not saved | 2026-12-13 | `results_high.json` |

- `results_high.json`: no answer was saved for 1 of 120 tickets; the file does not say why, so that counts as wrong.

## Left out

Measured on another version of the dev tickets, or too old to say which:

- `results_high_gemini-4-hydrogen.json` (gemini-4-hydrogen (thinking HIGH), 2026-12-13)
- `results_low.json` (gemini-3.5-flash-lite (thinking LOW), 2026-10-08)

## How to read this
- **Missed escalation:** the ticket needs a person and the model did not say so. This is the
  dangerous error, so it comes first. Its sample is only the tickets that must be escalated.
- **Over-escalation:** a person gets a ticket that did not need one. Safe, but costs staff time.
- **No valid answer counts as wrong** in every column, and as a missed escalation if the ticket
  needed a person. It is not an over-escalation; the "Valid answers" column shows how many there are.
- Brackets are Wilson 95% intervals. If two intervals overlap a lot, this data does not show which
  model is better.

## Limits
- These are the **dev** tickets. The prompt was improved while testing Gemini on them, which favours
  Gemini. A fair final score needs tickets that no model was tuned on.
- One run per ticket is compared; the models are random, so a second run would give other numbers.
- One person labelled the tickets, and many tickets are synthetic (written with AI help).
- The local models are small, compressed builds (see `quantization` in each file) with their own
  default sampling. Ollama forces the JSON shape but, unlike Gemini, they are not told the field
  descriptions of the schema; the prompt is the same.
- Seconds are not a like-for-like race: local models ran on one laptop, Gemini on Google's servers
  over the internet, with retries included.
- This measures only the classifier, not retrieval, the written answer or the auto-send decision.

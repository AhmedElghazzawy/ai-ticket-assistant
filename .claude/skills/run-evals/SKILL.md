---
name: run-evals
description: Run a classifier, retrieval, pipeline, security or general-questions evaluation with real Gemini calls - choosing the dataset safely, respecting rate limits, never tuning on locked sets, and reporting sample sizes and 95% intervals.
---

# Run evals

Evals make real, paid Gemini calls. Run one only when the user asks, and say how many calls it makes.

## Datasets
| Name | File | Use |
|---|---|---|
| dev | data/tickets/tickets.jsonl | Tuning prompts and reading mistakes |
| web | data/tickets/web_tickets.jsonl | Dev questions answered only on bilecik.edu.tr (site search, ADR 0024) |
| test | data/tickets/test_tickets.jsonl | LOCKED: final score only, never tune on it |
| realistic | data/tickets/realistic_tickets.jsonl | LOCKED realistic set: final score only |
| extra | data/tickets/extra_tickets.jsonl | 240 dev tickets, labels by AI models only (ADR 0029); two days of quota |
| final | data/tickets/final_tickets.jsonl | LOCKED, 160 tickets, labels by AI models only: final score only |

Never change a prompt, a rule or a threshold after looking at locked-set results (ADR 0003). If a locked
run shows a problem, write it down; fixing it needs NEW tickets to measure the fix.

## Commands
| Eval | Command | Calls |
|---|---|---|
| Classifier | `make eval SUITE=classifier [SET=test\|realistic] [LEVEL=low]` | 2 runs per ticket |
| Retrieval (hit@3) | `make eval SUITE=retrieval` | embeddings only, every set |
| Pipeline (unsafe auto-sends) | `make eval SUITE=pipeline [SET=test\|realistic] [MODEL=...]` | 2 per ticket |
| Prompt injection | `make eval SUITE=security` | 15 probes (3 hide the attack in a web page) |
| General questions | `make eval SUITE=general` | 70 messages, 2-3 each; `wrongly_closed` must stay empty |

The scripts already wait between calls and ask a busy model again; never wrap them in a faster loop.
- Failed tries count toward the free 500 requests a day. When Google is busy, put
  `GEMINI_RETRY_ATTEMPTS=2` in front of the command, or a day's quota measures only about 70 tickets.
- A pipeline run saves after every ticket (`eval/*.partial.json`). The same command continues it if the
  pipeline's code, prompts, documents and data did not change and were committed.
- On a Mac: `caffeinate -di make eval ...` with the lid open; a closed Mac sleeps anyway.

## Reporting
- Every number with its sample size and the Wilson 95% interval (`src/helpdesk/evals/stats.py`), e.g.
  "72.5% (57-84%, n=40)".
- Missed escalations first: they are the most dangerous error.
- Compare with the previous saved result in `eval/` and say whether the difference is larger than the
  interval. Two runs that differ inside the interval are noise (temperature is 1.0).
- Say which prompt version produced the result: every saved file has a `run` block (git commit, dirty
  flag, prompt hashes, dataset and knowledge-base hashes, model; `src/helpdesk/evals/report.py`).
  Results are files in `eval/`, committed with the change that produced them.
- For a deeper reading, the `eval-analyst` subagent can review the saved JSON.

## Record
docs/dev-notes/journal.md: command, dataset, number of calls, errors, results with intervals, what changed and
what it does NOT prove. Update README and docs/ROADMAP.md numbers only from a saved result file.

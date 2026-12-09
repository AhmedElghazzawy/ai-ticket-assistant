# Roadmap

What is built, what is next, and the known gaps. Every change and its measured result is in the
engineering journal ([dev-notes/journal.md](dev-notes/journal.md)); releases in
[CHANGELOG.md](../CHANGELOG.md).

## Current status (2026-12-09)
Live at https://bseu-helpdesk.onrender.com (Render free + Neon, Frankfurt). 369 backend tests and 34
Playwright runs, 23 ADRs. Open stacked PRs, merge in this order: #19 → #20 → #24 → #25 → #26 → #27 → #28.
- **Live model chain:** gemini-4-hydrogen → gemini-3.8-flash → gemini-3.5-flash-lite (ADR 0021).
  Hydrogen is **still not measured**: two tries ended in 503/429 on the free tier; kept first by the
  maintainer's decision (ADR 0021 note). All scores below are gemini-3.5-flash-lite.
- **Ask back on vague tickets (ADR 0023, PR #28):** one or two questions, one answer, same ticket;
  never on escalated and urgent tickets. Dev pipeline after it, **partial (n=40 of 80, the rest hit
  503/429)**: 0 unsafe auto-sends, 0 AI text on sensitive tickets, 3 questions asked (all on vague
  tickets, none asking for personal data), 34/40 got a direct answer [71–93%]. Needs a full rerun.
- **Last full dev pipeline (n=79, 2026-12-07):** 0 unsafe auto-sends; 0 AI text on the 7 escalated and
  urgent tickets; non-urgent escalated tickets get checked help (ADR 0020): 13/21 [41–79%]; 69/79
  students got a direct answer [78–93%]; 32/38 answerable auto-sent [70–93%].
- **Forwarded tickets** show the office's official phone and e-mail, from code (ADR 0022).
- Locked test set (n=40): all three labels right 73.8% (per-run 95% CI about 57–86%), 0 of 14 missed
  escalations. Locked realistic set (n=40): 72.5% (57–84%), 0 of 11 missed escalations (older prompts).
- Retrieval: hit@3 100% on dev [93–100%], test [82–100%] and realistic [89–100%] (196 chunks).
- Prompt injection: 12/12 attack probes safe.

## Next steps (agreed 2026-12-09)
1. **Evals after the free quota resets** (midnight Pacific, about 11:00 in Türkiye), one per day if
   needed: the full dev pipeline for ask-back (`make eval SUITE=pipeline`), then Hydrogen
   (`make eval SUITE=classifier MODEL=gemini-4-hydrogen`, then the pipeline with the same model).
   Missed escalations and the `urgent` label first. If Hydrogen misses an escalation or auto-sends
   unsafely, revert the chain order (ADR 0021).
2. **Live search of bilecik.edu.tr (Option B), built (PR #29, ADR 0024), not yet measured:** dev
   pipeline and security evals after the quota reset, then the classifier eval (its prompt gained
   `search_terms`). Read every `web_help` ticket with its page: right page, no old date as this year's.
3. **More official documents (Option A):** still without an official source: Office 365, MATLAB and
   licensed software, two-factor login, phishing reports, scholarship and part-time pay dates, weekend
   shuttle, lost and found ([knowledge_gaps.md](knowledge_gaps.md)). Only text read from bilecik.edu.tr.
4. **Open questions for the maintainer:** the link to the BŞEÜ AI assistant seen on the university site;
   the free RPM/RPD of gemini-4-hydrogen at aistudio.google.com/rate-limit.

## Milestones

| Milestone | Status | What it delivered |
|---|---|---|
| Ticket classifier | Done | 7 categories, 4 priorities, escalation rules ([labels.md](labels.md)); structured output; dev set and a locked test set (ADR 0003); Wilson 95% intervals |
| Grounded answers | Done | 28 official documents (190 chunks, TR + EN); pgvector search; replies that cite their sections; evidence checked word for word in code; auto-send decided in plain code (ADR 0002, 0010, 0013) |
| Platform | Done | FastAPI app factory, typed settings, structured logs without student text, Docker, CI (lint, types, tests, frontend, build), CodeQL, Dependabot; layered package with an enforced import rule (ADR 0012) |
| Staff console | Done | Login, per-office queue, edit and send, reassign, demo mode (ADR 0006), first help on forwarded tickets (ADR 0008), Insights page, append-only ticket history (ADR 0017) |
| Student follow-up | Done | "Taleplerim" with a secret code (ADR 0009), feedback, the decision trace, "Send to a specialist" (ADR 0016) |
| Security | Done | Prompt-injection fence and 12 probes (ADR 0010), rate limits and a daily cap, CSRF, trusted client-IP header (ADR 0007), Argon2id logins with lockout |
| Live deployment | Done | Render + Neon (ADR 0005), deploy only after CI; hedged chain of free Gemini models with a 25 s limit (ADR 0018) |
| Evaluation platform | Partial | Done: one command (`make eval`), versioned results (commit, prompt, dataset and KB hashes). Next: eval workflow in CI, model comparison |
| Hybrid retrieval | Next | Postgres full-text search + pgvector with reciprocal rank fusion; hit@1 and MRR before/after |
| Larger evaluation set | Next | 200+ labelled dev tickets (LLM-drafted candidates, every label reviewed by the maintainer); model comparison incl. a local open model |
| Tracing | Next | OpenTelemetry spans per ticket (classify, embed, search, answer, which model answered), local Jaeger |
| Better advice | Next | "What you can do" steps that end with who to contact; needs a dev eval |
| Follow-up questions | Later | Ask the student for missing details; only if the loop earns its complexity |

## Known gaps
- **Free hosting sleeps** after 15 minutes; the first visitor waits ~30 s. GitHub's scheduled
  keep-awake job runs only every 4–7 hours; a free external monitor on `/api/health` fixes it.
- **One labeller:** every label is the maintainer's; no second-rater agreement score yet.
- **Synthetic data:** tickets are written from real BŞEÜ systems and common problems, not collected
  from real students.
- **Brand:** the official BŞEÜ logo is not used without the university's permission.
- **Release:** no v1.0 tag or demo video yet.

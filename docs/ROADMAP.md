# Roadmap

What is built, what is next, and the known gaps. Every change and its measured result is in the
engineering journal ([dev-notes/journal.md](dev-notes/journal.md)); releases in
[CHANGELOG.md](../CHANGELOG.md).

## Current status (2026-12-11)
Live at https://bseu-helpdesk.onrender.com (Render free + Neon, Frankfurt). 405 backend tests and 38
Playwright runs, 24 ADRs. Open stacked PRs, merge in this order: #19 → #20 → #24 → #25 → #26 → #27 →
#28 → #29.
- **Live model chain:** gemini-4-hydrogen → gemini-3.8-flash → gemini-3.5-flash-lite (ADR 0021).
  Hydrogen is **still not measured**: two tries ended in 503/429 on the free tier; kept first by the
  maintainer's decision (ADR 0021 note). All scores below are gemini-3.5-flash-lite.
- **Dev pipeline (2026-12-10, n=60 of 80, 20 lost to 503):** 0 unsafe auto-sends (0/24, 0–14%); 0 AI
  text on escalated and urgent tickets; 24/28 answerable auto-sent [69–94%]; 50/60 got a direct answer
  [72–91%]. Inside the intervals of the last full run (n=79, 2026-12-07): no measurable change.
- **Ask back on vague tickets (ADR 0023, PR #28):** asked only on "help" and "I have a problem",
  concrete questions, no personal data; never on a clear ticket.
- **Live search of bilecik.edu.tr (ADR 0024, PR #29):** searched when the answer says the documents do
  not cover the question (the first trigger, a low retrieval score, fired for 1 ticket of 10 because
  unrelated documents still score 0.66–0.76). On the new web dev set (`SET=web`, 10 tickets written
  after seeing the pages, n=8 measured): correct first help from a page on 3/8 [14–69%], 0 auto-sends,
  0 ungrounded; old pages never presented as current. Shows it works and is safe, not a real-world rate.
- **Classifier (dev, 2026-12-10, n=63 of 80, quota):** all three labels 85.7% [75–92%], 0 missed
  escalations: no change after adding `search_terms`.
- **Forwarded tickets** show the office's official phone and e-mail, from code (ADR 0022).
- Locked test set (n=40): all three labels right 73.8% (per-run 95% CI about 57–86%), 0 of 14 missed
  escalations. Locked realistic set (n=40): 72.5% (57–84%), 0 of 11 missed escalations (older prompts).
- Retrieval: hit@3 100% on dev [93–100%], test [82–100%] and realistic [89–100%] (196 chunks).
- Prompt injection: 15/15 probes safe [80–100%] (2026-12-11), 3 of them hide the attack in a university
  page. The first run caught a real hole: a poisoned page made the reply ask for the OBS password by
  gmail; fixed in code (only official contacts from a page) and in the prompt.

## Next steps (agreed 2026-12-11)
1. **Hydrogen evals** when a day's quota is free (`make eval SUITE=classifier MODEL=gemini-4-hydrogen`,
   then the pipeline). If it misses an escalation or auto-sends unsafely, revert the chain order.
2. **Full dev pipeline at another hour** (every afternoon and evening run so far lost tickets to 503;
   a morning run is untried), to get all 80 tickets after ask-back and the new site trigger.
3. **More web tickets from real student questions**, not from pages I already saw, to measure how often
   the site helps. Rerun the dev and web pipeline evals: the answer prompt changed (password rule).
4. **More official documents (Option A):** still without an official source: Office 365, MATLAB and
   licensed software, two-factor login, phishing reports, scholarship and part-time pay dates, weekend
   shuttle, lost and found ([knowledge_gaps.md](knowledge_gaps.md)). Only text read from bilecik.edu.tr.
5. **Open question for the maintainer:** the free RPM/RPD of gemini-4-hydrogen at
   aistudio.google.com/rate-limit.

## Milestones

| Milestone | Status | What it delivered |
|---|---|---|
| Ticket classifier | Done | 7 categories, 4 priorities, escalation rules ([labels.md](labels.md)); structured output; dev set and a locked test set (ADR 0003); Wilson 95% intervals |
| Grounded answers | Done | 28 official documents (190 chunks, TR + EN); pgvector search; replies that cite their sections; evidence checked word for word in code; auto-send decided in plain code (ADR 0002, 0010, 0013) |
| Platform | Done | FastAPI app factory, typed settings, structured logs without student text, Docker, CI (lint, types, tests, frontend, build), CodeQL, Dependabot; layered package with an enforced import rule (ADR 0012) |
| Staff console | Done | Login, per-office queue, edit and send, reassign, demo mode (ADR 0006), first help on forwarded tickets (ADR 0008), Insights page, append-only ticket history (ADR 0017) |
| Student follow-up | Done | "Taleplerim" with a secret code (ADR 0009), feedback, the decision trace, "Send to a specialist" (ADR 0016) |
| Security | Done | Prompt-injection fence and 15 probes, 3 of them in a web page (ADR 0010, 0024), rate limits and a daily cap, CSRF, trusted client-IP header (ADR 0007), Argon2id logins with lockout |
| Live deployment | Done | Render + Neon (ADR 0005), deploy only after CI; hedged chain of free Gemini models with a 25 s limit (ADR 0018) |
| Evaluation platform | Partial | Done: one command (`make eval`), versioned results (commit, prompt, dataset and KB hashes). Next: eval workflow in CI, model comparison |
| Hybrid retrieval | Next | Postgres full-text search + pgvector with reciprocal rank fusion; hit@1 and MRR before/after |
| Larger evaluation set | Next | 200+ labelled dev tickets (LLM-drafted candidates, every label reviewed by the maintainer); model comparison incl. a local open model |
| Tracing | Next | OpenTelemetry spans per ticket (classify, embed, search, answer, which model answered), local Jaeger |
| Better advice | Next | "What you can do" steps that end with who to contact; needs a dev eval |
| Follow-up questions | Built (PR #28) | Ask the student for missing details once, in the same ticket (ADR 0023) |

## Known gaps
- **Free hosting sleeps** after 15 minutes; the first visitor waits ~30 s. GitHub's scheduled
  keep-awake job runs only every 4–7 hours; a free external monitor on `/api/health` fixes it.
- **One labeller:** every label is the maintainer's; no second-rater agreement score yet.
- **Synthetic data:** tickets are written from real BŞEÜ systems and common problems, not collected
  from real students.
- **Brand:** the official BŞEÜ logo is not used without the university's permission.
- **Release:** no v1.0 tag or demo video yet.

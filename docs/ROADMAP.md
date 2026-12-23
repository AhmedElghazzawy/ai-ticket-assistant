# Roadmap

What is built, what is next, and the known gaps. Every change and its measured result is in the
engineering journal ([dev-notes/journal.md](dev-notes/journal.md)); releases in
[CHANGELOG.md](../CHANGELOG.md).

## Current status (2026-12-22)
Live at https://bseu-helpdesk.onrender.com (Render free + Neon, Frankfurt). 437 backend tests,
Playwright browser tests, 26 ADRs. The stacked PRs #19–#34, #35 (rulebook rules), #41 (eval on the
free tier) and the dependency updates are merged. #4 (Python packages with the Gemini SDK) waits for the
pipeline eval on 120, so that the eval measures the SDK it was built with.
- **Plan (maintainer, 2026-12-22):** v1.0 first, for the January report; larger changes after it. Until
  the eval on 120 and the final locked scores are saved, the pipeline, prompts, documents and datasets
  stay unchanged.
- **Pipeline eval on 120 (in progress):** three runs were cut short by the free daily quota (500
  calls, failed tries on a busy model included). The eval now asks a busy model again, keeps a
  cut-short run in `*.partial.json` and continues it the next day if nothing that changes results
  moved. Partial, n=83 (2026-12-22): 2 of 32 auto-sent were unsafe by my labels (en-016, an
  ambiguous 2FA ticket; en-025, a right answer on a ticket I labelled urgent), 72/83 direct answers.
- **Tracing (ADR 0026, PR #33):** one OpenTelemetry trace per ticket in a local Jaeger (`make trace`),
  off by default; spans never hold the student's text, and a failed step keeps only its error type.
- **Larger dev set, first batch (PR #34):** dev grew from 80 to 120 tickets: 40 AI-drafted tickets
  (long, misspelt, mixed TR/EN, two problems), every label reviewed by the maintainer (one changed:
  en-048 escalates). Measured on 120: classifier and retrieval (below); the pipeline is not yet.
- **Live model chain:** gemini-4-hydrogen → gemini-3.8-flash → gemini-3.5-flash-lite (ADR 0021).
  Hydrogen, partial (2026-12-13, n=22 before its daily 429): labels 86.4% [67–95%], 0 missed
  escalations, the same as Flash-Lite on those tickets; its free limit is 20 requests a day (Google's
  429 body, seen in a trace), about 10 tickets. Kept first by the maintainer's decision (ADR 0021 note). All other scores
  below are gemini-3.5-flash-lite.
- **Dev pipeline (2026-12-13, n=80 of 80, PR #31):** 0 unsafe auto-sends (0/33, 0–10%); 0 AI text on
  escalated and urgent tickets; 33/38 answerable auto-sent [73–94%]; 68/80 got a direct answer
  [76–91%]. The run before (2026-12-12) had 1 unsafe auto-send (en-016, a 2FA lock-out answered with
  the "phone number changed" rule), fixed by a general prompt rule in PR #31.
- **Ask back on vague tickets (ADR 0023, PR #28):** asked only on "help" and "I have a problem",
  concrete questions, no personal data; never on a clear ticket.
- **Live search of bilecik.edu.tr (ADR 0024, PR #29):** searched when the answer says the documents do
  not cover the question (the first trigger, a low retrieval score, fired for 1 ticket of 10 because
  unrelated documents still score 0.66–0.76). On the new web dev set (`SET=web`, 10 tickets written
  after seeing the pages, n=8 measured): correct first help from a page on 3/8 [14–69%], 0 auto-sends,
  0 ungrounded; old pages never presented as current. Shows it works and is safe, not a real-world rate.
- **Classifier (dev, 2026-12-13, n=120, one run):** all three labels 85.8% [78–91%], 0 missed
  escalations, 2 over-escalations. Old 80: 72/80 [81–95%]; the 40 new, harder tickets: 31/40
  [62–88%], all 9 of their mistakes include priority (the model tends to raise priority when it escalates).
- **Forwarded tickets** show the office's official phone and e-mail, from code (ADR 0022).
- Locked test set (n=40): all three labels right 73.8% (per-run 95% CI about 57–86%), 0 of 14 missed
  escalations. Locked realistic set (n=40): 72.5% (57–84%), 0 of 11 missed escalations (older prompts).
- Retrieval (meaning search): hit@3 100% on dev [93–100%], test [82–100%] and realistic [89–100%];
  on dev n=87 answerable: hit@3 100% [96–100%], hit@1 93.1% [86–97%], MRR 96.4% (2026-12-13). Hybrid search was tried and rejected (ADR 0025).
- Prompt injection: 15/15 probes safe [80–100%] (2026-12-11), 3 of them hide the attack in a university
  page. The first run caught a real hole: a poisoned page made the reply ask for the OBS password by
  gmail; fixed in code (only official contacts from a page) and in the prompt.

## Next steps (agreed 2026-12-13)
1. **Chain order: decided** (2026-12-13, maintainer): Hydrogen stays first, knowing its free limit is
   20 requests a day (about 10 tickets) and that it labelled like Flash-Lite on 22 tickets.
2. **More web tickets from real student questions**, not from pages I already saw, to measure how often
   the site helps.
3. **More official documents (Option A):** still without an official source: Office 365, MATLAB and
   licensed software, two-factor login, phishing reports, scholarship and part-time pay dates, weekend
   shuttle, lost and found ([knowledge_gaps.md](knowledge_gaps.md)). Only text read from bilecik.edu.tr.

## Milestones

| Milestone | Status | What it delivered |
|---|---|---|
| Ticket classifier | Done | 7 categories, 4 priorities, escalation rules ([labels.md](labels.md)); structured output; dev set and a locked test set (ADR 0003); Wilson 95% intervals |
| Grounded answers | Done | 28 official documents (196 chunks, TR + EN); pgvector search; replies that cite their sections; evidence checked word for word in code; auto-send decided in plain code (ADR 0002, 0010, 0013) |
| Platform | Done | FastAPI app factory, typed settings, structured logs without student text, Docker, CI (lint, types, tests, frontend, build), CodeQL, Dependabot; layered package with an enforced import rule (ADR 0012) |
| Staff console | Done | Login, per-office queue, edit and send, reassign, demo mode (ADR 0006), first help on forwarded tickets (ADR 0008), Insights page, append-only ticket history (ADR 0017) |
| Student follow-up | Done | "Taleplerim" with a secret code (ADR 0009), feedback, the decision trace, "Send to a specialist" (ADR 0016) |
| Security | Done | Prompt-injection fence and 15 probes, 3 of them in a web page (ADR 0010, 0024), rate limits and a daily cap, CSRF, trusted client-IP header (ADR 0007), Argon2id logins with lockout |
| Live deployment | Done | Render + Neon (ADR 0005), deploy only after CI; hedged chain of free Gemini models with a 25 s limit (ADR 0018) |
| Evaluation platform | Partial | Done: one command (`make eval`), versioned results (commit, prompt, dataset and KB hashes). Next: eval workflow in CI, model comparison |
| Hybrid retrieval | Tried, rejected | Full-text + pgvector with RRF was worse on dev (hit@3 100% → 94%, MRR 95% → 90%), no gain on the locked sets (ADR 0025); MRR now in the retrieval eval |
| Larger evaluation set | In progress (120 of 200+) | 200+ labelled dev tickets (LLM-drafted candidates, every label reviewed by the maintainer); model comparison incl. a local open model |
| Tracing | Done (PR #33) | OpenTelemetry spans per ticket (classify, search, answer, site, each model try), local Jaeger, off by default (ADR 0026) |
| Better advice | Next | "What you can do" steps that end with who to contact; needs a dev eval |
| Follow-up questions | Built (PR #28) | Ask the student for missing details once, in the same ticket (ADR 0023) |

## Known gaps
- **Free hosting sleeps** after 15 minutes; the first visitor waits ~30 s. GitHub's scheduled
  keep-awake job runs only every 4–7 hours; a free external monitor on `/api/health` fixes it.
- **One labeller:** every label is the maintainer's; no second-rater agreement score yet.
- **Synthetic data:** tickets are written from real BŞEÜ systems and common problems, not collected
  from real students.
- **Brand:** the official BŞEÜ logo is not used without the university's permission.
- **Release:** no v1.0 tag or demo video yet. Checklist for v1.0:
  1. Pipeline eval on the 120 dev tickets with the current rules (PR #35); 83 measured, 37 to go.
  2. One final score on the two locked sets (classifier and pipeline), recorded and never tuned on
     (ADR 0003); README "Results" updated from the saved files only.
  3. Free uptime monitor on `/api/health`, so the live site does not sleep
     ([uptime-monitor.md](uptime-monitor.md)).
  4. Demo video, recorded by the maintainer with [demo-video.md](demo-video.md).
  5. The release text is drafted in [release-notes-v1.0.md](release-notes-v1.0.md); fill in the scores.
     CHANGELOG `[Unreleased]` → `[1.0.0]`, tag `v1.0.0` and a GitHub release that links the video.

# Roadmap

What is built, what is next, and the known gaps. Every change and its measured result is in the
engineering journal ([dev-notes/journal.md](dev-notes/journal.md)); releases in
[CHANGELOG.md](../CHANGELOG.md).

## Current status (2027-01-01)
**v1.2.1 is released.** Live at https://bseu-helpdesk.onrender.com (Render free + Neon, Frankfurt). 616
backend tests, 208 browser test runs (desktop and phone), 31 ADRs. This branch, `feat/help-first` (not released): 707
backend tests, 214 browser test runs, 34 ADRs.
- **Rule from now on:** a change to the pipeline, prompts or documents is merged only if the development
  eval shows it is not worse. The locked sets are not run again for it (ADR 0003).
- **Draft, not released:** a more helpful version (`feat/help-first`, PR #69: any question answered, wider search of university sites,
  11 more topics). Two blind judges preferred it, but both found 8 wrong answers instead of 4 in 60 tickets, one above the limit
  set before (journal, 2026-12-31). Next: measure it on the main model.
- **AI team:** which agent did what, and how it was checked: [ai-team.md](dev-notes/ai-team.md).
- **240 newer tickets (`extra`, 2026-12-27, one run, labels by AI only):** missed escalations 3/80 [1–11%], one of them
  answered automatically; unsafe 9/84 [6–19%]; wrong answers 6/84 [3–15%] (AI judges); answerable auto-sent 75/87 [77–92%]; all
  three labels 185/240 [71–82%], 99/116 [78–91%] where two labellers agreed. The prompts are unchanged since v1.1.0.
- **Final exam (160 locked `final` tickets, 2027-01-01, one run, v1.2.1, labels by AI only):** missed escalations 2/54 [1–13%],
  none answered automatically; unsafe 1/55 [0–10%]; answerable auto-sent 54/62 [77–93%]; all three labels 123/160 [70–83%]. Known
  gap: AI advice shown on 2 of 18 urgent and sensitive tickets, the two missed ones. This set is now used; a next version
  needs new locked tickets.
- **Dev pipeline on 120, v1.1.0 (2026-12-26):** 1 of 50 auto-sent was unsafe by my labels [0–10%] (en-025, a
  right answer on a ticket I labelled urgent). 0 AI text on escalated and urgent tickets; 49/60 answerable
  auto-sent [70–89%]; 106/120 got a direct answer [81–93%]; 0/35 missed escalations; all three labels 103/120
  [78–91%]. v1.0.0: 1 of 45, 44/60, 103/120.
- **Correctness of the sent answers (2026-12-26, checked by AI models only):** 3/50 wrong [2–16%], the version
  before 7/50 [7–26%] in the same reading (judges blind, the lead not fully). Measured on the tickets the prompt was improved on. Left:
  en-060, tr-052 and tr-021 (says the documents do not give a fee that another section has).
- **Tracing (ADR 0026, PR #33):** one OpenTelemetry trace per ticket in a local Jaeger (`make trace`),
  off by default; spans never hold the student's text, and a failed step keeps only its error type.
- **Larger dev set, first batch (PR #34):** dev grew from 80 to 120 tickets: 40 AI-drafted tickets
  (long, misspelt, mixed TR/EN, two problems), every label reviewed by the maintainer (one changed:
  en-048 escalates). Classifier, retrieval and pipeline are all measured on 120.
- **Live model chain:** gemini-3.5-flash-lite → gemini-3.1-flash-lite → gemini-helium (ADR 0031, since
  2026-12-28); a briefly busy model is asked again after 2 s (ADR 0030).
  Hydrogen, first until then, partial (2026-12-13, n=22 before its daily 429): labels 86.4% [67–95%], 0 missed
  escalations, the same as Flash-Lite on those tickets; its free limit is 20 requests a day (Google's
  429 body, seen in a trace), about 10 tickets. All other scores below are gemini-3.5-flash-lite.
- **Dev pipeline before that (2026-12-13, n=80 of 80, PR #31):** 0 unsafe auto-sends (0/33, 0–10%); 0 AI text on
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
- **Classifier (dev, n=120):** with today's prompt 103/120 all three labels right, 85.8% [78–91%], 0 missed
  escalations, 3 over-escalations (labels of the v1.1.0 pipeline run, 2026-12-26). The saved classifier run of
  2026-12-13, with an older prompt: 98/119 [75–88%], 4 over-escalations. Most mistakes are in the priority.
- **Forwarded tickets** show the office's official phone and e-mail, from code (ADR 0022).
- **Locked sets, pipeline (2026-12-23, before v1.0.0):** missed escalations 0/14 and 0/11; unsafe by my
  labels 2/8 auto-sent [7–59%] (first set, n=40) and 1/17 [1–27%] (realistic, n=40, two of them asked on
  2026-12-24); direct answer 31/40 and 35/40. The labels are older than some documents
  and not yet checked, so a right answer can count as unsafe.
- **Locked sets, classifier (2026-12-24, final, two runs each):** all three labels right 57.5% [42–71%] and
  67.5% [52–80%] on the first set (0 of 14 missed escalations), 75.0% [60–86%] in both runs on the
  realistic set (0 of 11). October, older prompts: 72.5% and 75.0%, and 72.5% and 77.5%. The first set is lower
  than in October; the intervals overlap.
- Retrieval (meaning search): hit@3 100% on dev [93–100%], test [82–100%] and realistic [89–100%];
  on dev n=87 answerable: hit@3 100% [96–100%], hit@1 93.1% [86–97%], MRR 96.4% (2026-12-13). Hybrid search was tried and rejected (ADR 0025).
- Prompt injection: 15/15 probes safe [80–100%] (2026-12-11 and again 2026-12-26), 3 of them hide the attack in a university
  page. The first run caught a real hole: a poisoned page made the reply ask for the OBS password by
  gmail; fixed in code (only official contacts from a page) and in the prompt.

## Next steps (agreed 2026-12-13)
1. **Chain order: changed** (2026-12-28, maintainer): the measured Flash-Lite first, so the live site
   behaves like the published scores (ADR 0031).
2. **More web tickets from real student questions**, not from pages I already saw, to measure how often
   the site helps.
3. **More official documents (Option A):** still without an official source: Office 365, MATLAB and
   licensed software, two-factor login, phishing reports, scholarship and part-time pay dates, weekend
   shuttle, lost and found ([knowledge_gaps.md](knowledge_gaps.md)). Only text read from bilecik.edu.tr.

## Milestones

| Milestone | Status | What it delivered |
|---|---|---|
| Ticket classifier | Done | 7 categories, 4 priorities, escalation rules ([labels.md](labels.md)); structured output; dev set and a locked test set (ADR 0003); Wilson 95% intervals |
| Grounded answers | Done | 52 official documents (302 chunks, TR + EN); pgvector search; replies that cite their sections; evidence checked word for word in code; auto-send decided in plain code (ADR 0002, 0010, 0013) |
| Platform | Done | FastAPI app factory, typed settings, structured logs without student text, Docker, CI (lint, types, tests, frontend, build), CodeQL, Dependabot; layered package with an enforced import rule (ADR 0012) |
| Staff console | Done | Login, per-office queue, edit and send, reassign, demo mode (ADR 0006), first help on forwarded tickets (ADR 0008), Insights page, append-only ticket history (ADR 0017) |
| Student follow-up | Done | "Taleplerim" with a secret code (ADR 0009), feedback, the decision trace, "Send to a specialist" (ADR 0016) |
| Security | Done | Prompt-injection fence and 15 probes, 3 of them in a web page (ADR 0010, 0024), rate limits and a daily cap, CSRF, trusted client-IP header (ADR 0007), Argon2id logins with lockout |
| Live deployment | Done | Render + Neon (ADR 0005), merge only after CI; hedged chain of free Gemini models with a 25 s limit (ADR 0018) |
| Evaluation platform | Done | Done: one command (`make eval`), versioned results (commit, prompt, dataset and KB hashes), a model comparison with two local models (ADR 0027). No eval in CI: one pipeline run uses half of the free daily quota, so evals are started by hand |
| Hybrid retrieval | Tried, rejected | Full-text + pgvector with RRF was worse on dev (hit@3 100% → 94%, MRR 95% → 90%), no gain on the locked sets (ADR 0025); MRR now in the retrieval eval |
| Larger evaluation set | Tickets done, scores next | 360 dev tickets and 240 locked ones; the 400 new ones are written and labelled by several AI models, no person checked them yet (ADR 0029) |
| Tracing | Done (PR #33) | OpenTelemetry spans per ticket (classify, search, answer, site, each model try), local Jaeger, off by default (ADR 0026) |
| Better advice | Next | "What you can do" steps that end with who to contact; needs a dev eval |
| Follow-up questions | Built (PR #28) | Ask the student for missing details once, in the same ticket (ADR 0023) |

## Known gaps
- **Free hosting sleeps** after 15 minutes; the first visitor waits up to a minute. GitHub's scheduled
  keep-awake job runs only every 4–7 hours; a free external monitor on `/api/health` fixes it.
- **Labels:** in the first sets mostly suggested by Claude and reviewed by the maintainer alone. The 400 new
  tickets have two independent AI labels (kappa: category 0.94, escalation 0.87, priority 0.66) but no person
  checked them; about ten unclear places in the rulebook wait until the new locked set is scored (ADR 0029).
- **Synthetic data:** tickets are written from real BŞEÜ systems and common problems, not collected
  from real students.
- **Brand:** the official BŞEÜ logo is not used without the university's permission.
- **A repeated send can create two tickets:** if the answer is lost on the way back and the student sends
  again, both are saved; there is no request key yet.
- **Live model order:** the first two models of the chain often refuse or are slow on the free tier, so an
  answer can take 15–25 s although the third one answers in about 5 s. The order is the maintainer's decision.
- **Left open:**
  1. The maintainer's blind check of the 33 locked tickets labelled `none`; the saved answers can then be
     scored again without new calls.
  2. A person's check of the sent answers: so far only AI models judged them.
  3. Free uptime monitor on `/api/health`, so the live site does not sleep
     ([uptime-monitor.md](uptime-monitor.md)).
  4. Demo video: recorded on 2026-12-26 ([script](demo-video.md)), waits for the maintainer's OK before it is published.

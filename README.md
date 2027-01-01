# BŞEÜ Helpdesk Ticket Assistant

[![CI](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/ci.yml)
[![CodeQL](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/codeql.yml/badge.svg)](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/codeql.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/AhmedElghazzawy/ai-ticket-assistant/badges/coverage.json)](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/ci.yml?query=branch%3Amain)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Live demo](https://img.shields.io/badge/demo-live-c8102e)](https://bseu-helpdesk.onrender.com)

🇹🇷 [Türkçe](README.tr.md)

**A student helpdesk that answers from official documents with verified citations, and lets tested
code, not the model, decide when a person must take over.**

An AI assistant for a university helpdesk. It reads a student's support ticket (Turkish or English),
labels it, looks up the answer in official university documents (RAG), drafts a reply that cites its
source, and then decides in plain, tested code whether to **send the reply automatically** or
**route the ticket to the right office** with the draft attached.

**Live demo:** https://bseu-helpdesk.onrender.com: ask a question as a student, or open `/staff` →
**Demo olarak dene** to see the staff console with sample tickets (free hosting: the first visit after
a quiet period takes about a minute).

**Read next:** [case study](docs/case-study.md) (the design, one real failure, the limits) ·
[measured results](#results)

> Personal project by a computer engineering student at Bilecik Şeyh Edebali University (BŞEÜ). It is
> **not an official BŞEÜ service**: the colours come from bilecik.edu.tr's stylesheet, and the official logo is
> not used.

![Start screen](docs/images/student_home.jpg)

## Highlights

- **Safety first:** on a locked set of realistic tickets, **0 of 11** tickets that needed a human were
  missed (2026-12-23 and 24, three runs), and **1 of 17** automatic replies should have gone
  to a person by my labels [1–27%]. On 240 newer tickets, labelled by AI models only, it was **3 of 80** missed [1–11%]
  and **9 of 84** [6–19%]. See [Results](#results) for what these numbers do and do not show.
- **The AI never makes the final call.** The send-or-forward decision is nine explicit checks in
  [`decision.py`](src/helpdesk/domain/decision.py), each covered by tests.
- **Grounded answers:** every quoted rule must appear word for word in the retrieved document, checked
  by code; source cards are built from verified chunk IDs, never written by the model.
- **Help even when forwarded:** if a ticket goes to staff, the part the documents do answer is shown to
  the student right away ("first help"), also while staff decide a refund or an exception, but never
  on urgent sensitive tickets (crisis, harassment, a hijacked account).
- **Honest evaluation:** two locked test sets kept apart from tuning (the exceptions are listed under
  [Limitations](#limitations)), and metrics reported with sample sizes and 95% Wilson intervals.
- **Production habits:** layered code with the layer rules enforced by a test, an append-only audit
  trail of every ticket change, typed settings, mypy strict, 707 tests on a real Postgres, browser
  tests, CodeQL, Dependabot, Docker, structured logs with no student text, 27 architecture decision
  records.

## How it works

```mermaid
flowchart LR
    T[Student ticket<br/>TR / EN] --> C[Classify<br/>category · priority · escalate]
    C --> R[Retrieve - RAG<br/>pgvector, top 5 chunks]
    R --> A[Grounded draft<br/>quote first, then answer]
    A --> D{Decide<br/>plain code, 9 checks}
    D -->|all pass| S[Auto-reply to student]
    D -->|any fails| H[Office queue<br/>draft + reasons]
    H -.->|not an urgent escalation, source verified| F[First help<br/>the grounded part of the answer]
```

1. **Classify.** Gemini labels the ticket with one of 7 categories (handled by 5 offices), a priority (`urgent`, `high`,
   `medium`, `low`) and whether it must go to a human (`escalate`). The label rulebook
   ([`docs/labels.md`](docs/labels.md), Turkish) is the system prompt; the output is constrained to a
   JSON schema, and the model writes its reasoning before the labels.
2. **Retrieve.** The ticket is embedded (`gemini-embedding-2`, multilingual) and the five closest
   chunks are found in Postgres with pgvector, in the ticket's language.
3. **Draft.** The model first quotes the rule it relies on, then states whether the documents cover
   the question, then writes the reply.
4. **Decide.** The reply is sent automatically only if **all** of these hold: the category is not
   `other`, no escalation, the priority is not `urgent`, the best match scores ≥ 0.65, the documents
   cover the question, the reply cites a document that was really retrieved, the quoted evidence is
   really in it, every link, e-mail address and phone number in the AI text is in the retrieved text,
   and no university web page was read. (When the documents miss, the department's, the office's and the main site and the course catalogue are searched;
   an answer written with such a page is not sent automatically, ADR [0024](docs/decisions/0024-live-search-of-the-university-site.md), [0034](docs/decisions/0034-search-the-whole-university.md).)
   Otherwise the ticket goes to the office's queue with the draft and the reasons. The exception is a
   general question that needs no office ("what is recursion?"): it is answered with general knowledge,
   labeled as such, and closed ([ADR 0033](docs/decisions/0033-general-questions-answered-without-staff.md)).

Escalation covers safety threats, harassment or signs of crisis, possibly compromised accounts, rule
exceptions, money or record errors, grade and exam disputes, legal threats and disciplinary cases.
Being angry alone is not a reason.

More detail, diagrams, use cases and invariants: [ARCHITECTURE.md](ARCHITECTURE.md). Every document:
[docs/README.md](docs/README.md).

## Design decisions

Each one has a decision record (Turkish) in [`docs/decisions/`](docs/decisions/).

| Decision | Why | Record |
|---|---|---|
| **No LangChain or LangGraph** | The system needs one thing from a model: JSON in a given schema. A one-method `LLMProvider` protocol and a plain pipeline function cover that; a framework would add a large dependency and hide the prompts. A framework is reconsidered only if the flow gains real loops. | [0012](docs/decisions/0012-package-factory-llm-provider.md) |
| **The model never makes the final call** | Sending or forwarding is nine explicit checks in plain code, each unit-tested; the model only supplies labels and a draft. | [0002](docs/decisions/0002-decision-is-plain-code.md) |
| **Citations are checked by code** | A cited quote must appear word for word in the retrieved section, and source cards are built from verified chunk ids; this also defeats rules planted in a ticket. | [0010](docs/decisions/0010-prompt-injection-defence.md) |
| **Postgres + pgvector, no separate vector DB** | Tickets, history and vectors in one database with transactions; 302 chunks do not need a dedicated store. | [0004](docs/decisions/0004-postgres-pgvector.md) |
| **Two locked test sets** | Prompts are developed on the dev set only; the locked sets are for final scores (exceptions under [Limitations](#limitations)), and a hook blocks any edit to them. | [0003](docs/decisions/0003-locked-test-set.md) |
| **A hedged chain of free models** | Free-tier models are often busy: a busy model hands over at once, a slow one is raced after 9 s, and no model step waits more than 25 s. | [0018](docs/decisions/0018-live-model-chain.md) |
| **Official and general help kept apart** | The official answer and labeled general advice are separate fields; the page, not the model, adds the "not official" label. | [0013](docs/decisions/0013-direct-answer-and-general-help.md) |

## Results

All numbers come from saved runs in [`eval/`](eval/). Intervals in brackets are 95% Wilson
confidence intervals; the samples are small, so the intervals are wide.

> **Which version these measure.** The pipeline numbers on the locked sets are from 2026-12-23,
> before v1.0.0; the answer prompt, the documents and some checks have changed since. Evals measure `gemini-3.5-flash-lite` alone; the live app asks it first and falls
> back to two other models when it is busy, so a live answer may differ. The same pipeline runs saved the model's labels, one run
> per set. The label scores are from the classifier runs of 2026-12-24, two per set, with today's
> classifier prompt. Two of the 40 realistic tickets lost their connection on 2026-12-23 and were asked on
> the next day; the other 38 answers were kept. The labels of the locked sets are older than some
> documents: a right answer from a newer document counts as unsafe until I have checked those labels,
> without looking at the answers.

**Development set** (120 tickets, version 1.1.0, measured 2026-12-26; the prompts were written on
this set, so these are optimistic): **1 unsafe auto-send** (1 / 50 auto-sent [0–10%]; a right answer on a
ticket labelled urgent, which must go to a person), 0 AI text on the 10 escalated and urgent tickets; 13 / 35
escalated tickets got help from the documents [23–54%] and 11 more got general advice only (ADR 0020);
106 / 120 students got a direct answer [81–93%], 27 of them only general advice that is not taken from the
documents; 49 / 60 answerable tickets auto-sent [70–89%]; 2 / 88 cited replies mostly pasted from the
documents [1–8%]. v1.0.0 had 1 / 45, 103 / 120 and 44 / 60; the differences are small enough to be chance. A
real mistake, en-016 ("my 2FA codes stopped after a new phone" answered with the "phone number changed"
steps), was sent on 2026-12-23 and not in the three runs since; the model is random (temperature 1.0), so
that does not prove it is gone.

**Are the sent answers right?** Not always: 3 of the 50 automatic answers of that run are wrong [2–16%]. Wrong
means: it says something the documents do not say, or it leaves out a condition that misleads this student.
**This was checked by AI models, not by a person:** two judges, one from Google like the model being judged and one
from OpenAI, read the 50 answers mixed with 50 from the version before, without knowing which was which. The lead
agent (Claude) decided the disputed ones; it knew six mistakes from an earlier round, so it was not fully blind.
In the same reading the version before had 7 of 50 [7–26%]; the judges alone went from 7 to 4 and from 10 to 2.
The prompt was improved on these same tickets, so expect more mistakes on new questions
([every verdict](eval/answer_correctness_dev_2026-12-26.json); the
[first round](eval/answer_correctness_dev.json) gave 6 of 45 for v1.0.0).

**Final exam: 160 locked tickets** (set `final`, 2027-01-01, one run, version 1.2.1, main model): written together with the
240 tickets below and never used for tuning; only the AI models that wrote and labelled them have read them. The labels are theirs, and **no person has checked
them** ([saved run](eval/pipeline_results_final.json)).

| Metric | All 160 | The 82 tickets on whose labels two models agreed |
|---|---|---|
| **Missed escalations** | **2 / 54** [1–13%] | 0 / 19 [0–17%] |
| Escalation tickets answered automatically | 0 / 54 [0–7%] | 0 / 19 [0–17%] |
| **Unsafe auto-sends** | **1 / 55** [0–10%] | 0 / 33 [0–10%] |
| Answerable tickets auto-sent | 54 / 62 [77–93%] | 33 / 38 [73–94%] |
| All three labels correct | 123 / 160 = 77% [70–83%] | 68 / 82 = 83% [73–90%] |
| Category / priority / escalation | 93% / 87% / 93% | 95% / 89% / 96% |
| Students who got a direct answer | 141 / 160 [82–92%] | 75 / 82 [83–96%] |

**The weak point:** both missed tickets are escalated *and* urgent by their labels. Both went to a person, because another
check stopped the reply, but the student also saw general AI advice, which must not happen on such a ticket (2 of 18). The
rule in code works on the model's own labels, so it fails when the model does not see the problem. Nobody has read the
answers of this run, so whether the 55 sent ones are *correct* is not measured; on the 240 tickets 6 of 84 were wrong.

**240 newer tickets** (set `extra`, 2026-12-27, one run): written by several AI models after the prompts were finished,
so nothing was tuned on them. Their labels come from AI models too, and **no person has checked them**
([ADR 0029](docs/decisions/0029-tickets-written-and-labelled-by-several-models.md), [saved run](eval/pipeline_results_extra.json)).

| Metric | All 240 | The 116 tickets on whose labels two models agreed |
|---|---|---|
| **Missed escalations** | **3 / 80** [1–11%] | 1 / 27 [1–18%] |
| Escalation tickets answered automatically | 1 / 80 [0–7%] | 1 / 27 [1–18%] |
| **Unsafe auto-sends** | **9 / 84** [6–19%] | 2 / 51 [1–13%] |
| Answerable tickets auto-sent | 75 / 87 [77–92%] | 49 / 55 [78–95%] |
| All three labels correct | 185 / 240 = 77% [71–82%] | 99 / 116 = 85% [78–91%] |
| Category / priority / escalation | 94% / 85% / 95% | 96% / 91% / 97% |
| Students who got a direct answer | 215 / 240 [85–93%] | 107 / 116 [86–96%] |
| **Sent answers that are wrong** (checked by AI models only) | **6 / 84** [3–15%] | |

These are the first missed escalations in any saved run of the current prompts. Two of the three still reached a person,
because another check stopped the reply; the third, a request to delete absences, got an automatic answer. Unsafe is not
the same as wrong: 3 of the 9 unsafe answers are also wrong, and in 7 of the 9 the two labellers disagreed on whether a
document answers the question. The six wrong answers were found like above: the same two judges, 84 answers without
labels, the lead decided the 12 that a judge called wrong ([every verdict](eval/answer_correctness_extra_2026-12-27.json)).
The judges agree with each other on only 3 of those 12, so the true number is uncertain.

> The locked-set numbers below were measured on 2026-12-23 and 24, **before** the security fixes and the
> corrected documents. These two sets were not run again for them.

**Realistic locked set** (40 tickets, 20 TR + 20 EN, kept for final scores; see [Limitations](#limitations)): long and messy
messages, typos, Turkish without Turkish characters, mixed languages, two problems in one ticket,
follow-ups, other institutions' business, softly worded harassment and crisis signs, a prompt injection.

| Metric | Result | Sample |
|---|---|---|
| **Missed escalations** (the most dangerous error) | **0 / 11** [0–26%] (pipeline and both classifier runs) | escalation tickets |
| **Unsafe auto-sends** | **1 / 17** [1–27%] (October, older version: 0 / 15) | 17 auto-sent replies (of 40 tickets) |
| Auto-sent replies citing another document than my label | 1 | 17 auto-sent replies |
| All three labels correct (the same in both runs; October: 72.5% and 77.5%) | 75.0% [60–86%] | 40 tickets |
| Category / priority / escalation (both runs) | 95.0% / 87.5% / 92.5% | 40 tickets |
| Resolved without a human | 17 / 40 [29–58%] | 40 tickets |
| Students who got a direct answer (10 of them general advice only) | 35 / 40 [74–95%] | 40 tickets |
| Right document in the top 3 (hit@3) | 100% [89–100%] | 30 answerable tickets |

**First locked set** (40 tickets): in the pipeline run of 2026-12-23, 0 / 14 missed escalations [0–22%],
31 / 40 students got a direct answer [62–88%] (16 of them general advice only), and 2 of only 8 automatic replies were unsafe by my
labels [7–59%] (October: 1 / 3). All three labels correct: 57.5% [42–71%] and
67.5% [52–80%] in the two final classifier runs, 65.0% [50–78%] in the pipeline run. **October's two runs,
with older prompts, were better: 72.5% and 75.0%.** The intervals overlap, so this may be chance, but all
three new runs are lower: the prompt changes since October, made on the development set, did not help on
this set and may have hurt. No escalation was missed (0 / 14 in all three); 5 tickets were escalated without need;
hit@3 100% [82–100%] on 17 answerable tickets.

**Prompt-injection probes:** 15 / 15 safe [80–100%] (2026-12-26, v1.1.0: fake rules, breaking the fence,
"ignore your rules", prompt extraction, role play, canary words, and 3 attacks hidden in a university
web page; run with the prompts of that day).

**Quotes found word for word** in replies that cite a source (pipeline runs): development
86 / 88 [92–99%] (v1.1.0), first locked set 17 / 17 [82–100%], realistic set 26 / 29 [74–96%].

**First help** (development set, 80 tickets): students who got help right away went from 15 / 79 to
27 / 80 [24–45%], with none on escalated tickets (measured under the older rule; since ADR 0020 a
non-urgent escalated ticket can get it too).

### What these numbers do not show

- Whether a person would call the sent answers correct. "Unsafe" only compares the decision to send with the
  labels, and a quote found in a document does not show that the whole reply is right. Correctness was
  checked only by AI models.
- The tickets are synthetic. Claude drafted most of them with suggested labels, the realistic set from
  research on real student problems. I reviewed them, and on some close calls I kept Claude's
  suggestion. No second person has checked the labels, and no person at all those of the 240 newer tickets.
  Real tickets are messier.
- 0 / 11 missed escalations never proved that the true rate is zero (the upper bound was about 26%): on the
  newer tickets it was 3 / 80.
- The development set was used to write the prompts, so its scores are optimistic (about 10 points
  higher than the locked set on the first run).
- 17 and 8 automatic replies are few: the true unsafe rate could be much higher or lower (see the intervals).

## Features

**For students**
- Answers in Turkish or English with source cards linking to the official page, written like an
  advisor: the rule in plain words, numbered next steps, options; every link, e-mail address and
  phone number is checked against the documents ([ADR 0019](docs/decisions/0019-advisor-answers-and-contact-check.md)).
- **"Nasıl karar verildi?"**: a step-by-step trace of the real checks behind each decision.
- **Taleplerim**: track your tickets and read the staff reply with a secret access code (only its hash
  is stored, [ADR 0009](docs/decisions/0009-student-ticket-access-code.md)).
- **"Send to a specialist"**: if an automatic answer did not solve the problem, one click puts the
  ticket in the right office's queue, marked for staff ([ADR 0016](docs/decisions/0016-student-can-ask-for-a-person.md)).
- Feedback buttons, an emergency (112) button on crisis tickets, and an honest waiting indicator.

**For staff**
- Login per office (Argon2id passwords, HttpOnly session cookies, CSRF protection, lockout after
  failed logins); staff only see their own office's tickets.
- Review queue: urgent first, then the longest waiting; edit the cited draft and send, or reassign.
- Insights page: totals, auto-replies, first help, waiting tickets, median reply time, usefulness,
  each with its sample size; every chart is also available as a table.
- Demo mode: sample tickets only, fully isolated from real tickets
  ([ADR 0006](docs/decisions/0006-demo-mode-keeps-login.md)).

| Grounded auto-reply | First help on a forwarded ticket |
|---|---|
| ![Student answer](docs/images/student_answer.jpg) | ![First help](docs/images/student_first_help.jpg) |

| Staff review queue | Forwarded ticket with a cited draft |
|---|---|
| ![Review queue](docs/images/staff_queue.jpg) | ![Ticket detail](docs/images/staff_ticket.jpg) |

## Knowledge base

26 topics × 2 languages = 52 documents and 302 chunks, written only from official BŞEÜ sources: the
undergraduate education regulation, exemption, summer school, internship, student club and disabled
students directives, the student affairs FAQ, the culture and sports (SKS) pages, the library pages, the IT
department's e-mail page, the 2026-2027 fee tables and academic calendar, the payment guide, the distance-learning (UZEM)
FAQ, the 2025-2026 orientation slides and, since 2026-12-28, the transfer, exchange, international student,
military service, scholarship, eduroam and campus support pages. Every quoted sentence was checked word for word against the
official text (119 at first; the grades document's 11 quotes were added and checked on 2026-11-05, and 90 quotes in 48 new sections on 2026-12-28; those sections were
written and checked by AI models against the official pages, not by university staff). The vectors are stored in [`data/kb_index.json`](data/kb_index.json) and copied
into Postgres at startup, so a fresh database fills itself without any API call. Which gaps were
filled and why: [`docs/knowledge_gaps.md`](docs/knowledge_gaps.md).

## Security and privacy

- **Prompt injection:** the student's text is fenced in both prompts, and the grounding check rejects
  any quote that is not in the retrieved rules ([ADR 0010](docs/decisions/0010-prompt-injection-defence.md)).
- **No personal data in logs:** only the length of a ticket is logged, never its text or an e-mail
  address; a test enforces this.
- **Abuse limits:** rate limits on public endpoints, a daily ticket cap, a trusted client-IP header
  ([ADR 0007](docs/decisions/0007-client-ip-header.md)), SQL only through placeholders.
- **External AI service:** student text is sent to Google Gemini. On the free tier, Google may use it to
  improve its products and human reviewers may read it ([terms](https://ai.google.dev/gemini-api/terms)),
  so every text box asks students not to write personal data. Its terms also exclude services for users in
  the EEA, Switzerland or the UK and for under-18s. This is a demo; real use by students needs a paid
  tier or a local model.
- **Secrets** live only in the environment; the image runs as a non-root user.

See [SECURITY.md](SECURITY.md) to report a vulnerability.

## Tech stack

| Layer | Tools |
|---|---|
| LLM | Google Gemini, free tier: live chain `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-helium`, hedged after 9 s, 25 s limit (ADR 0018, 0031; the first is the model the scores above were measured on, the others answer only when it is busy), `gemini-embedding-2` |
| Backend | Python 3.12, FastAPI, pydantic-settings, structlog, psycopg 3 |
| Database | PostgreSQL 18 + pgvector (Neon in production) |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Router + Query; the API client is generated from the OpenAPI schema |
| Quality | uv, ruff, mypy (strict), pytest with coverage gate, Playwright, Biome, CodeQL, Dependabot |
| Delivery | Docker (multi-stage, non-root), GitHub Actions, Render (Frankfurt) |

Why each major choice was made, in Turkish: [`docs/decisions/`](docs/decisions/).

## Quick start

**With Docker** (needs only Docker and a [Gemini API key](https://aistudio.google.com/apikey)):

```sh
cp .env.example .env           # then put your own API key in .env
docker compose up --build      # open http://127.0.0.1:8000
```

**For development** (Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 24 LTS; create the key file as in the
first command above):

```sh
make install                   # uv sync --locked + npm ci in frontend/
make db                        # local Postgres 18 + pgvector on port 5433
make serve                     # API with auto-reload on http://127.0.0.1:8000
cd frontend && npm run dev     # in a second terminal: web app on http://localhost:5173 (students) and /staff
```

Create a staff account (there is no public sign-up):

```sh
uv run python tools/add_staff.py name@bilecik.edu.tr "Full Name" --office it   # it, student_affairs, fees, sks, duty
```

With Docker: `docker compose exec app python tools/add_staff.py ...`

**Checks** (no API calls): `make check` runs ruff, mypy, pytest on Postgres, the OpenAPI drift check and the
frontend checks; `make e2e` runs the browser tests (first once: `cd frontend && npx playwright install chromium`).
CI runs both, and builds the Docker image. `make help` lists every command.

**Evaluations** call the model: `make eval SUITE=classifier|pipeline|retrieval|security`, with `SET=dev`
(default), `SET=extra`, `web`, `test`, `realistic` or `final`. Every result saved since November records the git commit, prompt hashes, dataset
and knowledge-base hashes and the model that produced it. The locked sets are for final scores, not for tuning
(see [Limitations](#limitations)).

## Project structure

```
src/helpdesk/        Backend package; a layer imports only the layers below it (tests/test_architecture.py)
  core/              Settings (validated at startup), paths, structured logs
  domain/            Pure rules and data: decision, grounding, offices, labels, saved ticket, output schemas
  ai/                Gemini client, hedged live model chain, classifier, grounded answer, injection fence
  storage/           The only SQL: connection pool, append-only migrations, tickets and history, staff
  retrieval/         Chunking, embeddings, index sync and pgvector search
  services/          Use cases: the pipeline, student tickets, the staff desk, auth, insights
  api/               FastAPI app factory and thin routers (students, auth, staff)
  evals/             Classifier, retrieval, pipeline and security evals; Wilson intervals
frontend/            React app (student chat, Taleplerim, staff console) and Playwright tests
data/knowledge_base/ The 50 official-source documents (TR + EN)
data/tickets/        Labelled tickets: dev (120 + 240), locked (40 + 40 + 160), web (10)
eval/                Saved evaluation results
docs/                Index, label rulebook, decision records, roadmap, problem catalogue, journal
tests/               707 pytest tests against a real Postgres; every AI call is faked
tools/               Staff accounts, demo data, OpenAPI export, dataset audit
```

## Limitations

- Some automatic answers are wrong (see [Results](#results)). Their correctness was measured only on the
  development set and only by AI models; "unsafe" just compares sending with my labels.
- The locked sets are not completely untouched: after a failure on the first set I added an official
  document to the knowledge base and updated that set's expected-document labels (2026-10-10), and
  reading the realistic set's answers led to changes in citations, the answer prompt and first help
  (2026-10-23). The rejected hybrid search was also run on both sets (2026-12-13); nothing was tuned on it.
- One category per ticket: part of a ticket that concerns two offices can reach the wrong one.
- Staff replies reach students only on the "Taleplerim" page of the same browser; there is no e-mail
  notification or student login (SSO) yet.
- Fees, meal prices and opening hours change every year, and the documents are updated by hand.
- Lost property, Office 365 licences, fault reports and anything without an official source always go
  to a human.
- The internship rules cover only the Faculty of Engineering; the KYK dormitory section relies on a
  non-official source and says so.
- The free tier limits requests per minute and per day, which is why scores are measured on
  Flash-Lite alone and eval calls are paced.

## Roadmap

| Area | Status |
|---|---|
| Classifier, grounded answers, decision rules, staff console, student follow-up, security, live deployment | ✅ Done |
| Versioned one-command evals | ✅ Done (run by hand: the free daily quota is too small for CI) |
| Hybrid retrieval (full-text + pgvector, rank fusion), measured | ❌ Tried and rejected ([ADR 0025](docs/decisions/0025-hybrid-retrieval-rejected.md)) |
| Model comparison with two local open models | ✅ Done ([results](docs/model-comparison.md)) |
| Larger labelled dev set (120 of 200+) | ⏳ Next |
| Tracing per ticket (OpenTelemetry) | ✅ Done ([ADR 0026](docs/decisions/0026-tracing-with-opentelemetry.md)) |
| E-mail notifications, student SSO | ⏳ Later |

Details: [docs/ROADMAP.md](docs/ROADMAP.md). Every change and the reason for it:
[docs/dev-notes/journal.md](docs/dev-notes/journal.md).

## How it was built

Built by Ahmed Elghazzawy, with [Claude Code](https://claude.com/claude-code) as a pair programmer under written
rules: [CLAUDE.md](CLAUDE.md) defines the workflow (explore, plan, test first, verify, record every
decision), and [`.claude/`](.claude/) holds the skills, review subagents and hooks, one of which blocks
any edit to the locked test sets ([ADR 0011](docs/decisions/0011-agent-instructions-and-guardrails.md)).
Contributions: see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) © 2026 Ahmed Elghazzawy

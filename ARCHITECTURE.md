# Architecture

How the BŞEÜ helpdesk assistant is built and why. Written for engineers, reviewers and coding agents.
The product overview is in [README.md](README.md) (Turkish: [README.tr.md](README.tr.md)); the
reasons behind each major choice are in [docs/decisions/](docs/decisions/) (ADRs, in Turkish).

Describes `main` as of 2026-12-30: database schema version 7, 34 ADRs.

**Contents:** 1 [Goals](#1-goals-and-constraints) · 2 [Context](#2-system-context) ·
3 [Containers](#3-containers-and-deployment) · 4 [Layers](#4-code-layers) ·
5 [Use cases](#5-use-cases) · 6 [Flows](#6-key-flows) · 7 [Decision](#7-the-decision-is-code-not-ai) ·
8 [Lifecycle](#8-ticket-lifecycle) · 9 [Data](#9-data-model) · 10 [Security](#10-security-and-privacy) ·
11 [Quality](#11-quality-system) · 12 [Invariants](#12-invariants) · 13 [Limits](#13-known-limits-and-the-way-to-production)

## 1. Goals and constraints

| Goal | What it means here |
|---|---|
| **Safe answers** | Nothing is sent as the answer unless deterministic code has checked it. A forwarded ticket may still show labelled help. A ticket labelled escalate or urgent always goes to a person. |
| **Honest measurement** | Every metric has its sample size and a 95% interval; two locked test sets are kept for final scores (exceptions: README, Limitations). |
| **Privacy (KVKK)** | Student text never reaches logs or traces; session tokens and access codes are stored only as hashes. |
| **Explainable** | One maintainer must be able to explain every line; complexity must pay for itself. |

Constraints: free tiers (Render web service, Neon Postgres, Gemini API rate limits), a single
container, Turkish and English everywhere a student reads.

## 2. System context

```mermaid
flowchart LR
    student([Student<br/>TR or EN, no account])
    staff([Office staff and admins<br/>5 BŞEÜ offices])
    system[BŞEÜ Helpdesk Assistant]
    gemini[(Google Gemini API<br/>classify, answer, embed)]
    docs[/Official BŞEÜ documents<br/>28 files, curated by hand/]
    site[(bilecik.edu.tr<br/>office pages)]
    student -- "asks, follows tickets, asks for a person" --> system
    staff -- "logs in, reviews queue, replies, reassigns" --> system
    system -- "structured LLM calls" --> gemini
    docs -- "chunked and embedded ahead of time" --> system
    system -- "title search when the documents miss" --> site
```

## 3. Containers and deployment

```mermaid
flowchart LR
    subgraph browser [Browser]
        spa[React 19 SPA<br/>student chat · Taleplerim · staff console]
    end
    subgraph render [Render, Frankfurt: one Docker container]
        api[FastAPI app<br/>JSON API + serves the built SPA]
    end
    neon[(Neon Postgres 18 + pgvector<br/>tickets · ticket_events · staff · sessions · kb_chunks)]
    gemini[(Gemini API)]
    spa -- "HTTPS, typed client generated from OpenAPI" --> api
    api -- "psycopg 3 pool, TLS" --> neon
    api -- "google-genai, hedged model chain" --> gemini
    api -- "httpx, only when the documents miss" --> site[(bilecik.edu.tr)]
```

One deployable unit on purpose: one maintainer gains nothing from separate services, and the free
tier runs one container (ADR 0004, 0005). Locally `docker compose up` runs the same image next to a
Postgres container, and `make trace` adds a local Jaeger for traces. A pull request is
merged only after CI passed; Render then deploys `main`. The SPA's API client is generated from the backend's OpenAPI schema, and CI fails if the two
drift.

## 4. Code layers

The backend is the installable package `src/helpdesk/`. A layer imports only layers below it, and
[`tests/test_architecture.py`](tests/test_architecture.py) parses every import and fails CI otherwise.

```mermaid
flowchart BT
    core[core<br/>settings · paths · logs]
    domain[domain<br/>pure rules and data]
    ai[ai<br/>Gemini steps]
    storage[storage<br/>all SQL]
    retrieval[retrieval<br/>embeddings + pgvector search]
    services[services<br/>use cases]
    api[api<br/>thin HTTP]
    evals[evals<br/>real-model evaluations]
    domain --> core
    ai --> domain
    storage --> domain
    retrieval --> ai
    retrieval --> storage
    services --> retrieval
    api --> services
    evals --> services
```

| Layer | Modules | Rule |
|---|---|---|
| `core` | `settings.py` (the only environment reads, validated at startup), `paths.py`, `logs.py`, `tracing.py` | no helpdesk imports |
| `domain` | `decision.py` (auto-send rules), `grounding.py` (quote check), `facts.py` (contact check), `offices.py` (routing, official contacts), `tickets.py` (labels, datasets), `outputs.py` (LLM output schemas), `records.py` (saved ticket, history event), `knowledge.py` (`Chunk`), `staff.py` | rules and data: no model, no network, no database; only `tickets.py` reads files (the datasets) |
| `ai` | `provider.py` (`LLMProvider` protocol), `gemini.py`, `resilience.py` (live model chain), `classifier.py`, `answer.py`, `fence.py` | the two model steps use only `LLMProvider` |
| `storage` | `db.py` (pool, append-only migrations), `tickets.py`, `staff.py` | SQL for tickets, staff and the schema |
| `retrieval` | `knowledge_base.py`, `embeddings.py`, `search.py` (holds the `kb_chunks` SQL), `site.py` (university site search), `directory.py` (unit sites and courses by name) | index sync, nearest-neighbour search, page reading |
| `services` | `pipeline.py`, `student_tickets.py`, `staff_desk.py`, `auth.py`, `insights.py`, `errors.py` | the use cases; raise `NotFound` / `Conflict` / `AssistantUnavailable`, never HTTP errors |
| `api` | `app.py` (factory, maps service errors to 404/409/503), `deps.py`, `security.py`, `routers/` | input shapes, rate limits, one call into a use case |
| `evals` | `classifier.py`, `retrieval.py`, `pipeline.py`, `security.py`, `copying.py`, `stats.py`, `report.py` | real model calls, versioned results in `eval/` |

`api/app.py` and `api/deps.py` are the **composition root**: they build the real Gemini client, the
site search and the connection pool (with the search index) and hand them in. Everything else receives its collaborators as
arguments, so each test builds its own app with a fake pipeline and its own database schema.

## 5. Use cases

| Actor | Use case | Service function | Endpoint |
|---|---|---|---|
| Student | Ask a question | `student_tickets.submit_ticket` | `POST /api/tickets` |
| Student | Answer the follow-up question, once | `student_tickets.add_details` | `POST /api/tickets/{id}/details` |
| Student | Follow a ticket (Taleplerim) | `student_tickets.lookup` | `POST /api/tickets/lookup` |
| Student | Ask for a person after an automatic answer | `student_tickets.ask_for_a_person` | `POST /api/tickets/{id}/human` |
| Student | Rate an answer | `student_tickets.give_feedback` | `POST /api/tickets/{id}/feedback` |
| Staff | Log in / out, try the demo | `auth.authenticate`, `auth.create_session`, `staff_desk.start_demo` | `/api/auth/*` |
| Staff | Work the office queue | `staff_desk.queue` | `GET /api/staff/tickets` |
| Staff | Read a ticket and its history | `staff_desk.visible_ticket`, `staff_desk.history` | `GET /api/staff/tickets/{id}[/history]` |
| Staff | Reply and close | `staff_desk.reply` | `POST /api/staff/tickets/{id}/reply` |
| Staff | Move to another office | `staff_desk.reassign` | `PATCH /api/staff/tickets/{id}` |
| Staff | See statistics | `staff_desk.insights` | `GET /api/staff/insights` |
| Admin | Everything staff do, for every office | same functions; `office_scope` is `None` | same |
| Maintainer | Add a staff account | `auth.create_staff` | `tools/add_staff.py` (no public sign-up) |

Students have no account: each ticket gets a random 128-bit code, shown once, and only its hash is
stored (ADR 0009). Staff see only their office's tickets; a ticket from another office answers 404,
exactly like a missing one (`staff_desk.visible_ticket`).

## 6. Key flows

### Submit a ticket

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant R as routers/tickets.py
    participant U as services/student_tickets
    participant P as services/pipeline
    participant C as ai/classifier
    participant S as retrieval (search, site)
    participant W as ai/answer
    participant D as domain/decision
    participant DB as storage (Postgres)
    B->>R: POST /api/tickets {text, language}
    R->>R: validate, daily cap, per-visitor rate limit
    R->>U: submit_ticket(text, language)
    U->>P: process_ticket
    par in a worker thread
        P->>C: classify (ticket fenced as data)
    and on the request thread
        P->>S: embed + top 5 chunks (pgvector)
        P->>W: grounded answer: evidence, covered, general_question, reply, sources, general_help, follow_up
    end
    opt the documents do not cover the question
        P->>S: search the office's site, read up to 2 pages
        P->>W: answer again, with the pages
    end
    P->>D: decide(labels, top score, answer, retrieved texts)
    D-->>P: auto_send + reason codes
    U->>DB: one statement: insert ticket + "created" event
    U-->>B: what the student may see + access code (once)
```

The classifier does not need the answer and the answer does not need the labels, so the student waits
for the slower of the two model calls, not for both. Each model step goes through the live model chain
(ADR 0018, order in ADR 0031: `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-helium`): a busy
model hands over at once and is asked again 2 s later (3 tries at most, ADR 0030), a slow one is raced by
the next after 9 s, and no model step waits past 25 s.
If none answers, the ticket is still saved and goes to the duty staff with the reason `assistant_down`
(ADR 0028); the log names each failed try (model, error type and code, never the text). The question's embedding
has its own limits (8 s per try, 3 tries). Evals ask one model, never the chain.

The university's sites are searched (ADR 0024, 0034, `retrieval/site.py`) when the documents do not cover
the question (`covered` false), match it below `MIN_SCORE`, or only say where the asked fact is published
(`look_up`). The classifier names the search words, the unit and the course; `retrieval/directory.py` looks
the names up in `data/university/` (181 unit sites, the courses of 190 programmes) and picks nothing when a
name fits several. The named unit's site, the responsible office's and the main site are searched at the
same time by page title: at most 3 pages, current years first, 4 s per request. For a course its page in
the catalogue (ebs.bilecik.edu.tr) is read, at most once in 10 s as its robots.txt asks. The pages join the
retrieved rules as `web#1`, `web#2`, fenced in `<page>` tags, and the answer is written once more with them
(one extra model call, for those tickets only). Never for an escalated and urgent ticket; a failing site only
means no pages. Once a page was read, nothing is auto-sent (`web_source`). The second answer counts only
if it cites a page; if not, the first one stands, and a complete one may still be auto-sent, because it was
written before any page was read. An answer from a page is shown, if its quotes pass, under the heading "from a page of the
university site (not checked by staff)". General help and the follow-up question carry no such heading,
so they stay those written before any page was read, or go if the page answers everything.

Each ticket is one OpenTelemetry trace (ADR 0026, `core/tracing.py`): `ticket` → `classify`, `search`,
`answer`, `site_search`, `answer_with_pages`, and a `gemini_call` per model try (model, stage, tokens).
Off unless `OTEL_ENDPOINT` is set (`make trace` starts a local Jaeger). Spans hold labels, counts and
timings, never the student's text; a failed step keeps only the error's type.

### Answer the follow-up question

On a vague forwarded ticket the answer step may write one or two questions (`follow_up`, ADR 0023). The
student answers once, with the ticket's code (`POST /api/tickets/{id}/details`): the whole pipeline runs
again on the original message plus the answer and updates the same ticket, which may now be sent
automatically. One SQL statement writes the update and its `details_added` event, so two answers at the
same moment cannot both win. No question is shown on a ticket that is escalated and urgent, or whose AI
text failed the quote or contact check.

### Ask for a person, then a staff reply

```mermaid
sequenceDiagram
    participant St as Student
    participant API as API
    participant DB as Postgres
    participant Sf as Staff
    St->>API: POST /tickets/{id}/human {code}
    API->>DB: UPDATE status auto_sent -> open + INSERT event "human_requested" (one statement)
    Sf->>API: GET /staff/tickets (office queue, marked "student asked for a person")
    Sf->>API: POST /staff/tickets/{id}/reply
    API->>DB: UPDATE open -> handled + INSERT event "replied" by staff_id (one statement)
    St->>API: POST /tickets/lookup {id, code}
    API-->>St: status handled + the staff reply
```

## 7. The decision is code, not AI

A reply is sent automatically only if all nine checks pass; each failing check adds a reason code that
staff and the student's "Nasıl karar verildi?" trace both show (`domain/decision.py`, ADR 0002). The
labels and `covered` come from the model: code decides what happens with them, it cannot tell whether
they are right.

| Check | Reason code when it fails |
|---|---|
| category is not `other` | `category_other` |
| the model did not ask to escalate | `escalation` |
| priority is not `urgent` | `urgent` |
| no university web page was read, cited or not | `web_source` (ADR 0024) |
| best retrieval score ≥ `MIN_SCORE` (0.65), checked when no page is cited | `weak_match` |
| the documents answer the main question | `not_covered` |
| the reply cites only retrieved rules (at least one) | `no_citation` |
| the quoted evidence appears in a cited rule, and no cited rule is invented | `ungrounded` (ADR 0010) |
| every link, e-mail address and phone number in the AI text is in the retrieved text; from a web page only official ones count | `unverified_fact` (ADR 0019) |

What a forwarded ticket may still show the student:

| Shown | When | ADR |
|---|---|---|
| **First help**: the draft, labelled as partial | not escalated-and-urgent; cited, grounded, contacts verified; strong match, or a cited web page | 0008, 0020, 0024 |
| **General help**: labeled practical advice, asked to hold no BŞEÜ-specific facts | not escalated-and-urgent, no `ungrounded`, contacts verified | 0013, 0020 |
| **Follow-up question** | vague and forwarded, not escalated-and-urgent, no `ungrounded`, contacts verified, not answered yet | 0023 |
| **A general answer that closes the ticket** (`general_question`) | the classifier says `other`, not escalated, not urgent; no document scores ≥ 0.65; the answer step calls it general; nothing cited, contacts verified, no follow-up question | 0033 |
| Nothing from the AI, a person answers | escalated and urgent (crisis, harassment, hacked account) | 0008, 0020 |

The office's phone and e-mail shown on a ticket come from code (`domain/offices.py`, ADR 0022), not from
the model.

## 8. Ticket lifecycle

```mermaid
stateDiagram-v2
    [*] --> auto_sent: every check passed, or a general question answered (ADR 0033)
    [*] --> open: any check failed
    auto_sent --> open: student asks for a person (ADR 0016)
    open --> open: staff reassign to another office
    open --> open: student adds details, a check still fails
    open --> auto_sent: student adds details, every check passes
    open --> handled: staff reply (exactly one wins)
    handled --> [*]
    auto_sent --> [*]
```

`auto_send` records what the system decided (the newest run, if the student added details); `status`
records where the ticket is now. An `auto_send` ticket leaves `auto_sent` only when the student asks for
a person, so the decision is still on record. Every transition is written with its `ticket_events` row
in the same SQL statement (ADR 0017).

## 9. Data model

```mermaid
erDiagram
    tickets ||--o{ ticket_events : "history"
    staff ||--o{ ticket_events : "acted"
    staff ||--o{ sessions : "has"
    tickets {
        bigint id PK "the number shown to the student"
        timestamptz created_at
        text language "tr | en"
        text text "student message: personal data"
        text category
        text priority
        bool escalate
        text ai_reason "the model's explanation"
        text office "office id, chosen by code"
        bool auto_send "the decision"
        jsonb reasons "failed checks"
        float top_score
        text draft "the AI's grounded draft"
        bool covered
        jsonb sources "cited chunks"
        text general_help "labeled advice"
        text follow_up "the model's question"
        text details "the student's one answer"
        text status "auto_sent | open | handled"
        text final_reply
        timestamptz handled_at
        timestamptz human_requested_at
        text access_hash "SHA-256 of the student's code"
        text feedback "helpful | not_helpful"
        timestamptz feedback_at
        bool demo
    }
    ticket_events {
        bigint id PK
        bigint ticket_id FK
        timestamptz at
        text kind "created | human_requested | replied | reassigned | details_added"
        bigint staff_id FK "NULL: system or student"
        jsonb detail "from / to office ids"
    }
    staff {
        bigint id PK
        text email "unique, case-insensitive"
        text name
        text role "staff | admin"
        text office "NULL for admins"
        text password_hash "Argon2id"
        bool demo
    }
    sessions {
        text token_hash PK "SHA-256 of the cookie"
        bigint staff_id FK
        timestamptz expires_at
    }
    failed_logins {
        text key "email:... or ip:..."
        timestamptz at
    }
    kb_chunks {
        text id PK "e.g. sinavlar.tr#3"
        text doc
        text language
        text title
        text source "official source line"
        text url
        text text
        vector embedding "768 dims"
    }
```

- **Migrations** are append-only steps in `storage/db.py::MIGRATIONS`, applied under an advisory lock
  when the pool opens (safe with several instances starting at once). Upgrades from versions 3, 5 and 6
  with existing rows are tested (`tests/test_store.py`, `tests/test_ticket_history.py`).
- **History** (`ticket_events`) is append-only: a trigger refuses every UPDATE, and the code deletes rows
  only together with their ticket (the demo reset).
- **Search index:** `make index` embeds the documents into `data/kb_index.json`; the app copies that file
  into `kb_chunks` when the pool opens. Exact scan, no ANN index (302 rows: fast and never misses).
  Hybrid full-text + vector search was measured and rejected (ADR 0025).

## 10. Security and privacy

| Threat | Defence | Where |
|---|---|---|
| Prompt injection in the ticket | ticket fenced as data; evidence must appear in a cited rule | `ai/fence.py`, `domain/grounding.py`, ADR 0010 |
| Prompt injection in a university web page | page text fenced in `<page>`, no auto-send once a page was read, quotes checked word for word, only `/<unit>/Icerik/` links on bilecik.edu.tr and course pages on ebs.bilecik.edu.tr, no redirects, size and time limits | `retrieval/site.py`, `ai/fence.py`, ADR 0024 |
| Wrong or planted link, e-mail or phone number | every one in the AI text must be in the retrieved text; from a web page only official ones count | `domain/facts.py`, ADR 0019, 0024 |
| Abuse of the model quota | per-visitor limits (an IPv6 /64 counts as one visitor) and a daily cap that also counts runs in progress, checked before any model call | `api/security.py`, `routers/tickets.py::limited_run`, `student_tickets.daily_cap_reached` |
| Huge request, or our page inside another site's frame | body limit of 100 KB; `frame-ancestors 'none'` and `nosniff` headers | `api/app.py` |
| Spoofed client IP | only the trusted proxy header is read | ADR 0007 |
| Staff account takeover | Argon2id, lockout per account and per address, one message for every failure, HttpOnly + Secure + SameSite cookie | `services/auth.py` |
| CSRF | same-origin check on the login and staff routes, the ones that use a cookie; student routes use none | `api/security.py::same_origin` |
| Cross-office access | one access rule; another office's ticket looks missing | `services/staff_desk.py::visible_ticket` |
| Personal data in logs and traces | only ids, lengths, labels, reason codes, timings and error types; never ticket text | `services/`, `core/logs.py`, `core/tracing.py` |
| Student ticket access | random 128-bit code shown once, only its hash stored; same 404 for a wrong code and an unknown number | ADR 0009 |
| Tampering with history | append-only `ticket_events`; a database trigger refuses updates | ADR 0017 |
| Secrets | environment only; the secrets file is git- and docker-ignored; agent hooks block it | `core/settings.py`, `.claude/` |

## 11. Quality system

- **CI** (`.github/workflows/ci.yml`): ruff, mypy strict, pytest on a real pgvector Postgres with a
  coverage gate, the layer test, OpenAPI drift; frontend Biome, TypeScript, API client drift, build,
  Playwright on desktop and phone; Docker build. CodeQL on every pull request and weekly; Dependabot
  opens update pull requests.
- **This document:** a test (`tests/test_architecture.py`) compares the schema version and ADR count
  stated at the top with the code.
- **Tests** fake every model call (`tests/fakes.py`); each test gets its own Postgres schema; every
  rule and every bug fix gets a test written first.
- **Evals** (`src/helpdesk/evals/`, `make eval SUITE=...`) make real calls and save versioned JSON in
  `eval/` (git commit, prompt, dataset and knowledge-base hashes, model) with Wilson 95% intervals.
- **Records:** significant decisions have an ADR; changes have a journal entry
  ([docs/dev-notes/journal.md](docs/dev-notes/journal.md)); releases are summarised in [CHANGELOG.md](CHANGELOG.md).

## 12. Invariants

A change that breaks one of these needs a new ADR.

1. The auto-send decision is deterministic code with a test for every rule.
2. An escalated ticket is never auto-sent; an escalated and urgent one never shows the student AI text
   (a non-urgent one may show the checked help while staff decide, ADR 0020).
3. Locked test sets are never edited and never used to tune prompts.
4. Student text never reaches logs or traces; tokens and codes are stored only as hashes.
5. Every metric in the README has its sample size and interval, and comes from a saved file in `eval/`.
6. Database migrations are append-only; released steps are never edited.
7. A layer imports only the layers below it. SQL lives in `storage/`, except the knowledge-base
   statements in `retrieval/search.py`.
8. Every change to a ticket's status, office or answer is recorded in `ticket_events`, in the same
   statement as the change (feedback is stored on the ticket only).

## 13. Known limits and the way to production

| Today (demo-grade) | Production-grade |
|---|---|
| Rate-limit counters and model health live in process memory (correct for one instance) | shared counters in Postgres or Redis |
| Students have no login; a ticket is reachable from one browser via its code | university SSO and e-mail notifications |
| One category per ticket | split multi-issue tickets, or route to several offices |
| Knowledge base updated by hand | an owner per document, review dates, change alerts |
| Cost and latency are logged per call; traces are local and off by default | a hosted trace collector and a cost panel |
| Free model quotas are small (two light models with about 500 requests a day each, the stronger ones 20) | a paid tier, after measuring each model |
| Free hosting sleeps after 15 minutes | a paid instance with health-based restarts |

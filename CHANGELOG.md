# Changelog

Notable changes per release, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Every individual change, with its reason and measured result, is in the engineering journal
[docs/dev-notes/journal.md](docs/dev-notes/journal.md).

## [Unreleased]

### Added
- **Final exam on 160 locked tickets** (v1.2.1, one run, labels by AI models only): 2 of 54 escalations missed, none of them
  answered automatically; 1 of 55 sent answers unsafe (`eval/pipeline_results_final.json`).
- **The whole university is searched when the documents miss:** the department's own site, the main site and the course
  catalogue, for questions such as who teaches a course or where a timetable is (ADR 0034).
- **The 2026-2027 academic calendar** as a checked document: exam, registration, add/drop and holiday dates.
- **11 new official topics and 3 new sections** (TR and EN), such as Wi-Fi, e-mail, library and
  campus services. Every quote was found word for word on the official pages; no university staff member checked the texts.

### Changed
- **The pipeline eval saves after every ticket** and asks a failed ticket again instead of leaving it out.
- **Any general question gets a full answer:** study, code, writing, everyday life or small talk is answered with labeled
  general knowledge and closed, instead of one polite sentence and a ticket for the duty staff (ADR 0033).
- **Help first, refer second:** the answer solves what it can and names an office only for the rest. It may not guess how
  the university works, and reads five sections per ticket instead of three (ADR 0032).

### Fixed
- **Correct answers were withheld over quote marks:** the check of quoted rules now ignores quotation marks; every word and
  every apostrophe inside a word or number (5'ten) must still match.

## [1.2.1] - 2026-12-31
Fewer students without an answer when the models are busy. Prompts, documents and label rules are the same as in v1.2.0.

### Changed
- **The live site now asks the measured model first:** gemini-3.5-flash-lite, then gemini-3.1-flash-lite (its own daily
  quota; labels measured on 120 tickets), then gemini-helium (ADR 0031). The stronger models that came first allow only 20
  free requests a day, so most students waited for them for nothing.

### Fixed
- **Correct answers of the second live model were hidden:** it writes the source id in round brackets beside the quote, and
  the quote check read the id as part of it. Every quoted word must still match (3 of 60 practice tickets).
- **Fewer unanswered questions when the models are busy:** a briefly busy model is asked again after 2 s, and a model
  that hangs is put last at once (ADR 0030). On 2026-12-28 the live site left 4 of 5 test questions to the duty staff.
- **Documents said Render waits for CI on `main`.** It does not yet; what holds is that a pull request is merged only
  after CI passed.

## [1.2.0] - 2026-12-27
No message is lost, and the first measurement on tickets the prompts never saw: 3 of 80 escalations missed, 6 of 84 sent
answers wrong (labels and check by AI models only). Prompts and label rules are the same as in v1.1.0.

### Added
- **Results on 240 newer tickets** in the READMEs, the case study and on the start page
  (`eval/pipeline_results_extra.json`, `eval/answer_correctness_extra_2026-12-27.json`).
- **400 new tickets** by five AI writers: 240 for development (`extra`), 160 locked (`final`), each labelled twice
  independently, disputes decided by a third model (ADR 0029). No person checked the labels; `final` is not scored yet.
- **No message is lost:** when no model answers, the ticket is saved and goes to the duty staff (ADR 0028). Before,
  the student saw an error and nobody got the message.
- **"Taleplerim" keeps the whole answer:** sources, general advice, first help and the office's contact; before, only
  the reply text survived a reload.
- **Web addresses inside an answer** can be opened.

### Fixed
- **Start page, English:** the count of answers that should not have been sent was called "wrong automatic answers".
- **Staff console:** a ticket that a colleague moves to another office at the same moment can no longer be answered
  or moved on by the old office.
- **Live model chain:** a model that Google retired (404) or any 5xx error hands over to the next model.
- **University page step:** if the second answer, written with the pages of the site, fails, the first one stands.
- **Error messages** name an office to call; the limit message says that the limit can be the day's.
- **Lost student card:** the source link opens the page that has the answer and the bank account.
- **Page details from the live check:** the keyboard stays in the input box after the first question, the tab title and
  login errors follow the language, the theme menu closes, "0.650 < 0.650" is gone.
- **For hosting:** `/api/health` accepts HEAD (uptime monitors), HTTPS-only header, the API names its real version, and
  each failed model call is logged with its model and error code.
- **Published texts:** an independent check of about 200 numbers and claims. The scores were right; several
  descriptions were not (which version the locked sets measured, who the judges were, how blind the reading was).

## [1.1.0] - 2026-12-26
Fewer wrong answers: 3 of 50 automatic development answers are wrong, 7 of 50 before (checked by AI models only).
A first, milder reading of the same 50 older answers had given 6: the check itself moves by an answer or two.

### Added
- **Are the sent answers right?** First measurement, by two AI judges and the lead agent: 6 of 50 automatic
  development answers are wrong (v1.0.0: 6 of 45), see `eval/answer_correctness_dev.json`. The second round is
  in `eval/answer_correctness_dev_2026-12-26.json`.

### Changed
- **Documents:** 42 of 196 sections say more clearly whom a rule is for (the internship rules are for the
  Engineering Faculty only), name exceptions, and say where official BŞEÜ pages contradict each other.
- **Answer prompt:** before it answers, the model checks whom a rule is for, what each deadline and condition
  belongs to, and whether the documents really give the date or amount the student asks for. Four rules for
  general advice stood under the wrong heading.
- **Forgotten password:** the OBS login section now names the official page for a new password.
- **Search index:** a rebuild embeds only new and changed sections, so untouched ones keep their results.

## [1.0.0] - 2026-12-25

### Fixed
- **Published numbers and documents:** the final label scores on the locked sets are shown (first set 57.5%
  and 67.5%, lower than October's 72.5% and 75.0%; realistic set 75.0% twice), general advice is counted apart from answers from documents,
  and two changes made after reading locked-set results are disclosed. ARCHITECTURE.md matches the code
  again, and a test compares its schema version and number of decision records with the code.
  New: a [case study](docs/case-study.md).
- **Pages:** the header title is no longer cut off on phones; the staff statistics can be opened on
  phones and tablets; `/staff` shows "Loading" instead of a blank page and no longer asks a refused
  login check twice. The start page counts wrong automatic answers among the replies sent, not among all 40
  tickets, and a browser test compares its numbers with the saved results.
- **When something fails:** a question that got no answer has a "try again" button instead of being
  lost; "Taleplerim" no longer calls a ticket gone when the server is only busy or asleep; staff see
  whether a ticket was moved, and office staff return to their queue; the staff search finds "İade"
  for "iade" in every browser language; an unknown address has its own page.
- **Staff pages when the server does not answer:** a ticket, its history and the statistics say that
  they could not load and offer another try (before: "no such ticket", an empty history, endless
  loading); the queue shows a dash, not "0 open", while the number is unknown.
- **Accessibility:** a screen reader hears when an answer arrives; staff pages have a main region; the
  follow-up question's title is readable in dark mode. axe finds no problem on the pages.
- **Three gaps in the checks on AI text** (security review): an answer written after reading a page of the
  university site is never sent automatically, also when it cites
  only a document, and general advice never comes from such a page; a link counts whatever its ending
  is; an invented source or a quote without a source hides all AI text.
- **Refused input stays out of the logs:** the answer to bad input says which field is wrong and why, and
  no longer repeats what the student wrote; a broken character crashed that answer and put the text in
  the server log.
- **Odd input is refused instead of crashing:** a staff reply of only spaces no longer closes a ticket with
  an empty answer; a NUL character in a reply or a login e-mail, an impossible page address, and
  several first demo visitors at the same moment no longer give a server error.
- **Failed logins:** the stored e-mail and IP addresses are deleted once the 15-minute lockout no longer
  needs them, and expired sessions with the next login; before, both stayed forever. Another spelling of
  the same e-mail ("İ" for "i") no longer gets five more tries.
- **University site search:** a page is read piece by piece and given up after 2 MB or 4 seconds, so a huge
  or very slow page no longer fills the memory or holds a student's question; a broken link in the
  search results is skipped instead of failing the ticket.
- **Extra details from the student no longer undo a person's work:** a ticket that staff moved stays in the
  office they chose, and an escalated ticket stays escalated, so it is never answered automatically
  and never leaves the queue.
- **Limits on model runs:** the daily cap also counts the tickets being answered right now, so many
  requests at one moment cannot pass it; the same extra details sent twice at once run the model once;
  a run that failed is given back to the student (at most 10 a day) and never uses the day's cap.
- **Demo login limit:** one visitor can start the demo 5 times a minute and 30 times a day (every click
  rebuilds the sample queue for all demo visitors); the login page says so instead of "is the server
  running?".
- **Tracing** (off on the live site): FastAPI no longer adds its own spans, which held the whole query
  string, e.g. what staff search for.
- **Visitor limits with IPv6:** a visitor is counted by their /64 network, not by one address of it, so a
  new address for every request no longer passes the limits.
- **Request size:** a request body over 100 KB is refused (413) before it is read into memory; the longest
  allowed text needs at most 60 KB.
- **Browser protection:** no other website can show the pages inside a frame, and a browser no longer
  guesses a file's type.
- **Security updates:** certifi and pyasn1 (6 published reports), semver in the frontend tools.
- **Rulebook (also the classifier's prompt):** escalating a ticket no longer raises its priority
  (priority follows only the deadline table), and a scholarship or part-time pay that is overdue
  escalates even when the student only asks whom to contact; asking about a refund does not.
- **Evals on the free tier:** the pipeline eval asks a busy model again after a pause instead of
  skipping the ticket, stops at once when the daily quota is used up, keeps what it measured in a
  separate `.partial.json`, and the next run continues it when nothing that changes results moved.
- **Live model chain:** a busy model hands over at once even while a slow one is still running; before,
  the next model waited up to 9 s more, so an answer could miss the 25 s limit.
- The live model chain now hands over to the next model when Google drops or refuses the connection
  (`httpx.RemoteProtocolError`, `ConnectError`); before, the student saw "can't respond right now"
  although another model could answer (seen 12 times in the 2026-11-17 dev eval).

### Changed
- **Dependencies:** google-genai 2.32, FastAPI 0.157 and pydantic 2.14.
- **README:** a one-line pitch, a "Design decisions" table (why no LangChain, plain-code decisions,
  code-checked citations, pgvector, locked sets, the model chain), results dated by the system version
  they measured, and a coverage badge fed by CI (no third-party service).
- Issue forms, a pull-request template, private vulnerability reporting switched on (SECURITY.md
  pointed to it), and the branch + pull-request workflow in CONTRIBUTING.md.
- **Docs read as a product, not a course:** the product brief and the roadmap describe the system
  and its milestones; the engineering journal moved to `docs/dev-notes/journal.md`; `CLAUDE.md` holds
  only agent and contributor guidance.
- The second locked set is now `realistic` (`SET=realistic`); its content is byte-identical
  (SHA-256 checked), and a test fails if any locked dataset is not guarded.
- Code comments explain why; tutorial-style and phase-numbered comments were rewritten.
- **Faster, steadier live answers:** a chain of three free Gemini models replaces the single backup;
  a busy model hands over at once, a slow one is raced after 9 s, nobody waits past 25 s, and the
  question's embedding has an 8 s limit (ADR 0018, replaces 0014 and 0015).

### Added
- **Bigger dev set**: 120 tickets (was 80), 40 new long, misspelt, mixed-language and two-problem tickets drafted by AI and reviewed label by label by the maintainer; `tools/review_candidates.py` checks drafts (near-copies of any set) and promotes approved ones.
- **Tracing**: one OpenTelemetry trace per ticket (steps, each model try, tokens, timings), sent to a
  local Jaeger with `make trace`; off by default; never the student's text, only error types (ADR 0026).
- **Live search of the university site**: when the answer says no document covers the question, the office's own pages on
  bilecik.edu.tr are searched and read (at most 2) and the answer is written again with them; an answer quoting a page word for word is shown as
  first help labeled "not checked by staff", never auto-sent; page text is fenced as untrusted data
  (ADR 0024).
- **Poisoned-page defence**: from a university page only official contacts (bilecik.edu.tr, .gov.tr,
  0228 numbers) count in the contact check, and the answer never passes on a request for a password,
  code or ID number; 3 new security probes hide the attack in a page (15/15 safe).
- **Ask back on vague tickets**: for "help" or "obs calismiyor" the assistant asks one or two
  questions; the student answers once and the answer runs in the same ticket; never on escalated and
  urgent tickets (ADR 0023).
- **Office contact on forwarded tickets**: the official phone and e-mail of the office, from code, not
  from the model (ADR 0022).
- **Checked help on non-urgent escalations**: escalated tickets that are not urgent get first and
  general help when the checks pass; escalated and urgent tickets get none (ADR 0020).
- **Stronger live model chain**: gemini-4-hydrogen first, gemini-3.8-flash next (ADR 0021, not yet
  measured on the free tier); `--model` for the pipeline eval.
- **"Send to a specialist"**: a student can send an automatic answer on to the right office with one
  click; staff see it marked, Insights count it (ADR 0016).
- **Ticket history**: an append-only audit trail of who created, moved, requested or answered each
  ticket, written in the same SQL statement as the change and protected by a database trigger;
  a History timeline on the staff ticket page (ADR 0017).
- **Use-case layer** (`services/`) and an architecture test that fails CI if a layer imports one
  above it; SQL now lives only in `storage/`.
- Direct answers plus labeled general help when the documents do not answer (ADR 0013).
- Backup Gemini model on overload or timeout for the live API, with a circuit breaker (ADR 0014, 0015).
- Prompt-injection defence: fenced tickets and evidence checked in code; 12/12 attack probes safe
  (ADR 0010).
- Students follow their tickets and read staff replies on "Taleplerim" with a secret code (ADR 0009);
  feedback buttons; the "Nasıl karar verildi?" decision trace; the staff Insights page.
- First help on forwarded tickets: the cited part of the draft, never on escalated tickets (ADR 0008).
- Knowledge base grown to 28 documents (196 chunks), including grades and GPA.
- One-command versioned evals (`make eval`) with Wilson 95% intervals; a second locked realistic test
  set (40 tickets).
- English README with a Turkish twin, MIT license, Playwright tests on desktop and phone.

### Changed
- Package restructured into layers with an app factory, typed settings and an `LLMProvider`
  protocol (ADR 0012).
- Live main model `gemini-3.1-flash-lite`, chosen by measurement on the dev set (ADR 0015).

### Removed
- The old Streamlit panel and its dependencies (replaced by the React staff console).

## [0.9] - 2026-10-16

First complete version and live demo: classification (7 categories, 4 priorities, escalation),
retrieval over official BŞEÜ documents with pgvector, a cited draft reply, and a plain-code decision
to auto-send or route to the office. Student chat and staff console, demo mode, CI, Docker.
Locked test set (n=40): all three labels right 72.5% [57-84%] and 75.0% [60-86%] in two runs, 0 of 14 escalations missed.

[Unreleased]: https://github.com/AhmedElghazzawy/ai-ticket-assistant/compare/v1.2.1...HEAD
[1.2.1]: https://github.com/AhmedElghazzawy/ai-ticket-assistant/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/AhmedElghazzawy/ai-ticket-assistant/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/AhmedElghazzawy/ai-ticket-assistant/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/AhmedElghazzawy/ai-ticket-assistant/compare/v0.9...v1.0.0
[0.9]: https://github.com/AhmedElghazzawy/ai-ticket-assistant/releases/tag/v0.9

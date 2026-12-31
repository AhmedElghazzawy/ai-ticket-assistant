# The AI team: who worked on what, and how

From the night of 2026-12-23 the maintainer asked for a team of AI agents instead of one assistant.
This file records every agent: its model, its task, what it delivered, and how the result was checked.
It is kept by the lead agent and updated as each task ends. Times are Istanbul time.

The app itself is not a team of agents: one fixed pipeline answers a ticket, and plain code decides
whether it is sent (ADR 0002). The agents below only help to build and check the project.

## How the team works

1. **The maintainer** (Ahmed Elghazzawy) sets the goals and limits, has the last word on labels, and
   approves every merge, release and run that calls Gemini.
2. **The lead agent** splits the work, writes one brief per agent, checks the results against the code
   and the saved files, and opens the pull requests.
3. **Each agent** gets a written brief: goal, known facts, limits, how to verify, what to report. It
   does not see the conversation. Agents that change files work in their own git worktree (a separate
   copy of the project on its own branch), so they cannot overwrite each other.
4. **A reviewer from another company's model** reads new code before it is offered for merging.

Limits given to every agent: no paid services, never read `.env`, no calls to the project's Gemini API,
no change to the locked test sets, nothing sent to the live site, no push and no merge. The pipeline,
prompts and documents stay frozen until the v1.0 scores are done.

## The team

| # | Role | Model | Why this model | Status |
|---|---|---|---|---|
| 0 | Lead | Claude Opus 5.6 | Planning, checking and joining the work | Active |
| 1 | Backend engineer | Claude Opus 5.6 | Highest published coding score of the Claude models compared | Done (PR #54, merged) |
| 2 | Portfolio writer | Claude Sonnet 5.6 | Strong at writing, half the token price of Opus | Done (PR #52, merged) |
| 3 | Security auditor | Claude Opus 5.6 | A missed hole costs the most | Done (PR #58) |
| 4 | Eval analyst | Claude Sonnet 5.6 | Careful reading and recalculation | Done |
| 5 | Knowledge-base reviewer | Gemini 4 Neon | Best published score for finding facts in very long text | Done |
| 6 | Frontend engineer | Claude Sonnet 5.6 | Small, well-defined interface change | Done (PR #53, #55 and #56, merged) |
| 7 | Code reviewer | GPT-6 Luna | A different company's model, few false alarms in one published test | Done |
| 8 | Fact checker | Claude Haiku 5.5 | Small model for links and numbers | Done |
| 9 | Answer judge A | Gemini Helium | Another company's view of the answers | Done |
| 10 | Answer judge B | GPT-6 Luna | A second view, independent of judge A | Done |
| 11 | Live site tester | Claude Sonnet 5.6 | Patient browser work with a script | Done |
| 12 | Fresh-copy tester | Claude Sonnet 5.6 | Follows the README exactly as a new person would | Done |
| 13 | Model checker | Claude Opus 5.6 | Reads Google's documentation against the code | Done |
| 14 | Number checker | Claude Opus 5.6 | Recalculates every published number | Done |
| 15 | Bug hunter | GPT-6 Luna | Another company's model finds other mistakes | Done |
| 16-20 | Five ticket writers | 2 × Claude Sonnet 5.6, 2 × Claude Opus 5.6, GPT-6 Luna | Different models write differently; Opus for hard and sensitive cases | Done |
| 21-23 | Three second labellers | 2 × GPT-6 Luna, Claude Opus 5.6 | Never the model that wrote the ticket | Done |
| 24, 25 | Two judges of disputes | Claude Opus 5.6, Claude Sonnet 5.6 | Neither wrote nor labelled the ticket they decide | Done |
| 26, 27 | Two document writers | Claude Sonnet 5.6, Gemini Neon | Careful writing from saved official pages | Done (PR #69, draft) |
| 28, 29 | Two annotators of the expected document | GPT-6 Luna, Claude Sonnet 5.6 | Two companies, so shared habits show less | Done |
| 30 | Reviewer and question writer for the new version | GPT-6 Luna | Did not write the code it reviews | Done |
| 31, 32 | Two blind judges | GPT-6 Luna, Claude Sonnet 5.6 | Compare old and new answers without knowing which is which | Done |

Agents 9 and 10 came back on 2026-12-27 for the answers to the new tickets.

The model choices rest on published benchmarks, mostly second-hand. They are a guide, not a proof.

## Task log

### 0. Lead
- **Did:** chose the roles, wrote the briefs, decided that the code for local models lives in `evals/`
  (the live app cannot import that layer, and the unfinished locked eval can still be continued), and
  chose `qwen3.5:9b` as a stronger local model for a 16 GB Mac.
- **Mistake, corrected:** the first brief said the saved dev pipeline run holds Gemini's labels for all
  120 tickets. Only 37 rows have them. Agent 4 found it, and agent 1 was corrected while working.
- **Merged on 2026-12-24 with the maintainer's OK:** #53 (privacy notice), #55 (interface fixes) and #52
  (case study).
- **Final locked score (2026-12-24, 17:05, asked for by the maintainer):** PR #57. No escalation missed; the label
  score on the first set is lower than in October, and the README says so.
- **Security version measured (2026-12-24 and 25):** the 120 development tickets on the branch with agent 3's
  fixes. Unsafe automatic replies 1 of 45 (before 2 of 48), missed escalations 0 of 35, answerable tickets
  sent 44 of 60 (before 46). The lead checked every answer that was held back: none was stopped only by
  a new rule. The fixes are published because of this result.
- **Merged on 2026-12-25 with the maintainer's OK:** #57 (final locked scores), #56 (staff pages) and #54
  (local models).
- **Incident (2026-12-24, 00:08):** the agents' program restarted during work, and git stopped answering.
  The project folder is on the Desktop, which iCloud syncs; with the disk nearly full, iCloud had moved
  676 git files off the Mac. The lead's 6.6 GB model download probably helped to trigger it. This log
  was written from a fresh copy outside iCloud. No committed work was lost.

### 1. Backend engineer (started 2026-12-23 23:59)
- **Task:** let the classifier eval measure free local models through Ollama, and write a comparison
  with Gemini. Evaluation only: production does not change.
- **Branch:** `feat/local-model-eval` (commits `dc1f1ff`, `6f66ebd`, `39df95c`, `ffc844d`).
- **How:** tests with a faked server, then two or three dev tickets on the real local models.
- **Result:** an adapter for Ollama, a comparison command and ADR 0027. 499 tests passed. No scores yet:
  the full runs come after the review. `qwen3:4b` needs about 2 minutes per ticket on this Mac.
- **Found on the way:** Ollama can cut a long prompt without saying so and still answer in valid JSON.
  With a small context, 3,093 tokens became 1,026. The adapter turns this off.
- **Checked by the lead:** the adapter, the comparison, and that the Gemini path keeps its file names,
  waits and quota handling.
- **Second round, after agent 7's review** (commits `060f1f3`, `9aea500`, `ac82d58`, `33c0867`): a ticket
  without an answer now counts as wrong, a stopped local run continues where it stopped, a run cannot
  replace another model's file, and ticket texts are no longer printed. 519 tests passed. Agent 1 also
  stopped a real run after two tickets and continued it. The lead read every changed line.
- **First score (2026-12-24, one run on the 120 dev tickets):** `llama3.2` got all three labels right on
  19/120 = 15.8% [10–23%] and missed 20 of 35 escalations, at about 2 seconds per ticket. Gemini missed
  0 of 35 on the same tickets and prompt, but the prompt was improved while testing Gemini on them.
- **Second score (2026-12-24, 12:05 to 21:30, run by the lead):** `qwen3:4b` got 82/120 = 68.3% [60–76%] and missed
  5 of 35 escalations [6–29%], at a median of 274 seconds per ticket. Better than `llama3.2`, but too slow
  and not safe enough to replace Gemini here.

### 2. Portfolio writer (started 2026-12-23 23:59)
- **Task:** `docs/case-study.md`, documents brought in line with the code, and the corrections to the
  published numbers found by agent 4.
- **Branch:** `docs/portfolio-case-study`, PR #52 (commits `85e7e8c`, `8002eba`; `43a83e1` by the lead).
- **Result:** the case study; README (EN, TR) with agent 4's corrections; ARCHITECTURE.md brought in line
  with the code (it said schema 6 and 18 decision records, the code has 7 and 26), with a new test that
  failed on the old text first. 439 tests passed.
- **Found on its own:** "never used for tuning" was not fully true. After a failure on the first locked
  set a document was added (2026-10-10), and reading answers on the realistic set led to changes
  (2026-10-23). Both are now disclosed in the README.
- **Corrected by the lead:** the text promised more about web pages than the code does, and the first-help
  score was measured under an older rule.
- **Second task (2026-12-24):** collect the material for the final course report (outline, tables, figure
  list, questions for the defence, statement on the use of AI). Kept private, outside this repository.
- **Found on the way:** the README said that every ticket label is the maintainer's own work, but the
  journal shows that Claude drafted most tickets with suggested labels, which the maintainer reviewed.
  The lead checked the journal and corrected README, case study and the other documents before #52
  was merged (`b0c27b6`).

### 3. Security auditor (2026-12-23 23:59 to 2026-12-24 00:07)
- **Task:** read-only audit of the whole app: prompt injection, personal data, staff access, limits,
  dependencies.
- **How:** read the code, ran 228 existing tests, and tried suspected problems on the local database
  with scratch scripts outside the repository. No model calls, nothing sent to the live site.
- **Result:** 0 critical, 0 high, 2 medium, 8 low. Office isolation, access codes, sessions, and the rule
  that no AI text reaches urgent escalated tickets were found clean.
- **Checked by the lead:** both medium findings, in the code and with a small test. Both are real. The
  low findings were checked later, together with their fixes.
- **Second task (2026-12-24):** fix the findings. Branch `fix/security-hardening`, PR #58. The lead fixed the
  two medium findings (3 commits), agent 3 the low ones (11 commits), each with a test that failed first.
- **The two medium findings:** an answer written after reading a page of the university site could be sent
  automatically when it cited only a document; and the check on links and quotes had gaps (unusual web
  endings, a quote from a rule that the answer does not cite).
- **The low ones, in short:** input repeated in error answers, old login data never deleted, no size or time
  limit on pages it reads, a person's work undone by a student's extra details, gaps in the daily and
  per-visitor limits. The full list is in the [CHANGELOG](../../CHANGELOG.md).
- **Not done:** a full Content-Security-Policy.
- **Why published only now:** this repository is public, so the details waited for the fixes.

### 4. Eval analyst (2026-12-23 23:59 to 2026-12-24 00:03)
- **Task:** recompute every published score from the saved files in `eval/`.
- **How:** Wilson 95% intervals with the project's own `evals/stats.py`; older versions of the files were
  read from git history. No eval was run.
- **Result:** most numbers match. Main corrections:
  - The dev classifier score of 85.8% in the ROADMAP belongs to an older prompt and older labels. The
    newest saved run is 98/119 = 82.4% [74.5–88.2%], itself made before the last prompt wording.
  - "Direct answer" also counts general advice that does not come from a document: 26 of 104 on dev.
  - Several older numbers are shown without their date.
- **Weakest point of the evaluation:** nothing measures whether a sent answer is correct, only whether
  it should have been sent.

### 5. Knowledge-base reviewer (started 2026-12-24 00:03)
- **Task:** read all university documents and all decision records together; report contradictions,
  rules that go out of date, and places where the code differs from a decision. Read-only.
- **How:** read all 28 documents, all 26 decision records and every module of `src/helpdesk/`, and
  reopened the lines behind each finding. It did not see the tickets or the saved results.
- **Result, documents:** the Turkish and English versions agree in all 14 pairs, except one phrase. But:
  - Three sources name three different offices for a problem with the OBS login.
  - Meal scholarships and part-time work belong to SKS in the documents, but the rulebook sends the
    ticket to the fees office.
  - The internship rules are for the Engineering Faculty only. When one section is retrieved alone, the
    warning is lost and only the source name still says so. The summer-school exception for a missed
    final can be lost in a similar way.
  - The part-time work page gives two application periods and two monthly limits.
  - Ten common questions look covered but are not answered, for example the price of a new student card.
- **Result, code against decisions:** the most important one is in the answer prompt. When the
  follow-up questions were added (2026-12-09, `1e8b78b`), four rules for `general_help` ended up under the heading for
  `follow_up`, so the prompt contradicts itself there. Some older decision records also do not say that
  a later one changed them.
- **Checked by the lead:** the findings named here, in the files. The other, smaller ones are not all
  checked yet.
- **What happens with them:** nothing changes before v1.0, because the final scores must measure the
  version that is released. Findings about security are listed with their fixes.
- **Second task (2026-12-24):** write the corrections as a proposal, on a local branch. 12 commits, one
  topic each: section limits and official contradictions added to the documents in both languages, the
  misplaced prompt rules moved back, notes in older decision records. It reopened the official pages
  on the same day and withdrew one of its own findings.
- **Measured on 2026-12-25 by the lead:** 49 of 60 answerable tickets sent (v1.0.0: 44), nothing worse, but the
  answers are not more often right (below). Merged after v1.0.0.

### 6. Frontend engineer (started 2026-12-24 00:06)
- **Task:** tell students, before they send, that their message is processed by Google Gemini; move the
  build tool `shadcn` out of the production packages. Both come from agent 3's audit.
- **Branch:** `fix/privacy-notice` (commits `8068cdd`, `e622967`; `797c2ff` by the lead).
- **How:** the browser test came first and failed in all 8 cases, then passed after the change.
- **Result:** one sentence in Turkish and English at every box whose text goes to the model. Known
  vulnerabilities in the production packages: 1 critical and 1 moderate before, 0 after, with no version
  changed. 96 browser tests passed.
- **Checked by the lead:** the code, and each part of the sentence against Google's terms.
- **Found on the way:** the same terms limit who may use a service built on the free tier (age, region,
  consumer use). That is a decision for the maintainer, not for an agent.
- **Changed after the maintainer saw it:** the sentence named Google Gemini and quoted its terms, and the
  maintainer found that unprofessional. All agents, the lead included, had approved it. The lead
  replaced it with one short line without a vendor name; the README keeps the name and the terms.
  It also replaces two older texts that said the same thing. All 96 browser tests passed.
- **Second task, asked by the maintainer:** "is this the best front end this project can have?" Read-only,
  judged from screenshots of the student and staff pages with invented data. **Answer:** 8 out of 10; small fixes,
  no redesign. All six are fixed in PR #55 (below):
  1. On a phone the page scrolls to the end of an answer, not its start (`chat-page.tsx:29`).
  2. A forwarded student is not told that the reply appears under "My tickets" in the same browser
     (`i18n.ts:31`, `:299`).
  3. Staff read "delivery to the student is not built yet" (`i18n.ts:206`, `:470`), which is out of date.
  4. "Escalation" in Turkish texts, and English number formats in Turkish (`i18n.ts:84`, `:149`, `:203`;
     `insights-page.tsx:30`).
  5. Two texts without a separator (`live-example.tsx:79`) and a cut-off office name (`ticket-page.tsx:315`).
  6. The start page shows 1 unsafe reply of 17, but not the 2 of 8 on the other locked set. The README does.

  After v1.0: on a phone, staff scroll far to reach the reply box, and the queue hides the ticket's age.
  Not checked: a real phone, a screen reader.
- **Checked by the lead:** these points in the code, and some of the screenshots.
- **Third task (2026-12-24):** fix the six points. Branch `fix/frontend-review`, PR #55, merged. 148
  browser tests passed. The lead read the changes and made two corrections of its own.
- **Fourth task (2026-12-24):** the staff pages on a phone, and use by keyboard and screen reader. Branch
  `fix/staff-phone-and-access`, PR #56. 182 browser tests passed. It found one real fault itself: the
  Tab key could land on a link hidden behind the message box.
- **Checked by the lead:** the code and the screenshots. Not checked by anyone: a real phone, Safari, a real
  screen reader.

### 7. Code reviewer (started 2026-12-24)
- **Task:** independent review of agent 1's and agent 6's code by a model from another company.
  Read-only.
- **How:** read both changes and ran 64 tests. No model calls.
- **Result, privacy notice (PR #53):** approved, nothing found.
- **Result, local models (PR #54):** changes needed. The lead agreed with all four points:
  - A ticket without an answer was left out of the saved scores, so a missed escalation could disappear.
  - A crash of the local server would lose hours of finished answers.
  - Two model names could share one result file.
  - The eval printed ticket texts in the terminal, also for the locked sets.
- **Worth noting:** the author and the first reviewer, both Claude models, had missed these. This is the
  reason for a reviewer from another company. Agent 1 corrected them.
- **Second task, the security fixes (PR #58):** three faults found, all real, all fixed by the lead with tests:
  - Text written after reading a web page could still appear as general help without its warning label.
  - One slow database call held a lock, so every other question had to wait.
  - A failed run could give back the count of another question.

- **Third task, the fixes of 2026-12-26 (PR #64):** one small keyboard fault, fixed with a test; nothing found in what
  students may see, message saving, limits, logs or the new link display.
- **Fourth task, the numbers of v1.2.0 (2026-12-27):** recalculated every new number from the saved files. All were right; one
  English label on the start page named the wrong measure, and is fixed.

### 8. Fact checker (2026-12-24)
- **Task:** check the case study and both READMEs against the saved results, the code and the journal,
  without having written them. Read-only.
- **Result:** about 170 statements checked. The English and Turkish README agree in every number, and all
  19 links of the case study work. Three imprecise sentences were real and are corrected in PR #52.
- **One finding was wrong:** it reported that the label scores 65.0% and 76.3% have no source. The lead
  recomputed both from the saved labels (26/40 and 29/38), and they are right. The text did not say how
  they were computed; now it does.

### 9 and 10. Answer judges (2026-12-24)
- **Task:** the first check of whether the answers are correct, the weakest point named by agent 4. Each
  judge read 77 saved answers on the development set next to the official documents and marked each one
  right or wrong, with a quote as the reason.
- **How:** both had the same packet, did not see each other's marks, and were not told which answers had
  been sent automatically. No locked ticket was used. No model of the project was called.
- **Result:** the judges often disagreed, so neither is enough alone. The lead read the disputed cases.
- **Mistake found:** judge B supported one mark with a sentence that is not in the documents. The lead
  checked the quotes; the conclusion was still right.
- **Second round (2026-12-25):** the maintainer left the decision to the lead. The same two judges read all 95
  automatic answers of v1.0.0 and of the corrected documents, shuffled and without the version. Judge A called
  16 wrong, judge B 21, and they agree on 10.
- **Published number:** 6 of 45 wrong in v1.0.0 and 6 of 50 after the corrections, decided by the lead. Checked
  by AI models only, not by a person ([verdicts](../../eval/answer_correctness_dev.json)).
- **Mistake by the lead, corrected:** its first decisions were milder than the day before for two answers. It
  applied the stricter reading to both versions; this made the new version look worse, not better.
- **Third round (2026-12-26):** 50 answers of the version before and 50 of v1.1.0, mixed. Judge A called 7 and 4
  wrong, judge B 10 and 2, the lead 7 and 3 ([verdicts](../../eval/answer_correctness_dev_2026-12-26.json)).
- **Fourth round (2026-12-27):** the 84 automatic answers to 240 newer tickets, without labels. Judge A called 8 wrong,
  judge B 7, and they agree on 3. The lead decided the 12 without seeing which judge said what: 6 are wrong
  ([verdicts](../../eval/answer_correctness_extra_2026-12-27.json)).

### 11 to 15. Is everything really working? (2026-12-26)
- **Task:** five read-only checks by agents that had not built the part they checked.
- **11, live site:** 7 test tickets, 2 failed sends, every page on two screen sizes. Found the lost message, the
  missing sources in "Taleplerim", a wrong link, and seven small things.
- **12, fresh copy:** cloned the public repository and followed the README: all tests, browser tests and the
  Docker image worked. Four setup or log problems of medium weight.
- **13, models:** names, limits and shutdown dates from Google's pages. A retired model would have stopped the chain.
- **14, numbers:** about 200 claims in the documents. Every score was right; 25 descriptions were wrong or unclear.
- **15, bugs:** one real race in the staff console; one doubt could not be proven and is a known gap.
- **How it was checked:** the lead repeated each finding in code, wrote a failing test first where code changed, and
  repeated the lost question with the real models: it was answered there, so the agent's guess about the question
  was not confirmed, but the lost message was real.

### 16 to 25. 400 new tickets (2026-12-26)
- **Writers:** 80 tickets each on accounts and IT, registration and records, money and other, campus life, and hard or
  sensitive cases, after looking on the web at what students ask.
- **Second labellers:** got only the text, in mixed order with neutral numbers, and the rulebook.
- **Judges:** decided the 202 tickets with a difference. They saw two answers named A and B in random order.
- **How it was checked:** scripts for form, near-copies and personal data; agreement measured per field (ADR 0029). The lead
  did not read the locked part. No person has checked these labels yet.

### Lead, 2026-12-26
- **Fewer wrong answers:** wrote the "last check" in the answer prompt, tested it, and kept it by a rule fixed
  before the run (journal, 2026-12-26).
- **Demo video:** recorded on the live site with a script; both live answers were compared with the documents.

### 26 to 32. A more helpful version (2026-12-28 to 31, branch `feat/help-first`, PR #69, not released)
- **26 and 27, documents:** 11 new topics and 3 new sections in both languages. Sonnet wrote IT, library and campus, Neon the academic
  part. A script found all 90 quotes word for word on the saved official pages. Luna checked the sentences around them: 5
  corrections, one serious (master's and doctoral students do not get a military postponement automatically).
- **28 and 29, labels for the search test:** both labelled all 610 tickets again without seeing the old label. The rule for a change was fixed
  before: both name the same document, and a new section is involved. For the locked tickets the lead saw only counts.
- **30, review and test questions:** three reviews of the branch: the new instructions with the quote check, the general answers, and the
  wider search. No way around the safety checks was found; the faults it did find were fixed, tests first. It also wrote the 82
  messages of the `general` practice set.
- **31 and 32, blind comparisons:** two rounds on the development tickets (2026-12-28 and 29) and two on `extra` (2026-12-31, a fresh judge
  for each part). In every round the lead kept the key and counted with a script.
- **Result:** more helpful, but with more wrong claims, so by a rule set before the last result it is not live (journal, 2026-12-31).

### Lead, 2026-12-28 to 31
- **Live site:** found that 4 of 5 test questions got no answer from the busy models, and fixed it (PR #67, #68; ADR 0030, 0031).
- **v1.2.1 (PR #70):** the quote check hid correct answers of the second live model. Found while measuring, taken out of the draft branch
  and released on its own.
- **Mistakes:** the first instruction for the new version asked for "usually" and "most often", so guesses read like facts; the blind judges
  showed it. The first three test requests to the course catalogue were sent before reading its rule of 10 seconds between
  requests. Two waiting scripts blocked each other for 12 minutes.

## Before the team
Until 2026-12-23 one assistant at a time worked with the maintainer, mostly Claude Code with Claude
Opus 5.5. Most commits name it in a `Co-Authored-By` line. What was done and why is in
[journal.md](journal.md), and the rules the assistant works under are in ADR 0011.

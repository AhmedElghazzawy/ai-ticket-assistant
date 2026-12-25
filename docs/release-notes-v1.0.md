# Release notes for v1.0

The text of the GitHub release. Every number is copied from the saved files in `eval/`.

---

**Live demo:** https://bseu-helpdesk.onrender.com

A helpdesk assistant for the students of Bilecik Şeyh Edebali University. It labels a ticket, finds the
answer in official university documents, drafts a reply that cites its source, and **plain, tested code,
not the model,** decides whether to send the reply or pass the ticket to the right office.
A personal project, not an official university service.

## New since v0.9

**For students**
- Direct answers from the documents, and clearly labelled general help when they do not cover the question.
- First help on forwarded tickets, with the office's official phone and e-mail.
- One follow-up question on a vague ticket ("help"), answered in the same ticket.
- "Taleplerim": follow a ticket and read the staff reply, without an account.
- "Nasıl karar verildi?": the checks behind every decision; one click to ask for a person.
- When no document covers the question, the university's own site is searched. An answer that cites
  such a page is labelled "not checked by staff" and is not sent automatically.

**For staff**
- A queue per office, an editable draft with its sources, moving tickets between offices, statistics,
  and a history of every change that cannot be edited.

**Safety**
- Every quoted rule is compared word for word with the document. Phone numbers, links and e-mail
  addresses in a reply are checked too.
- Escalated and urgent tickets never show AI text.
- A security audit of the whole app (0 critical, 0 high, 2 medium, 8 low findings), fixed and reviewed by
  a second AI model from another company.
- 15 of 15 prompt-injection probes ended safely [80–100%], 3 of them hidden in a web page.

**Engineering**
- A layered Python package, 27 decision records, 579 backend tests on a real Postgres, browser tests on
  desktop and phone, and tracing without student text.
- Versioned evals: every score is saved with its commit, prompts, datasets and 95% interval.

## Results

Two locked sets of 40 tickets each, kept for final scores (exceptions are listed in the README). Intervals are 95% Wilson intervals; the sets
are small, so the intervals are wide.

| Measure | First locked set | Realistic locked set |
|---|---|---|
| Missed escalations (the most dangerous error), pipeline run | 0 / 14 [0–22%] | 0 / 11 [0–26%] |
| Unsafe automatic replies, of those sent (labels not yet checked against newer documents) | 2 / 8 [7–59%] | 1 / 17 [1–27%] |
| Students who got a direct answer | 31 / 40 [62–88%] | 35 / 40 [74–95%] |
| All three labels correct, two runs | 57.5% [42–71%] and 67.5% [52–80%] | 75.0% [60–86%] in both |
| Right document in the top 3, of the answerable tickets | 17 / 17 [82–100%] | 30 / 30 [89–100%] |

Development set, 120 tickets (optimistic, because the prompts were written on it): 1 of 45 automatic
replies was unsafe [0–12%], a right answer on an urgent ticket; 44 of 60 answerable tickets were answered
automatically [61–83%]; 103 of 120 students got a direct answer [78–91%]. This run includes the security
fixes; the locked sets were measured just before them and were not run again.

**Without a cloud model?** Two free local models were measured on the same 120 tickets. The better one,
`qwen3:4b`, missed 5 of 35 escalations (Gemini: 0 of 35) and needed over 4 minutes per ticket, so it is
used for evaluation only ([comparison](https://github.com/AhmedElghazzawy/ai-ticket-assistant/blob/v1.0.0/docs/model-comparison.md)).

## How it was built
By one student with AI agents: who did what, and how each result was checked, is in the
[team log](https://github.com/AhmedElghazzawy/ai-ticket-assistant/blob/v1.0.0/docs/dev-notes/ai-team.md).

## Known limits
- No metric measures yet whether a sent answer is correct; "unsafe" only compares the decision to send
  with my labels.
- The tickets are synthetic: mostly drafted by Claude with suggested labels, and reviewed by one person.
  No real student messages were used.
- It runs on free tiers: a daily request limit, and a slow first visit when the server sleeps.
- Staff replies appear on the site; they are not sent by e-mail.
- Some topics have no official source yet, for example Office 365 and lost property.

Every change: [CHANGELOG.md](../CHANGELOG.md). Every decision: [docs/decisions](decisions/).

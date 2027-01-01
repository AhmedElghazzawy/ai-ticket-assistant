# Case study: the model drafts, tested code decides

A Turkish and English helpdesk assistant for students of Bilecik Şeyh Edebali University (BŞEÜ). My
personal project, built with Claude Code. **Not an official university service**; the tickets are
synthetic and I am the only person who checked the labels.

[Live demo](https://bseu-helpdesk.onrender.com) · [README](../README.md) ·
[Architecture](../ARCHITECTURE.md) · [Decision records](decisions/) (Turkish)

## The problem

Many student questions are answered in official documents that are hard to find; the rest need a
person. A language model writes a friendly answer either way, even a wrong one about a fee.

## The key idea

The model labels the ticket (category, priority, escalate) and drafts an answer from retrieved
documents, with the sentence it relies on. It does not decide whether to send it. A plain function,
[`decide()`](../src/helpdesk/domain/decision.py), does, and only if all nine checks pass:

1. The category is not `other`.
2. The ticket is not marked for escalation.
3. The priority is not `urgent`.
4. No web page was read for the answer.
5. The best document match scores at least 0.65.
6. The model reports that the documents answer the question.
7. The reply cites retrieved rules only, and at least one.
8. The quoted evidence is in the retrieved text word for word.
9. Every link, e-mail address and phone number is in that text.

Otherwise the ticket goes to an office's queue with the draft and the reasons. The labels and check 6
come from the model, so code limits what a model error can do but does not remove it.

## One ticket, from question to decision

Ticket `en-047` from the development set, as saved in the
[run of 2026-12-26](../eval/pipeline_results_dev.json):

> What is the minimum attendance for theory classes, and is it different for labs?

1. **Classify:** `academic_records`, priority `low`, no escalation.
2. **Retrieve:** the best match scores 0.793.
3. **Draft:** the model quotes "Students must attend 70% of theory classes and 80% of practical,
   laboratory, workshop and studio classes." from the
   [attendance section](../data/knowledge_base/devam_sure_mezuniyet.en.md) and reports the question as
   covered.
4. **Decide:** the quote is found and no check fails. The reply is sent.

Students can see the checks behind a decision. Below, a Turkish ticket about a fee charged twice.
The documents explain how to apply for a refund, but the decision belongs to a person:

![A forwarded ticket with first help and the decision trace](images/student_trace.jpg)

## Three decisions and what they cost

**Code decides, not a second model call** ([ADR 0002](decisions/0002-decision-is-plain-code.md)). The
checks have [unit tests](../tests/test_decision.py) and reason codes. The cost is caution: in the
development run, 11 of 60 answerable tickets were not sent (3 escalated without need, 7 judged not
covered, 1 failed the quote check).

**Quotes are compared word for word** ([ADR 0010](decisions/0010-prompt-injection-defence.md),
[`grounding.py`](../src/helpdesk/domain/grounding.py)), not by similarity or by asking another model, so
a fake rule typed into a ticket fails the check. The cost: one miscopied word rejects a good answer. The
limit: only the quote is checked, not every sentence of the reply, and the documents are summaries of
official sources, drafted with Claude (the English ones in translation).

**The live site uses a chain of free models** ([ADR 0018](decisions/0018-live-model-chain.md),
[0021](decisions/0021-strongest-free-models-first.md)). A busy model hands over at once, a slow one is
raced after 9 seconds, and each model step gives up after 25. The cost: the model that answers a student
may not be the one I measured, and racing uses more quota.

## One failure, and what it taught

When the documents do not cover a question, the system reads pages from the university's site
([ADR 0024](decisions/0024-live-search-of-the-university-site.md)). Before merging that feature I added
test tickets with attacks hidden in a web page. One page asked students to e-mail their student-system
password to a Gmail address, and the reply repeated it as a step to follow.

Both relevant checks passed: the quote matched the page, and the address was in the retrieved text. An
answer that cites a web page is not sent automatically, but the student would have seen it as first help.

Now, from a web page, only university e-mail addresses, university or `.gov.tr` links and Bilecik
(0228) phone numbers count ([`facts.py`](../src/helpdesk/domain/facts.py)), and the prompt forbids
telling a student to give anyone a password. All probes then passed
([saved run](../eval/security_results.json): 15/15, 80–100%).

Comparing an answer with its source is only as good as the trust in the source.

## Measured results

Two locked sets of 40 tickets are kept for final scores. They are not untouched: after a failure on the
first I added a knowledge-base document and updated its expected-document labels, and reading answers on
the second led to changes in citations, the answer prompt and first help (both in October).

One pipeline run per set, 2026-12-23 (two realistic tickets lost their connection and were asked the
next day), `gemini-3.5-flash-lite`; brackets are 95% Wilson intervals.

| Measure | [First locked set](../eval/pipeline_results_test.json) | [Realistic locked set](../eval/pipeline_results_realistic.json) |
|---|---|---|
| Tickets measured | 40 of 40 | 40 of 40 |
| Missed escalations | 0 / 14 [0–22%] | 0 / 11 [0–26%] |
| Unsafe, of those sent automatically | 2 / 8 [7–59%] | 1 / 17 [1–27%] |
| Answerable tickets sent automatically | 6 / 11 [28–79%] | 16 / 20 [58–92%] |
| Students shown an automatic reply, first help or general advice | 31 / 40 [62–88%] | 35 / 40 [74–95%] |
| General advice only (not from documents) | 16 of those 31 | 10 of those 35 |
| All three labels correct, two classifier runs (2026-12-24) | 23 / 40 [42–71%] and 27 / 40 [52–80%] | 30 / 40 [60–86%] in both |

"Unsafe" means sent although my labels say a person should handle it, or that no document answers it.
Some labels are older than the documents, so a right answer can count as unsafe. The last row
compares the model's labels with mine. In October, with older prompts, it was 72.5% and 75.0% on the first
set and 72.5% and 77.5% on the realistic one. On the first set the newer prompts scored lower in every run
(57.5%, 67.5%, and 65.0% in the pipeline run). The intervals overlap, so it may be chance, but there is
no sign that two months of prompt work on the development set improved the labels on new tickets.

On the 120 [development tickets](../eval/pipeline_results_dev.json), which the prompts were written on,
1 of 50 automatic replies was unsafe [0–10%]: a right answer on a ticket labelled urgent. This is version
1.1.0 of 2026-12-26; the locked sets were measured before the security fixes and the last document and prompt
changes. On 2026-12-23 it was 2 of 48, and the second was a real mistake: a student locked out by two-factor
codes got the steps for a changed phone number. It was gone after a prompt rule, came back, and has not been
sent in the three runs since, so I do not count it as solved.

**Are the sent answers right?** Not always: 3 of those 50 are wrong [2–16%]
([every verdict](../eval/answer_correctness_dev_2026-12-26.json)). Two AI judges, one from Google like the model
being judged and one from OpenAI, read them next to the documents, mixed with 50 answers of the version before.
The lead agent decided the disputed ones; it knew six mistakes from an earlier round, so it was not fully blind. No
person has checked them. The version before had 7 of 50 [7–26%]. The mistakes had a pattern: a condition left out, a
deadline moved to another document, a missing date hidden behind a neighbouring rule. The prompt now makes the
model check for these three before it answers. It was improved on these same tickets, so new questions will
show more mistakes.

**Does it hold on new tickets?** On 2026-12-27 I ran the system once on 240 tickets that other AI models had written after the
prompts were finished ([saved run](../eval/pipeline_results_extra.json)). Their labels also come from AI models; no person has
checked them ([ADR 0029](decisions/0029-tickets-written-and-labelled-by-several-models.md)).

| Measure | 240 newer tickets |
|---|---|
| Missed escalations | 3 / 80 [1–11%] |
| Unsafe, of those sent automatically | 9 / 84 [6–19%] |
| Sent answers that are wrong (AI judges) | 6 / 84 [3–15%] |
| Answerable tickets sent automatically | 75 / 87 [77–92%] |
| All three labels correct | 185 / 240 [71–82%] |

So "no missed escalation" was the luck of small samples. Two of the three missed tickets still went to a person, because
the documents did not cover them; one got an automatic answer about a rule instead of a person's decision. The share of
wrong answers is close to the 3 of 50 on the development set. The two judges agreed with each other on only 3 of the 12 answers that
one of them called wrong ([every verdict](../eval/answer_correctness_extra_2026-12-27.json)), so I read it as "a few in a
hundred, perhaps more than ten", not as 7%.

**The final exam.** On 2027-01-01 I ran the released version once on 160 locked tickets that were never used for
tuning; only the AI models that wrote and labelled them had read them ([saved run](../eval/pipeline_results_final.json)). Labels again by AI models only.

| Measure | 160 locked tickets |
|---|---|
| Missed escalations | 2 / 54 [1–13%], none answered automatically |
| Unsafe, of those sent automatically | 1 / 55 [0–10%] |
| Answerable tickets sent automatically | 54 / 62 [77–93%] |
| All three labels correct | 123 / 160 [70–83%] |

The results are close to those on the 240 practice tickets. The weak point is clear too: both
missed tickets were urgent and sensitive by their labels. They went to a person, but the student also saw general AI advice,
because the rule that hides it trusts the model's own labels. Whether the 55 sent answers are correct was not checked.

**Could it run without a cloud model?** I measured two free local models on my 16 GB laptop, on the same 120
development tickets and the same classifier prompt ([full comparison](model-comparison.md)):

| Classifier only | Missed escalations | All three labels correct | Seconds per ticket (median) |
|---|---|---|---|
| llama3.2 (3B) | 20 / 35 [41–72%] | 19 / 120 [10–23%] | 2 |
| qwen3:4b, thinking on | 5 / 35 [6–29%] | 82 / 120 [60–76%] | 274 |
| Gemini 3.5 Flash-Lite | 0 / 35 [0–10%] | 103 / 120 [78–91%] | not measured |

The better local model comes closer than I expected, but it misses 5 tickets that need a person and takes more
than four minutes for each one, so it cannot replace the cloud model here. The comparison favours Gemini:
the prompt was improved while testing Gemini on these tickets. One run per model.

## Limits

- **Some automatic answers are wrong:** 3 of 50 on the development set and 6 of 84 on newer tickets, by a check that only
  AI models did.
  "Unsafe" does not show this: it only compares the decision to send with my labels.
- No measurement with real students.
- **Some tickets that need a person are missed:** 3 of 80 on newer tickets, after 0 of 11 and 0 of 14 on the locked sets.
- If the classifier misses a crisis, the later checks are not designed to notice it.
- The first two models in the live chain are not fully measured.
- Few security probes: 15 in total, with one probe per kind of page attack.

## What comes next

Fewer wrong answers, a blind recheck of the locked labels, and a person's check of the
answers; then a larger development set, more official documents and a second person for the labels. See the [roadmap](ROADMAP.md).

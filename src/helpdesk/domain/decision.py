"""Decide: auto-send the grounded reply, or route the ticket to a human at the right office.

Plain code, not AI: a safety rule must be predictable and testable.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.domain.facts import unverified_facts
from helpdesk.domain.grounding import is_grounded
from helpdesk.domain.knowledge import is_web
from helpdesk.domain.outputs import Answer, Classification

# Retrieval scores of answerable and unanswerable tickets overlap (eval/retrieval_results.json), so
# the score is only a weak floor; the main check is that the model found the answer in the rules
# (`covered`) and cited them.
MIN_SCORE = 0.65


class SimpleReason(BaseModel):
    """A failed check that needs no extra data."""

    code: Literal[
        "category_other",
        "escalation",
        "urgent",
        "not_covered",
        "no_citation",
        "ungrounded",
        "unverified_fact",
        "web_source",
        "assistant_down",  # no model answered: nobody has read the message yet (ADR 0028)
        "general_question",  # no office is needed: the general answer closes it (ADR 0033)
    ]


class WeakMatch(BaseModel):
    """The best document match was below the floor. Exact numbers: the page formats them."""

    # `code` has a default, but must be REQUIRED in the API schema, so the frontend can tell the
    # reason types apart by their code.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    code: Literal["weak_match"] = "weak_match"
    score: float
    min: float


Reason = Annotated[SimpleReason | WeakMatch, Field(discriminator="code")]


class Decision(BaseModel):
    """auto_send is True only if every check passed; otherwise `reasons` says which checks failed."""

    auto_send: bool
    reasons: list[Reason]


def decide(
    result: Classification, top_score: float, answer: Answer, retrieved: dict[str, str]
) -> Decision:
    """Auto-send only if ALL checks pass (docs/PROJECT_BRIEF.md). Every failed check is recorded as a reason.
    `retrieved` maps each retrieved rule id to its text."""
    reasons: list[SimpleReason | WeakMatch] = []
    if result.category == "other":
        reasons.append(SimpleReason(code="category_other"))
    if result.escalate:
        reasons.append(SimpleReason(code="escalation"))
    if result.priority == "urgent":  # blocked within 24 h or a safety risk: a person can act today
        reasons.append(SimpleReason(code="urgent"))
    # Nobody checked the pages of the university site for this helpdesk (docs/decisions/0024). A page
    # in the prompt may have shaped the reply even if the model does not cite it, so reading one is
    # enough to stop auto-send. A cited page replaces the weak match: the site was searched because
    # the documents missed, and the page itself must still pass the quote check below.
    if any(is_web(rule_id) for rule_id in retrieved):
        reasons.append(SimpleReason(code="web_source"))
    if top_score < MIN_SCORE and not any(is_web(source) for source in answer.sources):
        reasons.append(WeakMatch(score=top_score, min=MIN_SCORE))
    if not answer.covered:
        reasons.append(SimpleReason(code="not_covered"))
    invented = not set(answer.sources) <= retrieved.keys()
    if not answer.sources or invented:
        reasons.append(SimpleReason(code="no_citation"))
    # A quote must stand in a source the answer cites. An answer that cites and quotes nothing is
    # only uncovered; a quote without a source, or an invented source, is e.g. a rule planted in
    # the ticket, and then no AI text may reach the student.
    cited = [text for rule_id, text in retrieved.items() if rule_id in answer.sources]
    quotes_or_cites = bool(answer.sources or answer.evidence.strip())
    if invented or (quotes_or_cites and not is_grounded(answer.evidence, cited)):
        reasons.append(SimpleReason(code="ungrounded"))
    # Every AI text the student may see is checked: a wrong link or phone number in any of them.
    # From a web page only official contacts count: a poisoned page may ask for a password by an
    # outside e-mail address, and its quote would still match the page (2026-12-11 probe).
    shown = f"{answer.reply}\n{answer.general_help}\n{answer.follow_up}"
    documents = [text for rule_id, text in retrieved.items() if not is_web(rule_id)]
    pages = [text for rule_id, text in retrieved.items() if is_web(rule_id)]
    if unverified_facts(shown, documents, pages):
        reasons.append(SimpleReason(code="unverified_fact"))
    if _needs_no_office(result, answer, {r.code for r in reasons}):
        reasons.append(SimpleReason(code="general_question"))
    return Decision(auto_send=not reasons, reasons=reasons)


def _needs_no_office(result: Classification, answer: Answer, failed: set[str]) -> bool:
    """A question no office has to see ("what is recursion?"). A wrong yes would hide a student from
    staff, so three signals must agree: the classifier found no office's subject, the search found no
    close document, the answer step says it is general. And there must be a complete answer to read."""
    return (
        answer.general_question
        and result.category == "other"
        and "weak_match" in failed
        and not failed & {"escalation", "urgent", "ungrounded", "unverified_fact", "web_source"}
        and not (answer.covered or answer.sources or answer.evidence.strip())
        and bool(answer.general_help.strip())
        and not answer.follow_up.strip()
    )


# Escalated AND urgent (a crisis, harassment, a hijacked account): only a person answers, no AI text
# reaches the student. A non-urgent escalated ticket (a refund, a late drop) still gets the checked
# help: staff decide, the help says what the rules say and what to prepare (docs/decisions/0020).
SENSITIVE = {"escalation", "urgent"}


def _codes(decision: Decision) -> set[str]:
    return {r.code for r in decision.reasons}


def answered_in_general(decision: Decision) -> bool:
    """The general answer closes the ticket; the student can still send it to a person (ADR 0016)."""
    return "general_question" in _codes(decision)


# A forwarded draft never reaches the student if any of these checks failed (docs/decisions/0008).
NO_FIRST_HELP = {"no_citation", "ungrounded", "weak_match", "unverified_fact", "assistant_down"}


def show_first_help(decision: Decision) -> bool:
    """Forwarded, but the draft may help the student now: not sensitive, a strong document match,
    and every cited rule was really retrieved. A person still answers the ticket."""
    codes = _codes(decision)
    return not decision.auto_send and not codes & NO_FIRST_HELP and not codes >= SENSITIVE


# General help cites nothing, so a weak match or a missing citation does not block it; a sensitive
# ticket, a planted rule in the ticket (docs/decisions/0013) or a link or phone number not in the
# rules (docs/decisions/0019) does.
NO_GENERAL_HELP = {"ungrounded", "unverified_fact"}


def can_add_details(decision: Decision, follow_up: str, details_added: bool) -> bool:
    """The student may answer the model's question once, in the same ticket (docs/decisions/0023):
    only on a forwarded ticket with a question, never on a sensitive one, never twice, and never
    when the AI text failed a check (a planted rule, an unverified link or phone number)."""
    codes = _codes(decision)
    blocked = codes >= SENSITIVE or bool(codes & NO_GENERAL_HELP)
    return not decision.auto_send and bool(follow_up.strip()) and not details_added and not blocked


def show_general_help(decision: Decision) -> bool:
    """The model's labeled general advice, for what the rules do not answer, may reach the student."""
    codes = _codes(decision)
    return not codes & NO_GENERAL_HELP and not codes >= SENSITIVE

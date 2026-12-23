"""Compare the models on the dev tickets from the results already saved in eval/. No model calls.

Run: make compare-models   (writes docs/model-comparison.md)

Every saved classifier result of the dev set is found by itself, so a new model or a repeated run
needs no change here. Only results made with today's prompt and today's tickets are compared; an
older prompt is shown apart, and other tickets are left out by name.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from helpdesk.core.paths import EVAL_DIR, ROOT
from helpdesk.domain.tickets import TICKETS_PATH, Ticket, load_tickets
from helpdesk.evals.classifier import FIELDS
from helpdesk.evals.report import file_hash, prompt_hashes
from helpdesk.evals.stats import wilson_interval

REPORT_PATH = ROOT / "docs" / "model-comparison.md"


@dataclass(frozen=True)
class Measured:
    """One saved run, reduced to what the comparison needs."""

    model: str
    source: str  # the result file
    date: str
    prompt: str | None  # hash of the classifier prompt; None in the oldest files
    dataset: str | None  # hash of the dev tickets
    labels: dict[str, dict[str, Any]]  # ticket id -> the model's labels (valid answers only)
    fields: tuple[str, ...] = FIELDS  # the labels this file really has for every answer
    asked: frozenset[str] | None = None  # None: not saved, so the whole set counts as asked
    seconds: tuple[float, float] | None = None  # median and p95 per ticket
    note: str = ""


def from_classifier(path: Path) -> Measured | None:
    """A result of the classifier eval (run 1), or None if it is not about the dev tickets."""
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved.get("dataset", "dev") != "dev":
        return None
    run = saved.get("run", {})
    first = saved["attempts"][0] if saved.get("attempts") else None
    timed = first is not None and first["seconds_median"] is not None
    return Measured(
        model=f"{saved['model']} (thinking {saved['thinking_level']})",
        source=path.name,
        date=saved["date"][:10],
        prompt=run.get("prompts", {}).get("classifier"),
        dataset=run.get("datasets", {}).get("dev"),
        labels=saved["predictions"][0],
        asked=frozenset(first["seconds"]) if first else None,
        seconds=(first["seconds_median"], first["seconds_p95"]) if first and timed else None,
    )


def from_pipeline(path: Path) -> Measured:
    """A result of the pipeline eval, which uses the same classifier. `escalate` is known for every
    row: decide() records the reason "escalation" exactly when the model escalated. The other
    labels count only if every row has them: a part of the tickets is not a random sample."""
    saved = json.loads(path.read_text(encoding="utf-8"))
    rows = saved["rows"]
    labels: dict[str, dict[str, Any]] = {}
    for row in rows:
        escalate = any(reason["code"] == "escalation" for reason in row["reasons"])
        full = row.get("model_labels", {"escalate": escalate})
        if full["escalate"] != escalate:
            raise ValueError(f"{path.name}, {row['id']}: model_labels and reasons disagree")
        labels[row["id"]] = full
    complete = sum("model_labels" in row for row in rows)
    all_saved = complete == len(rows)
    return Measured(
        model=f"{saved['run']['model']} (pipeline eval)",
        source=path.name,
        date=saved["run"]["date"][:10],
        prompt=saved["run"]["prompts"]["classifier"],
        dataset=saved["run"]["datasets"].get("dev"),
        labels=labels,
        fields=FIELDS if all_saved else ("escalate",),
        note=""
        if all_saved
        else f"category and priority were saved for only {complete} of {len(rows)} tickets, not a"
        " random part, so they are not scored; escalate comes from the saved decision reasons",
    )


def load_all(folder: Path) -> list[Measured]:
    found = [from_classifier(path) for path in sorted(folder.glob("results_*.json"))]
    pipelines = [
        from_pipeline(path)
        for path in sorted(folder.glob("pipeline_results_dev*.json"))
        if not path.name.endswith(".partial.json")
    ]
    return [result for result in found if result is not None] + pipelines


def rate(count: int, n: int) -> str:
    """e.g. "3/35 = 8.6% [3%–22%]": never a percentage without its sample size and 95% interval."""
    if n == 0:
        return "no such ticket"
    low, high = wilson_interval(count, n)
    return f"{count}/{n} = {count / n:.1%} [{low:.0%}–{high:.0%}]"


@dataclass(frozen=True)
class Scores:
    """Counts over every ticket that was asked: a ticket without a valid answer is a wrong one."""

    asked: int
    valid: int
    must_escalate: int
    missed: int  # a person was needed, and the model did not say so (or did not answer)
    missed_unanswered: int
    over: int
    correct: dict[str, int]


def count(result: Measured, tickets: list[Ticket]) -> Scores:
    asked = [t for t in tickets if result.asked is None or t.id in result.asked]
    must = [t for t in asked if t.escalate]

    def right(ticket: Ticket, *fields: str) -> bool:
        answer = result.labels.get(ticket.id)
        return answer is not None and all(answer[f] == getattr(ticket, f) for f in fields)

    correct = {f: sum(right(t, f) for t in asked) for f in result.fields}
    if set(FIELDS) <= set(result.fields):
        correct["all_three"] = sum(right(t, *FIELDS) for t in asked)
    return Scores(
        asked=len(asked),
        valid=sum(t.id in result.labels for t in asked),
        must_escalate=len(must),
        missed=sum(not right(t, "escalate") for t in must),
        missed_unanswered=sum(t.id not in result.labels for t in must),
        over=sum(
            t.id in result.labels and result.labels[t.id]["escalate"]
            for t in asked
            if not t.escalate
        ),
        correct=correct,
    )


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(line) + " |" for line in [header, ["---"] * len(header), *rows]] + [
        ""
    ]


def score_tables(results: list[Measured], tickets: list[Ticket]) -> list[str]:
    """Escalation first (the dangerous error), then the labels, then the speed."""
    scored = [(result, count(result, tickets)) for result in results]

    def rows(cells: Callable[[Measured, Scores], list[str]]) -> list[list[str]]:
        return [[r.model, str(s.asked), str(s.valid), *cells(r, s)] for r, s in scored]

    def missed(s: Scores) -> str:
        unanswered = f"; {s.missed_unanswered} without an answer" if s.missed_unanswered else ""
        return f"**{rate(s.missed, s.must_escalate)}**{unanswered}"

    def label(s: Scores, name: str) -> str:
        return rate(s.correct[name], s.asked) if name in s.correct else "not saved"

    lines = table(
        ["Model", "Asked", "Valid answers", "Missed escalations", "Over-escalations"],
        rows(lambda _r, s: [missed(s), rate(s.over, s.asked - s.must_escalate)]),
    )
    lines += table(
        ["Model", "Asked", "Valid answers", "Category", "Priority", "Escalate", "All three"],
        rows(lambda _r, s: [label(s, name) for name in (*FIELDS, "all_three")]),
    )
    lines += table(
        [
            "Model",
            "Asked",
            "Valid answers",
            "Seconds per ticket, median",
            "p95",
            "Measured",
            "File",
        ],
        rows(
            lambda r, _s: [
                *([f"{value:.1f}" for value in r.seconds] if r.seconds else ["not saved"] * 2),
                r.date,
                f"`{r.source}`",
            ]
        ),
    )
    for result, scores in scored:
        if result.note:
            lines.append(f"- `{result.source}`: {result.note}.")
        if scores.asked < len(tickets):
            lines.append(
                f"- `{result.source}`: an incomplete run, only {scores.asked} of {len(tickets)}"
                " tickets were asked, so compare it with care."
            )
        if result.asked is None and scores.valid < scores.asked:
            lines.append(
                f"- `{result.source}`: no answer was saved for {scores.asked - scores.valid} of"
                f" {scores.asked} tickets; the file does not say why, so that counts as wrong."
            )
    return [*lines, ""]


HOW_TO_READ = """## How to read this
- **Missed escalation:** the ticket needs a person and the model did not say so. This is the
  dangerous error, so it comes first. Its sample is only the tickets that must be escalated.
- **Over-escalation:** a person gets a ticket that did not need one. Safe, but costs staff time.
- **No valid answer counts as wrong** in every column, and as a missed escalation if the ticket
  needed a person. It is not an over-escalation; the "Valid answers" column shows how many there are.
- Brackets are Wilson 95% intervals. If two intervals overlap a lot, this data does not show which
  model is better.

## Limits
- These are the **dev** tickets. The prompt was improved while testing Gemini on them, which favours
  Gemini. A fair final score needs tickets that no model was tuned on.
- One run per ticket is compared; the models are random, so a second run would give other numbers.
- One person labelled the tickets, and many tickets are synthetic (written with AI help).
- The local models are small, compressed builds (see `quantization` in each file) with their own
  default sampling. Ollama forces the JSON shape but, unlike Gemini, they are not told the field
  descriptions of the schema; the prompt is the same.
- Seconds are not a like-for-like race: local models ran on one laptop, Gemini on Google's servers
  over the internet, with retries included.
- This measures only the classifier, not retrieval, the written answer or the auto-send decision.
"""


def report(results: list[Measured], tickets: list[Ticket], prompt: str, dataset: str) -> str:
    """The whole report. Never any ticket text: only counts, model names and file names."""
    other_tickets = [r for r in results if r.dataset != dataset]
    same_tickets = [r for r in results if r.dataset == dataset]
    fair = [r for r in same_tickets if r.prompt == prompt]
    older = [r for r in same_tickets if r.prompt != prompt]
    lines = [
        "# Model comparison: ticket classifier, dev set",
        "",
        "Written by `make compare-models` from the results saved in `eval/`; do not edit by hand.",
        f"{len(tickets)} dev tickets (`{dataset}`), {sum(t.escalate for t in tickets)} of which must be escalated.",
        f"Classifier prompt `{prompt}`. Why local models are measured: ADR 0027.",
        "",
        "## Same prompt, same tickets",
        "",
    ]
    lines += score_tables(fair, tickets) if fair else ["No result yet.", ""]
    if older:
        lines += [
            "## Older prompt, not directly comparable",
            "",
            "Same tickets, but the rulebook in the prompt was different. Read these numbers as",
            "background, not as a ranking against the tables above. Prompts:",
            ", ".join(f"`{r.source}`: `{r.prompt}`" for r in older) + ".",
            "",
            *score_tables(older, tickets),
        ]
    if other_tickets:
        lines += [
            "## Left out",
            "",
            "Measured on another version of the dev tickets, or too old to say which:",
            "",
            *(f"- `{r.source}` ({r.model}, {r.date})" for r in other_tickets),
            "",
        ]
    return "\n".join(lines) + "\n" + HOW_TO_READ


def main(folder: Path = EVAL_DIR, target: Path = REPORT_PATH) -> None:
    text = report(
        load_all(folder),
        load_tickets(TICKETS_PATH),
        prompt_hashes()["classifier"],
        file_hash(TICKETS_PATH),
    )
    target.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved to {target}")


if __name__ == "__main__":
    main()

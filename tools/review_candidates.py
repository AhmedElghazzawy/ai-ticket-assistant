"""Review drafted dev tickets before they join the dev set (no AI calls).

Drafts live in data/tickets/candidates.jsonl with proposed labels, the expected document and the
rulebook reason. No eval reads that file. The maintainer reviews every label; approved drafts get
"status": "approved" and are then moved into the dev set.

Run: uv run python tools/review_candidates.py check     (labels, documents, ids, near-copies)
     uv run python tools/review_candidates.py promote   (approved drafts -> dev set)
"""

import json
import re
import sys
from typing import Literal

from pydantic import ConfigDict

from helpdesk.core.paths import DATA_DIR
from helpdesk.domain.tickets import DATASETS, TICKETS_PATH, Ticket, load_tickets

CANDIDATES_PATH = TICKETS_PATH.parent / "candidates.jsonl"
EXPECTED_PATH = TICKETS_PATH.parent / "expected_docs.jsonl"
KNOWLEDGE_DIR = DATA_DIR / "knowledge_base"
# Share of words in common (Jaccard) from which a draft counts as a near-copy of a ticket.
NEAR_COPY = 0.6


class Candidate(Ticket):
    """A drafted ticket: the labels I propose, and why, until the maintainer approves them."""

    model_config = ConfigDict(extra="forbid", strict=True)

    expected_doc: str  # the document that answers it, or "none"
    why: str  # the rulebook rule behind the labels (docs/labels.md)
    status: Literal["proposed", "approved"]


def words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def near_copies(drafts: list[Candidate], tickets: list[Ticket]) -> list[tuple[str, str]]:
    """(draft id, ticket id) for every draft that shares most of its words with a ticket. Only ids
    are reported, so a locked ticket's text is never printed."""
    found = []
    for draft in drafts:
        mine = words(draft.text)
        for ticket in tickets:
            theirs = words(ticket.text)
            if len(mine & theirs) / len(mine | theirs) >= NEAR_COPY:
                found.append((draft.id, ticket.id))
    return found


def problems(drafts: list[Candidate], taken_ids: set[str], documents: set[str]) -> list[str]:
    """Ids used twice or already in a set, and expected documents that do not exist."""
    found, seen = [], set()
    for draft in drafts:
        if draft.id in seen:
            found.append(f"{draft.id}: id used twice")
        elif draft.id in taken_ids:
            found.append(f"{draft.id}: id already in a ticket set")
        seen.add(draft.id)
        if draft.expected_doc != "none" and draft.expected_doc not in documents:
            found.append(f"{draft.id}: unknown document {draft.expected_doc}")
    return found


def promote(
    drafts: list[Candidate],
) -> tuple[list[Ticket], list[dict[str, str]], list[Candidate]]:
    """The approved drafts as dev tickets and expected-document lines, and the drafts still waiting."""
    approved = [d for d in drafts if d.status == "approved"]
    tickets = [
        Ticket.model_validate(d.model_dump(include=set(Ticket.model_fields))) for d in approved
    ]
    expected = [{"id": d.id, "doc": d.expected_doc} for d in approved]
    return tickets, expected, [d for d in drafts if d.status != "approved"]


def load_candidates() -> list[Candidate]:
    lines = CANDIDATES_PATH.read_text(encoding="utf-8").splitlines()
    return [Candidate.model_validate_json(line) for line in lines if line.strip()]


def check() -> int:
    drafts = load_candidates()
    every = [t for path in DATASETS.values() for t in load_tickets(path)]
    documents = {p.name.split(".")[0] for p in KNOWLEDGE_DIR.glob("*.md")}
    found = problems(drafts, {t.id for t in every}, documents)
    found += [f"{d}: near-copy of {t}" for d, t in near_copies(drafts, every)]
    for line in found:
        print(line)
    waiting = sum(d.status == "proposed" for d in drafts)
    print(f"{len(drafts)} drafts, {waiting} waiting for review, {len(found)} problems")
    return 1 if found else 0


def write_promoted() -> None:
    tickets, expected, remaining = promote(load_candidates())
    with TICKETS_PATH.open("a", encoding="utf-8") as dev:
        # The dev file's own format: spaced JSON, Turkish letters as they are.
        dev.writelines(json.dumps(t.model_dump(), ensure_ascii=False) + "\n" for t in tickets)
    with EXPECTED_PATH.open("a", encoding="utf-8") as docs:
        docs.writelines(json.dumps(e) + "\n" for e in expected)
    CANDIDATES_PATH.write_text(
        "".join(json.dumps(d.model_dump(), ensure_ascii=False) + "\n" for d in remaining),
        encoding="utf-8",
    )
    print(f"Moved {len(tickets)} approved drafts into the dev set; {len(remaining)} still waiting.")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "promote":
        write_promoted()
    else:
        sys.exit(check())

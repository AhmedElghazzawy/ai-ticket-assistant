"""The ticket files themselves: a locked ticket must not also be a practice ticket, and every label
made by AI models must say who made it (ADR 0029). No AI calls."""

import json
import re

from helpdesk.domain.tickets import DATASETS, LOCKED, TICKETS_PATH, load_tickets

CHECKS_PATH = TICKETS_PATH.parent / "label_checks.jsonl"


def plain(text: str) -> str:
    return re.sub(r"\W+", " ", text.casefold()).strip()


def test_no_ticket_is_in_two_sets() -> None:
    # A prompt improved on a copy of a locked ticket would make the final score too good.
    seen: dict[str, str] = {}
    for path in DATASETS.values():
        for ticket in load_tickets(path):
            assert ticket.id not in seen
            assert plain(ticket.text) not in seen.values()
            seen[ticket.id] = plain(ticket.text)


def test_every_ai_label_names_two_labellers_and_a_judge_for_disputes() -> None:
    checks = [json.loads(line) for line in CHECKS_PATH.read_text(encoding="utf-8").splitlines()]
    made_by_ai = [t.id for name in ("extra", "final") for t in load_tickets(DATASETS[name])]
    assert [check["id"] for check in checks] == made_by_ai
    for check in checks:
        assert check["writer"] != check["second"]
        assert (check["third"] is None) == (not check["disputed"])
        assert check["third"] not in (check["writer"], check["second"])


def test_the_new_sets_are_half_turkish_and_cover_every_label() -> None:
    for name in ("extra", "final"):
        tickets = load_tickets(DATASETS[name])
        assert sum(t.language == "tr" for t in tickets) == len(tickets) / 2
        assert len({t.category for t in tickets}) == 7 and len({t.priority for t in tickets}) == 4
    assert "final" in LOCKED and "extra" not in LOCKED

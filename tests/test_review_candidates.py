"""Tests for the candidate-ticket review tool: drafts become dev tickets only after review."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from review_candidates import Candidate, near_copies, problems, promote  # noqa: E402

from helpdesk.domain.tickets import Ticket  # noqa: E402


def candidate(cid: str = "cand-01", **changes: object) -> Candidate:
    fields: dict[str, object] = {
        "id": cid,
        "text": "UZEM canlı derse bağlanamıyorum, sayfa sürekli yenileniyor.",
        "language": "tr",
        "category": "it_support",
        "priority": "medium",
        "escalate": False,
        "expected_doc": "bilisim_hesaplar",
        "why": "Giriş sorun değil, sistem çalışmıyor: it_support; son tarih yok: medium.",
        "status": "proposed",
    }
    return Candidate.model_validate(fields | changes)


def existing(tid: str, text: str) -> Ticket:
    return Ticket(
        id=tid, text=text, language="tr", category="it_support", priority="low", escalate=False
    )


def test_a_near_copy_of_any_set_is_flagged_by_id_only() -> None:
    # Locked tickets must not leak into the dev set, even reworded a little (ADR 0003).
    copy = candidate(text="UZEM canlı derse bağlanamıyorum, sayfa sürekli yenileniyor!")
    other = candidate("cand-02", text="Yemekhanede glutensiz menü var mı?")
    found = near_copies([copy, other], [existing("t-07", copy.text.rstrip("!"))])
    assert found == [("cand-01", "t-07")]


def test_labels_documents_and_ids_are_checked() -> None:
    rows = [
        candidate(),
        candidate("cand-01"),  # the same id twice
        candidate("tr-001"),  # an id the dev set already uses
        candidate("cand-03", expected_doc="no_such_doc"),
    ]
    found = problems(rows, taken_ids={"tr-001"}, documents={"bilisim_hesaplar"})
    assert found == [
        "cand-01: id used twice",
        "tr-001: id already in a ticket set",
        "cand-03: unknown document no_such_doc",
    ]


def test_only_approved_candidates_are_promoted() -> None:
    approved = candidate(status="approved")
    waiting = candidate("cand-02")
    tickets, expected, remaining = promote([approved, waiting])
    assert tickets == [
        Ticket(
            id="cand-01",
            text=approved.text,
            language="tr",
            category="it_support",
            priority="medium",
            escalate=False,
        )
    ]
    assert expected == [{"id": "cand-01", "doc": "bilisim_hesaplar"}]
    assert remaining == [waiting]

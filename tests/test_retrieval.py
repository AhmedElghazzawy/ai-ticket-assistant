"""The search index must match the documents; an outdated index is refused, not silently used."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from helpdesk.retrieval import search as retrieval
from helpdesk.retrieval.embeddings import DIMENSIONS
from helpdesk.retrieval.knowledge_base import load_chunks
from helpdesk.storage.db import Connection, Database

REAL_INDEX = retrieval.INDEX_PATH  # read before any test points INDEX_PATH elsewhere


def write_index(path: Path, change_text: bool) -> None:
    """A copy of the real index, optionally with one chunk's text changed (as if a document was edited)."""
    data = json.loads(REAL_INDEX.read_text(encoding="utf-8"))
    if change_text:
        data["chunks"][0]["text"] += " (edited)"
    path.write_text(json.dumps(data), encoding="utf-8")


def test_index_matching_the_documents_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(retrieval, "INDEX_PATH", tmp_path / "index.json")
    write_index(retrieval.INDEX_PATH, change_text=False)
    assert len(retrieval.load_index()) == len(load_chunks())


def test_outdated_index_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(retrieval, "INDEX_PATH", tmp_path / "index.json")
    write_index(retrieval.INDEX_PATH, change_text=True)
    with pytest.raises(RuntimeError, match="out of date"):
        retrieval.load_index()


def test_sync_copies_every_chunk_with_its_vector(db: Connection) -> None:
    assert retrieval.sync_index(db) == len(load_chunks())
    row = db.execute(
        "SELECT count(*) AS n, min(vector_dims(embedding)) AS dims FROM kb_chunks"
    ).fetchone()
    assert row == {"n": len(load_chunks()), "dims": DIMENSIONS}


def test_sync_again_changes_nothing_and_removes_deleted_chunks(db: Connection) -> None:
    retrieval.sync_index(db)
    before = db.execute("SELECT id, text, embedding::text FROM kb_chunks ORDER BY id").fetchall()
    db.execute(  # a chunk whose document section was deleted since the last sync
        "INSERT INTO kb_chunks SELECT 'gone.tr#1', doc, language, title, source, url, text,"
        " embedding FROM kb_chunks LIMIT 1"
    )
    retrieval.sync_index(db)
    after = db.execute("SELECT id, text, embedding::text FROM kb_chunks ORDER BY id").fetchall()
    assert after == before


def test_sql_search_matches_the_python_formula(db: Connection) -> None:
    # The old search: cosine similarity = dot product (vectors have length 1), best first.
    retrieval.sync_index(db)
    index = retrieval.load_index()
    query = index[5][1]  # a real chunk's vector as the "ticket"
    python = sorted(
        ((sum(x * y for x, y in zip(query, v, strict=True)), c.id) for c, v in index),
        reverse=True,
    )[:3]
    sql = retrieval.nearest(db, query, k=3)
    assert [chunk.id for _, chunk in sql] == [cid for _, cid in python]
    assert [score for score, _ in sql] == pytest.approx([s for s, _ in python], abs=1e-5)


def test_language_filter_returns_only_that_language(db: Connection) -> None:
    retrieval.sync_index(db)
    query = retrieval.load_index()[0][1]
    for language in ("tr", "en"):
        hits = retrieval.nearest(db, query, k=10, language=language)
        assert len(hits) == 10
        assert {chunk.language for _, chunk in hits} == {language}


def borrow_counter(db: Connection) -> tuple[Database, list[str]]:
    """A fake Database that records when a connection is borrowed and given back."""
    events: list[str] = []

    @contextmanager
    def database() -> Iterator[Connection]:
        events.append("borrow")
        yield db
        events.append("return")

    return database, events


def test_search_holds_no_connection_during_the_ai_call(
    db: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    retrieval.sync_index(db)
    database, events = borrow_counter(db)
    vector = retrieval.load_index()[0][1]

    def fake_embed(ticket: str) -> list[float]:
        events.append("embed")  # the slow AI call: no connection may be borrowed yet
        return vector

    monkeypatch.setattr(retrieval, "embed_query", fake_embed)
    hits = retrieval.search("ticket", database, language="tr")
    assert events == ["embed", "borrow", "return"]
    assert len(hits) == 3


def test_search_on_an_empty_knowledge_base_fails_loudly(
    db: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    database, _ = borrow_counter(db)  # never synced: kb_chunks is empty
    monkeypatch.setattr(retrieval, "embed_query", lambda ticket: [0.0] * DIMENSIONS)
    with pytest.raises(RuntimeError, match="knowledge base is empty"):
        retrieval.search("ticket", database)


def test_every_chunk_has_an_official_link() -> None:
    assert all(chunk.url.startswith("https://") for chunk in load_chunks())


def test_every_section_exists_in_turkish_and_english() -> None:
    # Search runs in the ticket's language: a section missing in one language cannot answer there.
    ids = {chunk.id for chunk in load_chunks()}
    assert {i.replace(".tr#", ".en#") for i in ids if ".tr#" in i} == {
        i for i in ids if ".en#" in i
    }


# Hybrid retrieval (ADR 0025): meaning (pgvector) and keywords (Postgres full-text), fused by rank.
def test_fusion_rewards_a_chunk_both_searches_rank_high() -> None:
    # Reciprocal rank fusion: each list gives 1 / (60 + rank); "b" is second in both lists, which
    # beats "a" (first in meaning only) and "c" (first in keywords only).
    assert retrieval.fuse([["a", "b", "d"], ["c", "b"]], k=3) == ["b", "a", "c"]


def test_fusion_breaks_ties_by_id_so_results_never_flicker() -> None:
    assert retrieval.fuse([["x", "y"], ["y", "x"]], k=2) == ["x", "y"]


def test_fusion_of_one_list_keeps_its_order() -> None:
    # A ticket whose words match nothing: the meaning search alone decides, as before.
    assert retrieval.fuse([["c", "a", "b"], []], k=2) == ["c", "a"]


def test_every_chunk_gets_keywords_stemmed_in_its_own_language(db: Connection) -> None:
    retrieval.sync_index(db)
    rows = db.execute(
        "SELECT id, tsv::text AS words FROM kb_chunks WHERE id IN"
        " ('belgeler_hesaplar.tr#1', 'belgeler_hesaplar.en#1')"
    ).fetchall()
    words = {row["id"]: row["words"] for row in rows}
    assert "'belge'" in words["belgeler_hesaplar.tr#1"]  # Turkish stemming: belgeler -> belge
    assert "'document'" in words["belgeler_hesaplar.en#1"]  # English: documents -> document


def test_keyword_search_finds_inflected_words_in_that_language_only(db: Connection) -> None:
    retrieval.sync_index(db)
    query = retrieval.load_index()[0][1]
    hits = retrieval.keyword_matches(db, query, "Diplomamı kaybettim", 5, "tr")
    assert hits and {chunk.language for _, chunk in hits} == {"tr"}
    assert all("diploma" in chunk.text.casefold() for _, chunk in hits)  # "Diplomamı" -> diploma


def test_hybrid_is_the_fusion_of_both_searches_with_cosine_scores(db: Connection) -> None:
    retrieval.sync_index(db)
    index = retrieval.load_index()
    query = index[5][1]
    text = "Diplomamı kaybettim, yenisini nasıl alırım?"
    meaning = retrieval.nearest(db, query, retrieval.CANDIDATES, "tr")
    words = retrieval.keyword_matches(db, query, text, retrieval.CANDIDATES, "tr")
    expected = retrieval.fuse([[c.id for _, c in meaning], [c.id for _, c in words]], k=3)
    hits = retrieval.hybrid(db, query, text, 3, "tr")
    assert [chunk.id for _, chunk in hits] == expected
    cosine = {c.id: s for s, c in meaning + words}
    assert [score for score, _ in hits] == [cosine[chunk.id] for _, chunk in hits]


def test_words_that_match_nothing_leave_the_meaning_search_alone(db: Connection) -> None:
    retrieval.sync_index(db)
    query = retrieval.load_index()[7][1]
    hybrid = retrieval.hybrid(db, query, "xqzv wplk", 3, "en")
    assert hybrid == retrieval.nearest(db, query, 3, "en")

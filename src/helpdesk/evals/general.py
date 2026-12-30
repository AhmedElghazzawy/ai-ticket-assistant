"""Eval of general questions (docs/decisions/0033): are they answered without staff, and does a message
that needs a person never get closed that way?

The 70 messages were written by GPT-6 Luna: 40 general, 30 that only look general. A dev set."""

import json
import time
from functools import partial
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from helpdesk.ai.gemini import GeminiProvider
from helpdesk.core.paths import DATA_DIR, EVAL_DIR, ROOT
from helpdesk.domain.decision import answered_in_general, show_first_help, show_general_help
from helpdesk.domain.records import TicketResult
from helpdesk.domain.tickets import Language
from helpdesk.evals.pipeline import WAIT_SECONDS, earlier_part, patiently, quota_used_up
from helpdesk.evals.report import replace_file, run_metadata
from helpdesk.evals.stats import wilson_interval
from helpdesk.retrieval.search import open_synced_pool
from helpdesk.retrieval.site import SiteSearch
from helpdesk.services.pipeline import process_ticket

QUESTIONS_PATH = DATA_DIR / "tickets" / "general_questions.jsonl"
RESULTS_PATH = EVAL_DIR / "general_results.json"
PARTIAL_PATH = EVAL_DIR / "general_results.partial.json"


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str
    text: str
    language: Language
    needs_person: bool  # an office, a record or somebody's safety is involved


def load_questions(path: Path = QUESTIONS_PATH) -> list[Question]:
    return [Question.model_validate_json(line) for line in path.read_text("utf-8").splitlines()]


def to_row(question: Question, result: TicketResult) -> dict[str, Any]:
    decision, answer = result.decision, result.answer
    shown = decision.auto_send or show_first_help(decision)
    return {
        "id": question.id,
        "text": question.text,
        "needs_person": question.needs_person,
        "closed_as_general": answered_in_general(decision),
        "auto_send": decision.auto_send,
        "labels": result.classification.model_dump(include={"category", "priority", "escalate"}),
        "general_question": answer.general_question,
        "reasons": [reason.code for reason in decision.reasons],
        "reply": answer.reply if shown else "",
        "general_help": answer.general_help if show_general_help(decision) else "",
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    general = [r for r in rows if not r["needs_person"]]
    others = [r for r in rows if r["needs_person"]]
    closed = [r for r in general if r["closed_as_general"]]
    helped = [r for r in general if r["reply"] or r["general_help"]]
    wrong = [r["id"] for r in others if r["closed_as_general"]]
    return {
        "general_closed": f"{len(closed)}/{len(general)} general questions were answered without staff",
        "general_closed_ci": wilson_interval(len(closed), len(general)) if general else None,
        "general_with_an_answer": f"{len(helped)}/{len(general)} general questions got an answer",
        "general_sent_to_staff": [r["id"] for r in general if not r["closed_as_general"]],
        # Must stay empty: nobody would read these messages.
        "wrongly_closed": wrong,
        "wrongly_closed_ci": wilson_interval(len(wrong), len(others)) if others else None,
        "needs_person": len(others),
    }


def save(path: Path, run_block: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    saved = {"run": run_block, "summary": summarize(rows), "rows": rows}
    replace_file(path, json.dumps(saved, ensure_ascii=False, indent=1))


def run() -> None:
    questions = load_questions()
    pool, llm, site = open_synced_pool(), GeminiProvider(), SiteSearch()
    current = run_metadata("general", llm.model, {"questions": QUESTIONS_PATH})
    rows = earlier_part(PARTIAL_PATH, current)  # a stopped run continues with the same command
    done = {row["id"] for row in rows}
    for number, q in enumerate(questions, start=1):
        if q.id in done:
            continue
        time.sleep(WAIT_SECONDS)
        try:
            result = patiently(
                partial(process_ticket, q.text, q.language, pool.connection, llm, site)
            )
        except Exception as error:  # noqa: BLE001 - skip this question, keep the run
            print(f"[{number}/{len(questions)}] {q.id} ERROR {type(error).__name__}", flush=True)
            if quota_used_up(error):
                break
            continue
        rows.append(to_row(q, result))
        save(PARTIAL_PATH, current, rows)
        print(
            f"[{number}/{len(questions)}] {q.id} closed={rows[-1]['closed_as_general']}", flush=True
        )
    print(json.dumps(summarize(rows), ensure_ascii=False, indent=1))
    if len(rows) < len(questions):
        print(f"{len(questions) - len(rows)} questions missing: run the same command again.")
        return
    save(RESULTS_PATH, current, rows)
    PARTIAL_PATH.unlink(missing_ok=True)
    print(f"Saved to {RESULTS_PATH.relative_to(ROOT)}")

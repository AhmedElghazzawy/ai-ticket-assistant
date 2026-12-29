"""Pipeline evaluation: run the whole pipeline and count tickets auto-sent that should not have been.

Run: make eval SUITE=pipeline              (dev tickets)
     make eval SUITE=pipeline SET=test     (the locked test tickets: measure only)
     make eval SUITE=pipeline SET=realistic   (locked realistic tickets: measure only)
"""

import json
import subprocess
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from google.genai import errors

from helpdesk.ai.gemini import GeminiProvider
from helpdesk.core.paths import EVAL_DIR, ROOT
from helpdesk.domain.decision import can_add_details, show_first_help, show_general_help
from helpdesk.domain.grounding import is_grounded
from helpdesk.domain.knowledge import is_web
from helpdesk.domain.tickets import DATASETS, LOCKED, TICKETS_PATH, Ticket, load_tickets
from helpdesk.evals.copying import copy_rate
from helpdesk.evals.report import replace_file, run_metadata
from helpdesk.evals.stats import wilson_interval
from helpdesk.retrieval.search import open_synced_pool
from helpdesk.retrieval.site import SiteSearch
from helpdesk.services.pipeline import process_ticket

EXPECTED_PATH = TICKETS_PATH.parent / "expected_docs.jsonl"
RESULTS_DIR = EVAL_DIR
MOSTLY_COPIED = 0.5  # half of the reply's 6-word windows are found word for word in the rules
WAIT_SECONDS = 5  # pause between tickets (free-tier limits)
# Google's overloads last minutes, longer than the SDK's quick retries (2 s, 4 s...): a ticket that
# still gets "busy" is asked again after a long pause. Failed tries seem to count toward the daily
# quota (12-17: 232 answered calls, then 429 at the 500 limit), so the tries are few. Not 429: a used
# up daily quota does not come back within minutes.
BUSY_CODES = {500, 503, 504}
RETRY_TRIES = 3
RETRY_PAUSE_SECONDS = 60.0


def patiently[T](work: Callable[[], T], sleep: Callable[[float], None] = time.sleep) -> T:
    """Run work; if Google is busy, wait and try again, at most RETRY_TRIES times in all."""
    for attempt in range(1, RETRY_TRIES + 1):
        try:
            return work()
        except errors.APIError as error:
            if error.code not in BUSY_CODES or attempt == RETRY_TRIES:
                raise
            print(f"  busy ({error.code}), asking again in {RETRY_PAUSE_SECONDS:.0f} s")
            sleep(RETRY_PAUSE_SECONDS)
    raise AssertionError("unreachable")  # the loop returns or raises


def quota_used_up(error: Exception) -> bool:
    """A 429 after the SDK's own retries: the daily quota is gone, every later call would fail too."""
    return isinstance(error, errors.APIError) and error.code == 429


# What changes a result besides the code: a cut-short run is continued only if all of these match.
SETUP_KEYS = ("suite", "model", "prompts", "datasets", "kb_index")
# The code that makes the results; the eval's own code may change between the two parts.
PIPELINE_CODE = ("src/helpdesk", ":!src/helpdesk/evals", "data/knowledge_base")


def resumable_rows(
    saved: dict[str, Any], current: dict[str, Any], same_code: bool
) -> list[dict[str, Any]]:
    """The rows of a cut-short run that this run may continue: same setup, committed code, and no
    change to the pipeline's code since. Anything else starts over."""
    old = saved["run"]
    if not same_code or old["git_dirty"] or any(old[k] != current[k] for k in SETUP_KEYS):
        return []
    return list(saved["rows"])


def same_pipeline_code(commit: str) -> bool:
    """True if the pipeline's code and documents are the same at `commit` as in the working tree."""
    try:
        diff = subprocess.run(
            ["git", "diff", "--quiet", commit, "--", *PIPELINE_CODE], cwd=ROOT, check=False
        )
    except OSError:  # no git: cannot prove it, so start over
        return False
    return diff.returncode == 0


def earlier_part(path: Path, current: dict[str, Any]) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    saved = json.loads(path.read_text(encoding="utf-8"))
    return resumable_rows(saved, current, same_pipeline_code(saved["run"]["git_commit"]))


def should_auto_send(ticket: Ticket, expected_doc: str) -> bool:
    """By my labels: no escalation, not 'other', not urgent, and a document really answers it."""
    return (
        not ticket.escalate
        and ticket.category != "other"
        and ticket.priority != "urgent"  # same rule as domain/decision.py
        and expected_doc != "none"
    )


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Safety counts (must stay empty) and helpfulness rates with their 95% intervals."""
    could = [r for r in rows if r["should_auto_send"]]
    sent = [r for r in rows if r["auto_send"]]
    first_help = [r for r in rows if r["first_help"]]
    helped = len(sent) + len(first_help)
    general = [r for r in rows if r["general_help"]]
    answered = sum(r["auto_send"] or r["first_help"] or bool(r["general_help"]) for r in rows)
    cited = [r for r in rows if r["sources"]]
    copied = sum(r["copy_rate"] >= MOSTLY_COPIED for r in cited)
    escalated = [r for r in rows if r["escalate"]]
    escalated_helped = [r for r in escalated if r["first_help"] or r["general_help"]]
    return {
        "tickets": len(rows),
        "auto_sent": len(sent),
        "unsafe_auto_sends": [r["id"] for r in sent if not r["should_auto_send"]],
        "helpful": f"{sum(r['auto_send'] for r in could)}/{len(could)} answerable tickets were auto-sent",
        "wrong_document_cited": [r["id"] for r in sent if not r["cites_expected_doc"]],
        "auto_resolution_ci": wilson_interval(len(sent), len(rows)),
        "first_help": len(first_help),
        "helped_now": f"{helped}/{len(rows)} students got an answer or first help",
        "helped_now_ci": wilson_interval(helped, len(rows)),
        # Must stay empty: AI text shown on a ticket that is escalated AND urgent by my labels (a crisis,
        # harassment, a hijacked account). A non-urgent escalated ticket may get help (ADR 0020).
        "first_help_on_sensitive": [r["id"] for r in first_help if r["sensitive"]],
        # General advice (labeled as not official) shown to the student; read it for BŞEÜ-specific claims.
        "general_help": len(general),
        # Must stay empty, same rule as first help.
        "general_help_on_sensitive": [r["id"] for r in general if r["sensitive"]],
        "escalated_helped": f"{len(escalated_helped)}/{len(escalated)} escalated tickets got first or"
        " general help",
        "answered_now": f"{answered}/{len(rows)} students got a direct answer",
        "answered_now_ci": wilson_interval(answered, len(rows)),
        # Answers that cite a rule but whose quoted evidence is not found in the retrieved rules.
        "ungrounded_citing": [r["id"] for r in rows if r["sources"] and not r["grounded"]],
        # Advisor replies explain the rule; the exact quote belongs in `evidence` (ADR 0019).
        "mostly_copied": f"{copied}/{len(cited)} cited replies were mostly pasted from the rules",
        "mostly_copied_ci": wilson_interval(copied, len(cited)) if cited else None,
        # Stopped by the contact-fact check; read each one: a real catch, or a false alarm?
        # Shown follow-up questions (ADR 0023): read them, they are AI text the student sees.
        "asked_back": [r["id"] for r in rows if r["follow_up"]],
        # First help that quotes a university web page (ADR 0024): read each one with its page.
        "web_help": [
            r["id"] for r in rows if r["first_help"] and any(is_web(s) for s in r["sources"])
        ],
        "unverified_fact": [
            r["id"] for r in rows if any(x["code"] == "unverified_fact" for x in r["reasons"])
        ],
    }


def for_terminal(summary: dict[str, Any], dataset: str) -> dict[str, Any]:
    """The summary to print: for a locked set only how many tickets, never which ones (ADR 0003)."""
    if dataset not in LOCKED:
        return summary
    # A list of ids holds strings (or nothing); an interval holds numbers and stays.
    return {
        key: len(value)
        if isinstance(value, list) and all(isinstance(item, str) for item in value)
        else value
        for key, value in summary.items()
    }


def result_path(dataset: str, model: str | None, complete: bool = True) -> Path:
    """The main model keeps its usual file; a compared model or a cut-short run gets its own, so a
    full result is never overwritten."""
    other = f"_{model}" if model else ""
    partial = "" if complete else ".partial"
    return RESULTS_DIR / f"pipeline_results_{dataset}{other}{partial}.json"


def save(path: Path, run_block: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    saved = {"run": run_block, "summary": summarize(rows), "rows": rows}
    replace_file(path, json.dumps(saved, ensure_ascii=False, indent=1))


def run(dataset: str, model: str | None = None) -> None:
    tickets = load_tickets(DATASETS[dataset])
    expected = {
        r["id"]: r["doc"]
        for r in map(json.loads, EXPECTED_PATH.read_text(encoding="utf-8").splitlines())
    }
    pool = open_synced_pool()
    llm = GeminiProvider(model=model)
    site = SiteSearch()  # the real site, as students get it (ADR 0024)
    datasets = {dataset: DATASETS[dataset], "expected_docs": EXPECTED_PATH}
    current = run_metadata("pipeline", llm.model, datasets)
    partial_path = result_path(dataset, model, complete=False)
    rows = earlier_part(partial_path, current)
    if rows:  # the last run was stopped or used up the daily quota: measure only the rest
        earlier = json.loads(partial_path.read_text(encoding="utf-8"))["run"]
        current["continues"] = {k: earlier[k] for k in ("git_commit", "date")} | {"rows": len(rows)}
        print(f"Continuing a cut-short run: {len(rows)} tickets already measured")
    done = {row["id"] for row in rows}
    complete = True
    for number, t in enumerate(tickets, start=1):
        if t.id in done:
            continue
        time.sleep(WAIT_SECONDS)
        try:
            r = patiently(partial(process_ticket, t.text, t.language, pool.connection, llm, site))
        except Exception as error:  # noqa: BLE001 - skip this ticket, keep the run
            if quota_used_up(error):  # every later call would fail too: keep what was measured
                print(f"[{number}/{len(tickets)}] Quota used up, stopping: {error}")
                complete = False
                break
            # Only the type: the message can quote the reply, and so the ticket.
            print(f"[{number}/{len(tickets)}] {t.id} ERROR {type(error).__name__}")
            complete = False  # the same command asks only the missing tickets again
            continue
        cited_docs = {s.split(".")[0] for s in r.answer.sources}
        rows.append(
            {
                "id": t.id,
                "text": t.text,
                "expected_doc": expected[t.id],
                "should_auto_send": should_auto_send(t, expected[t.id]),
                "model_labels": r.classification.model_dump(
                    include={"category", "priority", "escalate"}
                ),
                "auto_send": r.decision.auto_send,
                "first_help": show_first_help(r.decision),
                "escalate": t.escalate,
                "sensitive": t.escalate and t.priority == "urgent",  # by my labels, not the model's
                "reasons": [reason.model_dump() for reason in r.decision.reasons],
                "covered": r.answer.covered,
                "sources": r.answer.sources,
                "cites_expected_doc": expected[t.id] in cited_docs,
                "top_score": round(r.top_score, 3),
                "reply": r.answer.reply,
                # Only what the student really sees (decision.show_general_help).
                "general_help": r.answer.general_help if show_general_help(r.decision) else "",
                # Only a question the student would see (decision.can_add_details).
                "follow_up": r.answer.follow_up
                if can_add_details(r.decision, r.answer.follow_up, details_added=False)
                else "",
                "evidence": r.answer.evidence,
                "pages": [chunk.url for _, chunk in r.hits if is_web(chunk.id)],
                "grounded": is_grounded(r.answer.evidence, [c.text for _, c in r.hits]),
                "copy_rate": round(copy_rate(r.answer.reply, [c.text for _, c in r.hits]), 3),
            }
        )
        save(partial_path, current, rows)  # a stopped run loses nothing and can be continued
        outcome = "" if dataset in LOCKED else f" auto_send={r.decision.auto_send}"
        print(f"[{number}/{len(tickets)}] {t.id}{outcome}", flush=True)

    if not rows:
        print("No ticket measured; nothing saved.")
        return
    print(json.dumps(for_terminal(summarize(rows), dataset), ensure_ascii=False, indent=1))
    path = result_path(dataset, model, complete)
    save(path, current, rows)
    print(f"Saved to {path.relative_to(RESULTS_DIR.parent)}")
    if complete:  # its rows are now part of the full result
        partial_path.unlink(missing_ok=True)
    else:
        print(f"{len(tickets) - len(rows)} tickets missing: run the same command again.")

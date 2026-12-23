"""Score the classifier against my labels and save the run to eval/.

Run: make eval SUITE=classifier                 (dev tickets, thinking level high)
     make eval SUITE=classifier SET=test        (the LOCKED test tickets: measure only, never tune on them)
     make eval SUITE=classifier SET=realistic   (LOCKED realistic tickets: measure only)
     make eval SUITE=classifier PROVIDER=ollama MODEL=qwen3:4b RUNS=1   (a free model on this computer)
"""

import dataclasses
import json
import re
import statistics
import time
from collections.abc import Callable, Collection
from datetime import datetime
from pathlib import Path
from typing import Any

from google.genai import errors

from helpdesk.ai.classifier import classify
from helpdesk.ai.gemini import GeminiProvider
from helpdesk.ai.provider import LLMProvider, Thinking
from helpdesk.core.paths import EVAL_DIR
from helpdesk.domain.tickets import DATASETS, Ticket, load_tickets
from helpdesk.evals.ollama import NoValidAnswer, OllamaProvider, OllamaUnusable
from helpdesk.evals.report import run_metadata
from helpdesk.evals.stats import percentile, wilson_interval

RUNS = 2  # each ticket is classified twice, to measure consistency
# What a continued run records about its earlier part ("continues": that part was continued too).
EARLIER_KEYS = ("git_commit", "date", "continues")
WAIT_SECONDS = 5  # pause between calls to stay under the free-tier requests-per-minute limit

Predictions = dict[
    str, dict[str, Any]
]  # ticket id -> {"reason", "category", "priority", "escalate"}


@dataclasses.dataclass
class Run:
    """One pass over the tickets. A ticket without a valid answer stays visible: it has seconds and
    a failure, but no prediction."""

    predictions: Predictions = dataclasses.field(default_factory=dict)
    # Every ticket that was asked, also without a valid answer.
    seconds: dict[str, float] = dataclasses.field(default_factory=dict)
    failures: dict[str, str] = dataclasses.field(default_factory=dict)  # ticket id -> what happened

    def summary(self) -> dict[str, Any]:
        times = list(self.seconds.values())
        return {
            "attempted": len(times),
            "no_valid_answer": len(self.failures),
            "failures": self.failures,
            "seconds_median": round(statistics.median(times), 2) if times else None,
            "seconds_p95": round(percentile(times, 0.95), 2) if times else None,
            "seconds": self.seconds,
        }


def predict_all(
    tickets: list[Ticket],
    llm: LLMProvider,
    thinking: Thinking,
    run_count: int = RUNS,
    wait_seconds: float = WAIT_SECONDS,
    runs: list[Run] | None = None,
    after_ticket: Callable[[], None] = lambda: None,
) -> list[Run]:
    """Classify every ticket `run_count` times. Stops early (keeping what it has) if the quota is used up.
    `runs` is an earlier part to continue: it is filled in place, and its tickets are not asked again."""
    runs = [] if runs is None else runs
    for run_number in range(1, run_count + 1):
        if len(runs) < run_number:
            runs.append(Run())
        run = runs[run_number - 1]
        for number, ticket in enumerate(tickets, start=1):
            if ticket.id in run.seconds:
                continue
            time.sleep(wait_seconds)
            place = f"run {run_number} [{number}/{len(tickets)}] {ticket.id}"
            started = time.perf_counter()
            try:
                run.predictions[ticket.id] = classify(ticket.text, llm, thinking).model_dump()
                outcome = ""
            except OllamaUnusable:  # every later ticket would fail too
                raise
            except NoValidAnswer as error:  # its message never repeats the ticket, so it is saved
                run.failures[ticket.id] = str(error)
                outcome = f" ERROR {error}"
            except errors.APIError as error:
                if error.code == 429:
                    print(
                        f"Quota used up (429) in run {run_number}. Stopping; partial results are kept."
                    )
                    return runs
                run.failures[ticket.id] = f"{type(error).__name__} {error.code}"
                outcome = f" ERROR {error.code}: {error.message}"
            except Exception as error:  # noqa: BLE001 - e.g. a timeout: skip this ticket instead of losing the whole run
                run.failures[ticket.id] = type(error).__name__
                outcome = f" ERROR {type(error).__name__}"  # its message can quote the reply
            run.seconds[ticket.id] = round(time.perf_counter() - started, 2)
            print(f"{place}{outcome}", flush=True)
            after_ticket()
    return runs


FIELDS = ("category", "priority", "escalate")
LOCKED = ("test", "realistic")  # ADR 0003: only for final scores
PRIORITY_ORDER = ["low", "medium", "high", "urgent"]


def is_right(ticket: Ticket, predictions: Predictions, *fields: str) -> bool:
    """All these labels match mine. A ticket without a valid answer is never right."""
    answer = predictions.get(ticket.id)
    return answer is not None and all(answer[f] == getattr(ticket, f) for f in fields)


def score(
    tickets: list[Ticket], predictions: Predictions, asked: Collection[str]
) -> dict[str, Any]:
    """Compare one run with my labels: accuracy per label, all three, priority within one level, escalation errors.
    Every ticket that was asked counts: without a valid answer it is wrong in every label, and a
    missed escalation if it needed a person. A ticket never asked (quota used up) is left out."""
    done = [t for t in tickets if t.id in asked]
    result: dict[str, Any] = {"n": len(done), "valid": sum(t.id in predictions for t in done)}
    if not done:
        return result

    def add_rate(key: str, correct: int) -> None:
        """Save the accuracy and its 95% interval, e.g. category and category_ci."""
        result[key] = correct / len(done)
        result[f"{key}_ci"] = wilson_interval(correct, len(done))

    for field in FIELDS:
        add_rate(field, sum(is_right(t, predictions, field) for t in done))
    add_rate("all_three", sum(is_right(t, predictions, *FIELDS) for t in done))
    add_rate(
        "priority_within_one",
        sum(
            abs(
                PRIORITY_ORDER.index(predictions[t.id]["priority"])
                - PRIORITY_ORDER.index(t.priority)
            )
            <= 1
            for t in done
            if t.id in predictions
        ),
    )
    # The most dangerous error: the ticket needed a human, but the model did not escalate.
    result["missed_escalations"] = [
        t.id for t in done if t.escalate and not is_right(t, predictions, "escalate")
    ]
    # The safe error: a human gets a ticket that did not need one.
    result["over_escalations"] = [
        t.id
        for t in done
        if t.id in predictions and predictions[t.id]["escalate"] and not t.escalate
    ]
    return result


def consistency(first: Predictions, second: Predictions) -> dict[str, Any]:
    """How often the model gives the same label to the same ticket in two runs."""
    both = [tid for tid in first if tid in second]
    if not both:
        return {"n": 0}
    result: dict[str, Any] = {"n": len(both)}
    for field in FIELDS:
        result[field] = sum(first[tid][field] == second[tid][field] for tid in both) / len(both)
    result["changed"] = [
        tid for tid in both if any(first[tid][f] != second[tid][f] for f in FIELDS)
    ]
    return result


RESULTS_DIR = EVAL_DIR


def shown(ids: list[str], dataset: str) -> str:
    """The ticket ids, or for a locked set only how many: its labels are checked blind (ADR 0003)."""
    return str(len(ids) if dataset in LOCKED else ids or "none")


def print_report(results: dict[str, Any]) -> None:
    """Show the main numbers in the terminal."""
    dataset = results["dataset"]
    print(
        f"\nModel {results['model']}, thinking {results['thinking_level']}, runs completed: {results['runs']}"
    )
    if results["score_run1"]["n"] == 0:
        print("No ticket was asked, nothing to score.")
        return
    first = results["attempts"][0]
    print(
        f"{first['no_valid_answer']} of {first['attempted']} asked tickets got no valid answer: counted "
        "as wrong in every label, and as a missed escalation if a person was needed"
    )
    print(f"seconds per ticket: median {first['seconds_median']}, p95 {first['seconds_p95']}")
    print(f"{'':22}{'all':>7}{'tr':>7}{'en':>7}   95% CI (all, n={results['score_run1']['n']})")
    for key in ("category", "priority", "escalate", "all_three", "priority_within_one"):
        row = [results[s].get(key) for s in ("score_run1", "score_run1_tr", "score_run1_en")]
        low, high = results["score_run1"][f"{key}_ci"]
        print(
            f"{key:22}"
            + "".join(f"{v:>7.1%}" if v is not None else f"{'-':>7}" for v in row)
            + f"   {low:.0%}-{high:.0%}"
        )
    print("missed escalations:", shown(results["score_run1"]["missed_escalations"], dataset))
    print("over-escalations:  ", shown(results["score_run1"]["over_escalations"], dataset))
    c = results["consistency"]
    if c and c["n"]:  # n is 0 if the quota was used up before the second run
        print(
            f"consistency (run 1 vs run 2, {c['n']} tickets): category {c['category']:.0%}, "
            f"priority {c['priority']:.0%}, escalate {c['escalate']:.0%}; changed: {shown(c['changed'], dataset)}"
        )


def print_mistakes(tickets: list[Ticket], run: Run, dataset: str) -> None:
    """Where this run disagrees with my labels: ids and labels, never the ticket or the model's
    reason (it can repeat the ticket). For a locked set only the count."""
    wrong = [
        t for t in tickets if t.id in run.seconds and not is_right(t, run.predictions, *FIELDS)
    ]
    print(f"\nMistakes in run 1: {len(wrong)} of {len(run.seconds)} tickets")
    if dataset in LOCKED:
        return
    for t in wrong:
        p = run.predictions.get(t.id)
        if p is None:
            print(f"- {t.id} | no valid answer")
            continue
        diffs = [f"{f}: model={p[f]} mine={getattr(t, f)}" for f in FIELDS if p[f] != getattr(t, f)]
        print(f"- {t.id} | {', '.join(diffs)}")


def result_path(level: Thinking, dataset: str, model: str | None) -> Path:
    """The main model keeps its usual file; a compared model gets its own, so nothing is overwritten."""
    suffix = "" if dataset == "dev" else f"_{dataset}"
    other = f"_{model}" if model else ""
    return RESULTS_DIR / f"results_{level}{suffix}{other}.json"


def ollama_result_path(dataset: str, model: str) -> Path:
    """A local model's own file; ":" and "/" in its name are not safe in a file name. No thinking
    level in the name: what the model really did is inside."""
    suffix = "" if dataset == "dev" else f"_{dataset}"
    return RESULTS_DIR / f"results_ollama{suffix}_{re.sub(r'[^A-Za-z0-9.-]', '_', model)}.json"


def refuse_other_model(path: Path, model: str) -> None:
    """Two model names can give one file name ("m:4b" and "m_4b"): never replace the other's file."""
    if path.exists():
        holds = json.loads(path.read_text(encoding="utf-8"))["run"]["model"]
        if holds != model:
            raise OllamaUnusable(f"{path.name} holds the result of {holds}; move it away first")


def replace_file(path: Path, text: str) -> None:
    """Write in one step: a crash in the middle leaves the old file, never half of the new one."""
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def changed_setup(progress: dict[str, Any], setup: dict[str, Any]) -> list[str]:
    """What differs between saved progress and this run; it is continued only if nothing does."""
    return [key for key, value in setup.items() if progress["setup"].get(key) != value]


def predict_local(
    tickets: list[Ticket],
    llm: OllamaProvider,
    thinking: Thinking,
    run_count: int,
    metadata: dict[str, Any],
    path: Path,
) -> list[Run]:
    """predict_all for a local model, which can take hours: the progress is saved in `path` after
    every ticket, and the same command continues it. `metadata` then records the earlier part."""
    details = llm.details()
    setup = {
        "digest": details["digest"],
        "num_ctx": details["num_ctx"],
        "prompt": metadata["prompts"]["classifier"],
        "dataset": metadata["datasets"],
        "runs": run_count,
    }
    runs: list[Run] = []
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if changed := changed_setup(saved, setup):
            print(f"Starting over: {path.name} was made with another {', '.join(changed)}")
        else:
            runs = [Run(**part) for part in saved["attempts"]]
            llm.replies_with_thinking = saved["replies_with_thinking"]
            earlier = {k: v for k, v in saved["run"].items() if k in EARLIER_KEYS}
            asked = sum(len(part.seconds) for part in runs)
            metadata["continues"] = earlier | {"tickets": asked}
            print(f"Continuing {path.name}: {asked} tickets already measured")

    def save() -> None:
        progress = {
            "run": metadata,
            "setup": setup,
            "replies_with_thinking": llm.replies_with_thinking,
            "attempts": [dataclasses.asdict(part) for part in runs],
        }
        replace_file(path, json.dumps(progress, ensure_ascii=False, indent=2))

    try:
        return predict_all(tickets, llm, thinking, run_count, 0, runs, save)
    except OllamaUnusable as error:
        if not any(part.seconds for part in runs):
            raise
        raise OllamaUnusable(
            f"{error}. The answers so far are in {path.name}; run the same command again to continue"
        ) from None


def run(
    level: Thinking,
    dataset: str,
    model: str | None = None,
    run_count: int = RUNS,
    provider: str = "gemini",
) -> None:
    tickets = load_tickets(DATASETS[dataset])
    datasets = {dataset: DATASETS[dataset]}
    llm: LLMProvider
    partial: Path | None = None  # only a local run saves its progress
    RESULTS_DIR.mkdir(exist_ok=True)
    if provider == "ollama":
        if model is None:
            raise ValueError("a local run needs a model name")
        llm = local = OllamaProvider(model)
        path = ollama_result_path(dataset, llm.model)
        partial = path.with_suffix(".partial.json")
        for file in (path, partial):
            refuse_other_model(file, llm.model)
        metadata = run_metadata("classifier", llm.model, datasets)
        attempts = predict_local(tickets, local, level, run_count, metadata, partial)
        thinking, extra = local.thinking_used(level), {"ollama": local.details()}
    else:
        llm = GeminiProvider(model=model)
        attempts = predict_all(tickets, llm, level, run_count)
        path = result_path(level, dataset, model)
        metadata = run_metadata("classifier", llm.model, datasets)
        thinking, extra = level.upper(), {}  # "HIGH" / "LOW", as in the saved results
    runs = [attempt.predictions for attempt in attempts]
    by_language = {lang: [t for t in tickets if t.language == lang] for lang in ("tr", "en")}
    results = {
        "run": metadata,
        "date": datetime.now().isoformat(timespec="seconds"),
        "provider": provider,
        "model": llm.model,
        "thinking_level": thinking,
        **extra,
        "dataset": dataset,
        "runs": len(runs),
        "attempts": [attempt.summary() for attempt in attempts],
        "score_run1": score(tickets, runs[0], attempts[0].seconds),
        "score_run1_tr": score(by_language["tr"], runs[0], attempts[0].seconds),
        "score_run1_en": score(by_language["en"], runs[0], attempts[0].seconds),
        "score_run2": score(tickets, runs[1], attempts[1].seconds) if len(runs) > 1 else None,
        "consistency": consistency(runs[0], runs[1]) if len(runs) > 1 else None,
        "predictions": runs,
    }
    text = json.dumps(results, ensure_ascii=False, indent=2)
    if partial is None:
        path.write_text(text, encoding="utf-8")
    else:
        replace_file(path, text)
        partial.unlink(missing_ok=True)  # only now: everything in it is in the full result
    print_report(results)
    print_mistakes(tickets, attempts[0], dataset)
    print(f"\nSaved to {path.relative_to(RESULTS_DIR.parent)}")

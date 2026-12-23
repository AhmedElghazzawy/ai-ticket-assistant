"""Tests for the single eval command: arguments are checked before any paid call is made."""

import json

import pytest

from helpdesk.domain.tickets import DATASETS, load_tickets
from helpdesk.evals import __main__ as cli
from helpdesk.evals import classifier, pipeline, retrieval, security
from helpdesk.evals.ollama import OllamaUnusable


def test_defaults_are_the_dev_set_and_high_thinking() -> None:
    args = cli.parse(["classifier"])
    assert (args.suite, args.dataset, args.level) == ("classifier", "dev", "high")
    assert (args.model, args.runs) == (None, classifier.RUNS)  # the model from the settings


def test_another_model_can_be_compared() -> None:
    args = cli.parse(["classifier", "--model", "gemini-3.6-flash", "--runs", "1"])
    assert (args.model, args.runs) == ("gemini-3.6-flash", 1)


def test_a_locked_set_can_be_chosen() -> None:
    assert cli.parse(["pipeline", "--set", "realistic"]).dataset == "realistic"


def test_the_web_set_can_be_chosen() -> None:
    # Tickets answered on the university site but not in our documents (ADR 0024).
    assert cli.parse(["pipeline", "--set", "web"]).dataset == "web"


@pytest.mark.parametrize("name", list(DATASETS))
def test_every_ticket_has_an_expected_document(name: str) -> None:
    # The pipeline and retrieval evals look each ticket up; a missing line would stop a paid run.
    expected = {json.loads(line)["id"] for line in pipeline.EXPECTED_PATH.read_text().splitlines()}
    assert {t.id for t in load_tickets(DATASETS[name])} <= expected


@pytest.mark.parametrize(
    "argv",
    [
        ["unknown"],
        ["pipeline", "--set", "nope"],
        ["retrieval", "--set", "dev"],  # retrieval always scores every set
        ["security", "--set", "test"],  # security has its own probes
        ["pipeline", "--level", "low"],  # only the classifier has a thinking-level choice
        ["classifier", "--runs", "0"],
        ["pipeline", "--runs", "1"],  # the pipeline asks each ticket once
        ["classifier", "--provider", "nope"],
        ["classifier", "--provider", "ollama"],  # which model?
        ["classifier", "--provider", "ollama", "--model", "m", "--level", "low"],
        # Local runs are exploratory: the locked sets are for final scores (ADR 0003, 0027).
        ["classifier", "--provider", "ollama", "--model", "m", "--set", "test"],
        ["classifier", "--provider", "ollama", "--model", "m", "--set", "realistic"],
    ],
)
def test_wrong_arguments_stop_before_any_call(argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        cli.parse(argv)


def test_each_suite_runs_its_own_eval(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(classifier, "run", lambda *a: calls.append(("classifier", *a)))
    monkeypatch.setattr(pipeline, "run", lambda *a: calls.append(("pipeline", *a)))
    monkeypatch.setattr(retrieval, "run", lambda: calls.append(("retrieval",)))
    monkeypatch.setattr(security, "run", lambda: calls.append(("security",)))

    cli.main(["classifier", "--level", "low", "--set", "test", "--model", "m", "--runs", "1"])
    cli.main(["pipeline"])
    cli.main(["pipeline", "--model", "gemini-4-hydrogen"])
    cli.main(["retrieval"])
    cli.main(["security"])

    assert calls == [
        ("classifier", "low", "test", "m", 1, "gemini"),
        ("pipeline", "dev", None),
        ("pipeline", "dev", "gemini-4-hydrogen"),
        ("retrieval",),
        ("security",),
    ]


def test_each_compared_model_gets_its_own_result_file() -> None:
    # Comparing models must never overwrite the main model's saved scores.
    assert classifier.result_path("high", "dev", None).name == "results_high.json"
    assert classifier.result_path("high", "realistic", None).name == "results_high_realistic.json"
    assert classifier.result_path("high", "dev", "gemini-3.6-flash").name == (
        "results_high_gemini-3.6-flash.json"
    )


def test_the_pipeline_can_measure_another_model_in_its_own_file() -> None:
    # The live chain starts with gemini-4-hydrogen (ADR 0021); its pipeline score must not
    # overwrite the main model's.
    assert cli.parse(["pipeline", "--model", "gemini-4-hydrogen"]).model == "gemini-4-hydrogen"
    assert pipeline.result_path("dev", None).name == "pipeline_results_dev.json"
    assert pipeline.result_path("dev", "gemini-4-hydrogen").name == (
        "pipeline_results_dev_gemini-4-hydrogen.json"
    )


def test_gemini_stays_the_default_provider() -> None:
    assert cli.parse(["classifier"]).provider == "gemini"


def test_a_local_model_can_be_measured() -> None:
    args = cli.parse(["classifier", "--provider", "ollama", "--model", "qwen3:4b"])
    assert (args.provider, args.model, args.dataset) == ("ollama", "qwen3:4b", "dev")


@pytest.mark.parametrize("suite", ["pipeline", "retrieval", "security"])
def test_only_the_classifier_runs_on_a_local_model(
    suite: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        cli.parse([suite, "--provider", "ollama"])
    assert "--provider ollama only applies to the classifier" in capsys.readouterr().err


def test_an_unusable_ollama_ends_the_command_with_its_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_server(*_args: object) -> None:
        raise OllamaUnusable("no Ollama server")

    monkeypatch.setattr(classifier, "run", no_server)
    with pytest.raises(SystemExit, match="no result saved: no Ollama server"):
        cli.main(["classifier", "--provider", "ollama", "--model", "m"])


def test_a_local_model_gets_a_safe_file_name_of_its_own() -> None:
    assert classifier.ollama_result_path("dev", "qwen3:4b").name == "results_ollama_qwen3_4b.json"
    assert classifier.ollama_result_path("web", "hf.co/org/m:Q4").name == (
        "results_ollama_web_hf.co_org_m_Q4.json"
    )

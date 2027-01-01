"""One command for every eval. Each result in eval/ records what produced it (evals/report.py).

Run: make eval SUITE=classifier|pipeline|retrieval|security|general [SET=dev|extra|web|test|realistic|final] [LEVEL=low|high]
     [MODEL=gemini-...] [RUNS=1|2]   (MODEL: classifier or pipeline, another model, own result file;
     LEVEL and RUNS: classifier only)
     make eval SUITE=classifier PROVIDER=ollama MODEL=qwen3:4b [RUNS=1]   (a free model on this
     computer, ADR 0027: no quota, but minutes per ticket if the model thinks; the same
     command continues a run that was stopped)
(or: uv run python -m helpdesk.evals classifier --model gemini-3.6-flash --runs 1)

Gemini evals use the daily quota: see .claude/skills/run-evals/SKILL.md before running one.
"""

import argparse
from collections.abc import Sequence

from helpdesk.ai.classifier import THINKING
from helpdesk.domain.tickets import DATASETS, LOCKED
from helpdesk.evals import classifier, general, pipeline, retrieval, security
from helpdesk.evals.ollama import OllamaUnusable

SUITES = ("classifier", "pipeline", "retrieval", "security", "general")
PER_DATASET = (
    "classifier",
    "pipeline",
)  # retrieval scores every set; security and general have their own


def parse(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Check the arguments before any paid call is made."""
    parser = argparse.ArgumentParser(prog="python -m helpdesk.evals", description=__doc__)
    parser.add_argument("suite", choices=SUITES)
    parser.add_argument("--set", dest="dataset", choices=list(DATASETS))
    parser.add_argument("--level", choices=("low", "high"))
    parser.add_argument("--model", help="classifier or pipeline: another model than GEMINI_MODEL")
    parser.add_argument(
        "--provider",
        choices=("gemini", "ollama"),
        default="gemini",
        help="classifier only: ollama asks a local model (needs --model, never a locked set)",
    )
    parser.add_argument("--runs", type=int, help="classifier only: how often each ticket is asked")
    args = parser.parse_args(argv)
    if args.dataset and args.suite not in PER_DATASET:
        parser.error(f"{args.suite} always runs on its own data; drop --set")
    for option in ("level", "runs"):
        if getattr(args, option) is not None and args.suite != "classifier":
            parser.error(f"--{option} only applies to the classifier")
    if args.model is not None and args.suite not in PER_DATASET:
        parser.error("--model only applies to the classifier and the pipeline")
    if args.runs is not None and args.runs < 1:
        parser.error("--runs must be at least 1")
    if args.provider == "ollama":
        if args.suite != "classifier":
            parser.error("--provider ollama only applies to the classifier")
        if not args.model:
            parser.error("--provider ollama needs --model, e.g. qwen3:4b (see: ollama list)")
        if args.level:
            parser.error(
                "--level does not apply to ollama; the result records how the model thought"
            )
        if args.dataset in LOCKED:
            parser.error("local models are exploratory: the locked sets are for final scores only")
    args.dataset = args.dataset or "dev"
    args.level = args.level or THINKING
    args.runs = args.runs or classifier.RUNS
    return args


def main(argv: Sequence[str] | None = None) -> None:
    args = parse(argv)
    if args.suite == "classifier":
        try:
            classifier.run(args.level, args.dataset, args.model, args.runs, args.provider)
        except OllamaUnusable as error:
            raise SystemExit(f"Stopped, no result saved: {error}") from None
    elif args.suite == "pipeline":
        pipeline.run(args.dataset, args.model)
    elif args.suite == "retrieval":
        retrieval.run()
    elif args.suite == "general":
        general.run()
    else:
        security.run()


if __name__ == "__main__":
    main()

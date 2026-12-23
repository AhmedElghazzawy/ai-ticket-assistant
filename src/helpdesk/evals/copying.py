"""How much of a reply is pasted from the rules: the share of its 6-word windows found word for word in
them. Advisor replies explain the rule in their own words (docs/decisions/0019); the exact quote
belongs in `evidence`, which the grounding check needs."""

import re

from helpdesk.domain.grounding import normalize

WINDOW = 6  # two texts on one topic rarely share 6 words in a row by chance


def _windows(text: str) -> list[tuple[str, ...]]:
    words = re.findall(r"\w+", normalize(text))
    return [tuple(words[i : i + WINDOW]) for i in range(len(words) - WINDOW + 1)]


def copy_rate(reply: str, rule_texts: list[str]) -> float:
    """0.0 = all in own words, 1.0 = pasted. A reply shorter than one window counts as 0.0."""
    windows = _windows(reply)
    if not windows:
        return 0.0
    rules = {w for text in rule_texts for w in _windows(text)}
    return sum(w in rules for w in windows) / len(windows)

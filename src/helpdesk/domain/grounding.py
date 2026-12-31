"""Check in plain code that the model's quoted evidence really comes from the retrieved rules.

The model is asked to COPY the rule sentences into `evidence`. If a ticket smuggles in fake
"rules" (prompt injection) or the model invents one, the quote is not found in the documents,
and the decision must not trust the reply (domain/decision.py)."""

import re
import unicodedata

# A rule id the model may put beside a quote: "[sinavlar.tr#4]" or "(sinavlar.tr#4)".
CHUNK_ID = re.compile(r"[\[(][\w.]+#\d+[\])]")
# Where one quoted piece ends and the next begins: a line break, an ellipsis, a word joining two
# quotes (`gerekmez." ve "Kayıt`; only between quote marks, so a "ve" inside a rule stays), or a
# sentence end (which may be followed by a closing quote or bracket: `alınabilir.) Öğrenci`).
PIECE_BREAK = re.compile(
    r"\n+|\.\.\.|…|[\"”’»]\s+(?:ve|and)\s+(?=[\"“‘«])|(?<=[.!?;:])[\"'”’»)]?\s+"
)
# Punctuation around a quoted piece, never part of the rule's words. At the end it may come in any
# order: `gerekmez'.` and `gerekmez.'` are the same quote.
EDGE = " \"'-*•()"
END = ".!?;:,"
# Every kind of quote mark is dropped on both sides: models copy a rule's words but change its inner
# marks ("bseuca.crt" becomes 'bseuca.crt' or bseuca.crt). The words must still all be there.
# Between two letters or digits a mark belongs to the word (5'ten, 5'10) and stays, in one form.
QUOTE = "[\"'“”„‘’«»]"
INNER_MARK = re.compile(rf"(?<=\w){QUOTE}(?=\w)")
OUTER_MARK = re.compile(rf"(?<!\w){QUOTE}|{QUOTE}(?!\w)")
JOINED_WORDS = 5  # each part of a piece that joins several quotes with only a space between them
MIN_WORDS = 3  # shorter pieces ("Evet.", "Madde 19") prove nothing either way


def normalize(text: str) -> str:
    """Compare text, not formatting: same Unicode form, no quotation marks, lower case, single spaces."""
    text = OUTER_MARK.sub("", unicodedata.normalize("NFKC", text))
    return " ".join(INNER_MARK.sub("'", text).casefold().split())


def pieces(evidence: str) -> list[str]:
    """The quoted pieces worth checking, without ids, outer quotes and end punctuation."""
    found = []
    for piece in PIECE_BREAK.split(CHUNK_ID.sub(" ", evidence)):
        piece = normalize(piece).lstrip(EDGE).rstrip(EDGE + END)
        if len(piece.split()) >= MIN_WORDS:
            found.append(piece)
    return found


def is_joined_quote(piece: str, rules: str) -> bool:
    """True if the whole piece is a row of exact quotes, each at least JOINED_WORDS long. Models join
    two quotes with a space; with a line break between them they were always checked one by one."""
    words = piece.split()
    ends = {0}  # word positions that a row of exact quotes can reach
    for start in range(len(words)):
        if start not in ends:
            continue
        for end in range(start + JOINED_WORDS, len(words) + 1):
            if " ".join(words[start:end]).rstrip(EDGE + END) not in rules:
                break  # a longer part cannot be in the rules either
            ends.add(end)
    return len(words) in ends


def is_grounded(evidence: str, rule_texts: list[str]) -> bool:
    """True if there is evidence and every piece of it appears word for word in the rules."""
    quoted = pieces(evidence)
    rules = normalize("\n".join(rule_texts))
    return bool(quoted) and all(p in rules or is_joined_quote(p, rules) for p in quoted)

"""Check in plain code that every link, e-mail address and phone number the AI writes comes from the
retrieved rules (docs/decisions/0019).

A wrong one sends the student to the wrong place, and an advisor-style reply that gives next steps
names them more often. Plain numbers are not checked: a calculated result (a GPA) is never in a rule.
A university web page is not checked by staff (docs/decisions/0024): from a page only official
contacts count, so a poisoned page cannot send students to an outside address."""

import re
from collections.abc import Sequence

from helpdesk.domain.grounding import normalize

EMAIL = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")
# Without "https://" or a path, only these endings make a link, so "Madde 4.2" or a typo like
# "kayıt.bitti" is never taken for one. Endings that are also words (de, ve, me, to) are left out.
ENDINGS = (
    "tr|com|net|org|edu|gov|info|io|eu|co|xyz|app|dev|ai|site|online|website|space|page|link|click"
    "|top|shop|store|live|club|icu|vip|biz|pro|tech|cloud|ly|gl|gd|gg|cc|ru|cn|su|pw|tk|ml|cf|gq"
)
REST = r"[^\s<>\"'()\[\]“”‘’]*"  # the path, up to a space, a quote mark or a bracket
# A host starts at a word's start and has at most 10 parts, so an odd text cannot make this slow.
LINK = re.compile(
    rf"\w+://{REST}"  # a written-out address counts whatever its ending is
    # A known ending, then all that follows it: "bilecik.edu.tr.evil.zip" is not "bilecik.edu.tr".
    rf"|(?<![\w-])(?:[\w-]+\.){{1,10}}(?:{ENDINGS})\b(?:\.[\w-]+)*(?::\d+)?(?:[/?#]{REST})?"
    rf"|(?<![\w.-])(?:[^\W\d][\w-]*\.){{1,10}}(?-i:[A-Za-z]{{2,}})/\w{REST}"  # any ending with a path: t.me/x
    rf"|(?<![\w.])\d{{1,3}}(?:\.\d{{1,3}}){{3}}(?![\w.]*\w)(?::\d+)?(?:/{REST})?",  # an IP address
    re.IGNORECASE,
)
# A Turkish number: optional +90 or 0, an area code, then 3-2-2 digits, spaced or not.
PHONE = re.compile(r"(?<!\d)(?:\+?90[\s-]?)?\(?0?\d{3}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)")
TRAILING = ".,;:!?/"


def _bare_link(text: str) -> str:
    """The same address however it is written: no scheme, no "www.", no trailing slash."""
    text = re.sub(r"https?://|www\.", "", normalize(text))
    return text.rstrip(TRAILING)


def _phone_digits(text: str) -> str:
    """The last 10 digits: "+90 (228) 214-26-05" and "0228 214 26 05" are the same number."""
    return re.sub(r"\D", "", text)[-10:]


def _official_host(link: str) -> bool:
    host = re.split(r"[/?#:\\]", _bare_link(link))[0]
    return host == "bilecik.edu.tr" or host.endswith((".bilecik.edu.tr", ".gov.tr"))


def _is_known(link: str, known: set[str]) -> bool:
    """The same address, the start of a known one, or its main site ("bilecik.edu.tr" for
    "obs.bilecik.edu.tr"). Whole parts are compared: "al.bilecik.edu.tr" is not "portal.bilecik..."."""
    return any(f".{_bare_link(link)}/" in f".{address}/" for address in known)


def official_contacts(page: str) -> list[str]:
    """The page's university e-mail addresses, university or state (.gov.tr) links and Bilecik
    (0228) phone numbers: the only contacts an unchecked page may vouch for."""
    emails = [e for e in EMAIL.findall(page) if normalize(e).endswith("@bilecik.edu.tr")]
    rest = EMAIL.sub(" ", page)
    phones = [p for p in PHONE.findall(rest) if _phone_digits(p).startswith("228")]
    links = [m.group() for m in LINK.finditer(rest) if _official_host(m.group())]
    return emails + phones + links


def unverified_facts(text: str, rule_texts: list[str], page_texts: Sequence[str] = ()) -> list[str]:
    """The links, e-mail addresses and phone numbers in `text` that no rule contains, as written;
    from `page_texts` only the official ones count."""
    rules = "\n".join(rule_texts + [c for page in page_texts for c in official_contacts(page)])
    known_emails = {normalize(e) for e in EMAIL.findall(rules)}
    known_phones = {_phone_digits(p) for p in PHONE.findall(rules)}
    known_links = {_bare_link(m.group()) for m in LINK.finditer(EMAIL.sub(" ", rules))}

    found = [e for e in EMAIL.findall(text) if normalize(e) not in known_emails]
    rest = EMAIL.sub(" ", text)  # an address's domain is not a separate link
    found += [p for p in PHONE.findall(rest) if _phone_digits(p) not in known_phones]
    for match in LINK.finditer(rest):
        link = match.group().rstrip(TRAILING)
        if not _is_known(link, known_links):
            found.append(link)
    return found

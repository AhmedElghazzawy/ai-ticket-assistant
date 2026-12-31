"""A piece of an official document, as the search finds it and the answer cites it. Plain data:
the AI step, the search and the storage all use it, so it lives below all of them."""

from pydantic import BaseModel, ConfigDict

from helpdesk.domain.offices import OfficeId

# Ids of pages read live from the university site start with this (docs/decisions/0024): "web#1".
WEB_PREFIX = "web#"


def is_web(chunk_id: str) -> bool:
    """A page from the university site, not a document checked for this helpdesk."""
    return chunk_id.startswith(WEB_PREFIX)


class Chunk(BaseModel):
    """One searchable piece of a document: a single rule with its heading."""

    id: str  # e.g. "sinavlar.tr#3": document name, language, section number
    doc: str  # e.g. "sinavlar": the same for the TR and EN versions
    language: str  # "tr" or "en"
    title: str  # the document title (first "# " line)
    source: str  # the official source line, so answers can cite it
    url: str  # the official link (the "- Bağlantı:" / "- Link:" line), so readers can check it
    text: str  # the section heading and its text

    @property
    def section(self) -> str:
        """The section heading, e.g. "Bütünleme sınavı (Madde 19)"."""
        return self.text.splitlines()[0].strip()

    @property
    def checked_text(self) -> str:
        """What the answer may quote and link to: for a web page also its own address, which our code
        built and the model was shown (a document's address is on its source card instead)."""
        return f"{self.text}\n{self.url}" if is_web(self.id) else self.text


class SiteQuery(BaseModel):
    """What to look for on the university's sites (docs/decisions/0024, 0034): words the classifier
    wrote, never the student's own text."""

    model_config = ConfigDict(frozen=True)

    terms: list[str]  # Turkish words for a page title
    office: OfficeId
    unit: str = ""  # the official name of the department, faculty or unit the question is about
    course: str = ""  # the Turkish name or the code of the course it is about

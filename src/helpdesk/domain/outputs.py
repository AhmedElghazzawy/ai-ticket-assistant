"""What the model must return, as pydantic schemas. Gemini gets them as its response schema, and
the decision reads them: plain data, so the domain never depends on the AI layer."""

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.domain.tickets import Category, Priority


class Classification(BaseModel):
    """The model's answer for one ticket. `reason` comes first on purpose: think, then decide."""

    model_config = ConfigDict(extra="forbid", strict=True)

    reason: str = Field(
        description="1-2 short sentences in English: which rules from the rulebook apply and why."
    )
    category: Category
    priority: Priority
    escalate: bool
    # Used only when the documents miss: the university site is searched by page title (ADR 0024).
    search_terms: list[str] = Field(
        default_factory=list,
        description="One or two short Turkish search words (1-3 words each) that would appear in the "
        "title of the official BŞEÜ web page about this problem, e.g. 'yatay geçiş' or 'katkı payı'; "
        "an empty list if the ticket names no topic.",
    )
    # The site of this unit and the page of this course are read too (ADR 0034).
    unit: str = Field(
        default="",
        description="The official Turkish name of the BŞEÜ department, faculty, school or unit whose "
        "own page would answer the question, e.g. 'Bilgisayar Mühendisliği'; an empty string if the "
        "ticket names none.",
    )
    course: str = Field(
        default="",
        description="Only if the ticket asks about one course (who teaches it, its content, credits "
        "or semester): its Turkish name as in the curriculum, or its code, e.g. 'Veri Yapıları'; "
        "otherwise an empty string.",
    )


class Answer(BaseModel):
    """The model's grounded answer. `evidence` comes first: quote the rule, then decide, then write."""

    model_config = ConfigDict(extra="forbid", strict=True)

    evidence: str = Field(
        description="The exact sentence(s) copied from the rules that answer the ticket, or an empty string if none do."
    )
    covered: bool = Field(
        description="True if the rules answer every separate problem in the ticket; a missing side "
        "detail of the same question does not count as a separate problem."
    )
    general_question: bool = Field(
        default=False,
        description="True only if the message needs no university office at all: a study, computer, "
        "career, everyday or small-talk question. False if a university rule, record, person, place, "
        "date, fee or system plays any part, if somebody may be at risk, or if you are not sure.",
    )
    # The university's sites are searched for it, also when `covered` is true (ADR 0034).
    look_up: bool = Field(
        default=False,
        description="True if the student asks for a fact the rules do not give but a BŞEÜ web page may: "
        "a date, a timetable, an exam programme, an announcement, who teaches a course or works "
        "somewhere, what a course contains. Also true if the rules only say where it is published. "
        "False if the rules give the fact itself.",
    )
    reply: str = Field(
        description="The answer explained in plain words, with numbered steps when the student must "
        "act, using only facts from the rules."
    )
    sources: list[str] = Field(
        description="The ids of the rules used (e.g. 'sinavlar.tr#4'); empty if not covered."
    )
    general_help: str = Field(
        description="General advice for the parts the rules do not answer, with no BŞEÜ-specific "
        "facts; an empty string if the rules answer everything. The page labels it as not official."
    )
    follow_up: str = Field(
        default="",
        description="Only if the ticket is too vague to know the problem (no system, no error, no "
        "question): one or two short questions asking exactly what is missing; otherwise an empty "
        "string. The student can answer once, in the same ticket.",
    )

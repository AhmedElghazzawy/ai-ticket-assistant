"""The real BŞEÜ offices and which category each one handles."""

from typing import Literal

from pydantic import BaseModel

from helpdesk.domain.tickets import Category

# The real BŞEÜ offices (docs/PROJECT_BRIEF.md). IDs travel through the system; the page shows the name
# in the reader's language.
OfficeId = Literal["it", "student_affairs", "fees", "sks", "duty"]

OFFICE_OF: dict[Category, OfficeId] = {
    "account_access": "it",
    "it_support": "it",
    "registration": "student_affairs",
    "academic_records": "student_affairs",
    "billing": "fees",
    "campus_life": "sks",
    "other": "duty",
}

OFFICE_NAMES: dict[str, dict[OfficeId, str]] = {
    "tr": {
        "it": "Bilgi İşlem Daire Başkanlığı",
        "student_affairs": "Öğrenci İşleri Daire Başkanlığı",
        "fees": "Öğrenci İşleri, İstatistik Disiplin ve Harçlar Şube Müdürlüğü",
        "sks": "Sağlık, Kültür ve Spor (SKS) Daire Başkanlığı",
        "duty": "Öğrenci İşleri nöbetçi personeli",
    },
    "en": {
        "it": "IT Department (Bilgi İşlem)",
        "student_affairs": "Student Affairs (Öğrenci İşleri)",
        "fees": "Student Affairs, Fees Office (Harçlar Şube Müdürlüğü)",
        "sks": "Health, Culture and Sports Office (SKS)",
        "duty": "Student Affairs duty staff",
    },
}


class OfficeContact(BaseModel):
    """An office's official phone and e-mail, copied from its own contact page (`source`)."""

    phone: str
    email: str
    source: str


# Shown by code to a forwarded student, so whom to call never depends on the model or on retrieval.
# Checked on each office's contact page on 2026-12-07; the "Belgegeçer" numbers there are faxes and
# are left out. The fees office and the duty staff are part of Student Affairs.
_STUDENT_AFFAIRS = OfficeContact(
    phone="0228 214 10 71",
    email="ogrenciisleri@bilecik.edu.tr",
    source="https://bilecik.edu.tr/ogrenciisleri/Icerik/iletişim_518b1",
)
OFFICE_CONTACTS: dict[OfficeId, OfficeContact] = {
    "it": OfficeContact(
        phone="0228 214 10 41",
        email="bilgiislem@bilecik.edu.tr",
        source="https://bilecik.edu.tr/bilgiislem/Icerik/İletişim_997cf",
    ),
    "student_affairs": _STUDENT_AFFAIRS,
    "fees": _STUDENT_AFFAIRS,
    "sks": OfficeContact(
        phone="0228 214 10 91",
        email="saglikkultur@bilecik.edu.tr",
        source="https://bilecik.edu.tr/sks/Icerik/iletisim_97f",
    ),
    "duty": _STUDENT_AFFAIRS,
}

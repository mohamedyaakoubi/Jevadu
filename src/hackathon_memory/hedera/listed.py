"""The hackathons that a registration may name although the collection holds none of their
projects (design 9.3).

A registration names a hackathon of a list, so that all the teams of one hackathon name it the
same way: a name typed by each team would be spelled in many ways, and days typed by each team
would differ too. The events of the collection are in the list. A hackathon that is not in the
collection is added here by hand, once, from its organiser's own announcement; its days stay
empty until the organiser gives them.

A hackathon held on many campuses is one entry of the list, whose days run from the first day of
its earliest campus to the last day of its latest one, and each campus is an entry of its own
under it (`within`). A check may name the whole hackathon, or narrow it to one campus, whose days
are its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Listed:
    key: str  # how the register names it
    name: str
    first: date | None = None  # the first day the teams may build
    last: date | None = None  # the last day they may submit
    within: str | None = None  # the key of the hackathon that this campus is part of
    campus: str = ""  # a campus's short name, as the list of campuses shows it


CROSS_CAMPUS = "listed/hedera-cross-campus-challenge-2026"


def _campus(slug: str, short: str, first: date, last: date) -> Listed:
    return Listed(f"listed/{slug}-campus-edition-2026", f"{short} Campus Edition 2026", first,
                  last, within=CROSS_CAMPUS, campus=short)  # fmt: skip


# The campus editions of the Hedera Cross Campus Challenge 2026, as 4hacks gives them (its API,
# read on 21 December 2026). The first day is the day the campus's registration opened, the first
# day its teams may build; the last day is the day its submission closes. The times of 4hacks are
# in UTC and are counted here on the campus's own clock: UTC+1 in Tunisia and Morocco, UTC+3 for
# TED University in Turkey. The FSS key and name are those of the first list (October 2026), since
# a record on the ledger names it so.
CAMPUSES = (
    _campus("al-akhawayn", "Al Akhawayn University", date(2026, 9, 18), date(2026, 12, 9)),
    _campus("emi", "EMI", date(2026, 8, 3), date(2026, 12, 10)),
    _campus("enib", "ENIB", date(2026, 9, 29), date(2026, 12, 9)),
    _campus("enis", "ENIS", date(2026, 8, 26), date(2026, 10, 3)),
    _campus("esen", "ESEN", date(2026, 8, 18), date(2026, 9, 19)),
    _campus("esgitech", "ESGITECH", date(2026, 10, 5), date(2026, 10, 20)),
    _campus("esprit", "ESPRIT", date(2026, 8, 7), date(2026, 11, 25)),
    _campus("fss", "FSS", date(2026, 8, 10), date(2026, 12, 8)),
    _campus("ihec-carthage", "IHEC Carthage", date(2026, 8, 14), date(2026, 11, 14)),
    _campus("ihec-sousse", "IHEC Sousse", date(2026, 10, 3), date(2026, 11, 14)),
    _campus("imset", "IMSET", date(2026, 8, 5), date(2026, 10, 28)),
    _campus("inpt", "INPT", date(2026, 9, 2), date(2026, 11, 14)),
    _campus("insat", "INSAT", date(2026, 8, 26), date(2026, 11, 20)),
    _campus("isg-sousse", "ISG Sousse", date(2026, 7, 30), date(2026, 12, 1)),
    _campus("isgt", "ISGT", date(2026, 9, 10), date(2026, 10, 24)),
    _campus("islaib", "ISLAIB, Université de Jendouba", date(2026, 8, 14), date(2026, 11, 11)),
    _campus("msb", "MSB & MedTech", date(2026, 8, 7), date(2026, 10, 10)),
    _campus("tbs", "TBS", date(2026, 8, 6), date(2026, 9, 19)),
    _campus("ted", "TED University", date(2026, 8, 21), date(2026, 10, 3)),
    _campus("univgb", "UNIVGB, Université de Gabès", date(2026, 8, 11), date(2026, 10, 21)),
    _campus("usmba", "USMBA", date(2026, 8, 6), date(2026, 9, 26)),
)

LISTED = (
    Listed(
        CROSS_CAMPUS,
        "Hedera Cross Campus Challenge 2026",
        first=min(one.first for one in CAMPUSES if one.first),
        last=max(one.last for one in CAMPUSES if one.last),
    ),
    *CAMPUSES,
)


def listed(key: str) -> Listed | None:
    """The hackathon of the list with this key, or None."""
    return next((one for one in LISTED if one.key == key), None)


def campuses(key: str) -> tuple[Listed, ...]:
    """The campuses of a hackathon of the list, by name; none for a hackathon of one place."""
    return tuple(sorted((one for one in LISTED if one.within == key), key=lambda one: one.campus))


def narrowed(event: str, campus: str) -> str:
    """The hackathon that a check names: the campus, when one of the chosen hackathon's campuses
    is given, else the hackathon as chosen. A campus of another hackathon is left out."""
    one = listed(campus) if campus else None
    return one.key if one is not None and one.within == event else event

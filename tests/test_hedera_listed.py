"""The hackathons that a registration may name beyond the collection (hedera/listed.py)."""

from __future__ import annotations

from datetime import date

from hackathon_memory.hedera import registry
from hackathon_memory.hedera.listed import (
    CAMPUSES,
    CROSS_CAMPUS,
    LISTED,
    campuses,
    listed,
    narrowed,
)


def test_every_hackathon_of_the_list_has_a_key_that_a_record_accepts() -> None:
    assert LISTED and len({one.key for one in LISTED}) == len(LISTED)
    for one in LISTED:
        registry.record(one.key, "a" * 64, "b" * 40)  # refused if the key had another form
        assert listed(one.key) is one
        assert one.first is None or one.last is None or one.first <= one.last
    assert listed("days/2026-10-01/2026-10-20") is None


def test_the_fss_campus_runs_from_its_registration_to_the_end_of_its_submission() -> None:
    """4hacks, read on 21 December 2026: its registration opened on 10 August 2026, and its
    submission closes on 8 December 2026 (extended on 1 December). Its key is the one that a record
    on the ledger already names."""
    fss = listed("listed/fss-campus-edition-2026")
    assert fss is not None and fss.first == date(2026, 8, 10) and fss.last == date(2026, 12, 8)
    assert fss.within == CROSS_CAMPUS and fss.campus == "FSS"


def test_the_challenge_runs_from_its_earliest_campus_to_its_latest() -> None:
    challenge = listed(CROSS_CAMPUS)
    assert challenge is not None and challenge.within is None
    assert len(CAMPUSES) == 21 and campuses(CROSS_CAMPUS) == tuple(
        sorted(CAMPUSES, key=lambda one: one.campus)
    )
    assert challenge.first == date(2026, 7, 30)  # ISG Sousse opened its registration first
    assert challenge.last == date(2026, 12, 10)  # EMI closed its submission last
    assert all(challenge.first <= one.first <= one.last <= challenge.last for one in CAMPUSES)
    assert campuses("listed/fss-campus-edition-2026") == ()


def test_a_campus_narrows_only_its_own_hackathon() -> None:
    fss = "listed/fss-campus-edition-2026"
    assert narrowed(CROSS_CAMPUS, fss) == fss
    assert narrowed(CROSS_CAMPUS, "") == CROSS_CAMPUS  # all campuses
    assert narrowed("12", fss) == "12"  # a campus of another hackathon is left out
    assert narrowed(CROSS_CAMPUS, "listed/nowhere") == CROSS_CAMPUS
    assert narrowed(fss, "") == fss  # a link that names the campus itself

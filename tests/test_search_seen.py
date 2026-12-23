"""Projects linked across events by their code or a Hedera ID (search/seen.py, design 8.4)."""

from __future__ import annotations

import random

import psycopg
import pytest

from hackathon_memory.db.migrate import migrate
from hackathon_memory.db.public_services import public_keys
from hackathon_memory.search import seen
from hackathon_memory.search.seen import Member, groups, links

A, B = ("ethglobal.com", "a"), ("ethglobal.com", "b")


def test_the_same_repository_at_two_events_links_the_projects() -> None:
    members = [Member(1, A, 10), Member(2, B, 10), Member(3, B, 11)]
    assert groups(members, []) == [[1, 2]]


def test_projects_of_one_event_are_not_a_group() -> None:
    assert groups([Member(1, A, 10), Member(2, A, 10)], []) == []


def test_the_same_hedera_id_links_the_projects() -> None:
    members = [Member(1, A, 10), Member(2, B, 11)]
    assert groups(members, [(1, "testnet:0.0.5"), (2, "testnet:0.0.5")]) == [[1, 2]]
    # The same number on the other network is another thing (design 7.1).
    assert groups(members, [(1, "testnet:0.0.5"), (2, "mainnet:0.0.5")]) == []


def test_an_id_that_many_projects_name_links_nothing() -> None:
    members = [Member(n, ("ethglobal.com", f"e{n}"), 10 + n) for n in range(1, 7)]  # six events
    found = [(1, "testnet:0.0.9"), (4, "testnet:0.0.9")]  # the ledger found it for two
    named = [(n, "testnet:0.0.9") for n in range(1, 7)]  # six projects with other code name it
    assert groups(members, found, named) == []
    assert groups(members, found, named[:3]) == [[1, 4]]  # three: not yet a shared service


def test_an_id_that_two_teams_name_at_one_event_links_nothing() -> None:
    """Teams of one hackathon that name one account most likely use a service; they are not one
    team (three teams of one event named one account of the main network, 18 October 2026)."""
    members = [Member(1, A, 11), Member(2, A, 12), Member(3, B, 13)]
    found = [(1, "mainnet:0.0.7"), (2, "mainnet:0.0.7"), (3, "mainnet:0.0.7")]
    assert groups(members, found) == []
    # One code at one event counts once: the same team, back at another event, still links.
    members = [Member(1, A, 11), Member(2, A, 11), Member(3, B, 13)]
    assert groups(members, found) == [[1, 2, 3]]


def test_the_links_of_one_project_say_why() -> None:
    members = [Member(1, A, 10), Member(2, B, 10), Member(3, B, 11), Member(4, A, 12)]
    found = [(1, "testnet:0.0.5"), (3, "testnet:0.0.5"), (2, "mainnet:0.0.7"), (4, "mainnet:0.0.7")]
    assert links(members, found, found, 1) == [(2, "repository"), (3, "testnet:0.0.5")]
    assert links(members, found, found, 4) == [(2, "mainnet:0.0.7")]
    assert links(members, found, found, 99) == []  # no such project
    # A fifth team at the first event names the ID too: a shared service, which links nothing.
    named = [*found, (5, "testnet:0.0.5")]
    assert links([*members, Member(5, A, 13)], found, named, 1) == [(2, "repository")]


def test_a_name_alone_links_nothing() -> None:
    assert groups([Member(1, A, None), Member(2, B, None)], []) == []


def test_a_public_service_that_its_owner_lists_links_nothing() -> None:
    """Two teams at two events that both read Pyth's price oracle are not the same team
    (migration 0022, 29 October 2026)."""
    members = [Member(1, A, 10), Member(2, B, 11)]
    found = [(1, "testnet:0.0.3042133"), (2, "testnet:0.0.3042133")]
    assert groups(members, found) == [[1, 2]]
    assert groups(members, found, public={"testnet:0.0.3042133"}) == []
    assert links(members, found, found, 1, public={"testnet:0.0.3042133"}) == []


def test_an_account_links_no_group_but_its_link_says_so() -> None:
    """A builder keeps one testnet account for every project: two projects of two hackathons
    that use it share a builder, not a project (projects 164 and 837, 1 November 2026)."""
    members = [Member(1, A, 10), Member(2, B, 11)]
    found = [(1, "testnet:0.0.4729347"), (2, "testnet:0.0.4729347")]
    accounts = {"testnet:0.0.4729347"}
    assert groups(members, found) == [[1, 2]]  # any other kind of ID joins them
    assert groups(members, found, accounts=accounts) == []
    assert links(members, found, found, 1, accounts=accounts) == [
        (2, "account:testnet:0.0.4729347")
    ]


def test_a_project_that_shares_more_than_an_account_says_the_stronger_link() -> None:
    members = [Member(1, A, 10), Member(2, B, 11)]
    account, topic = "testnet:0.0.100", "testnet:0.0.5"  # the account sorts first by its number
    found = [(1, account), (2, account), (1, topic), (2, topic)]
    assert groups(members, found, accounts={account}) == [[1, 2]]  # the topic joins them
    assert links(members, found, found, 1, accounts={account}) == [(2, topic)]


def invented_links(database: str, seed: int) -> list[int]:
    """60 invented projects at 6 events: some share a repository, and they name 40 IDs in all, on
    two networks, that the ledger found as a topic or an account, or did not find."""
    chance = random.Random(seed)  # noqa: S311 - invented links, not a secret
    migrate(database)
    with psycopg.connect(database) as conn:
        conn.execute("INSERT INTO events (site, slug, name) SELECT 'ethglobal.com', "
                     "'e' || n, 'E' || n FROM generate_series(1, 6) n")  # fmt: skip
        conn.execute("INSERT INTO repositories (url) SELECT 'https://github.com/sample-org/r' || n "
                     "FROM generate_series(1, 45) n")  # fmt: skip
        events = [one for (one,) in conn.execute("SELECT id FROM events ORDER BY id")]
        codes = [one for (one,) in conn.execute("SELECT id FROM repositories ORDER BY id")]
        ids = [conn.execute(
            "INSERT INTO projects (site, page_url, site_key, entry_kind, event_id, name, "
            "short_line, prize_state, has_video, page_sha256, parser, repository_id) VALUES "
            "('ethglobal.com', %s, %s, 'full_card', %s, %s, '', 'no_prize', false, "
            "repeat('a', 64), 'test', %s) RETURNING id",
            (f"https://ethglobal.com/showcase/p{n}", f"p{n}", chance.choice(events), f"P{n}",
             chance.choice([None, *codes])),
        ).fetchone()[0] for n in range(60)]  # fmt: skip
        for n in range(40):
            for network in ("testnet", "mainnet"):
                kind = chance.choice(["topic", "account", None])
                conn.execute(
                    "INSERT INTO ledger_facts (entity_id, network, asked_at, found, kind, "
                    "ledger_id) VALUES (%s, %s, now(), %s, %s, %s)",
                    (f"0.0.{5000 + n}", network, kind is not None, kind,
                     f"0.0.{5000 + n - n % 2}" if kind else None),  # two names of one thing
                )  # fmt: skip
        for pid in ids:
            for n in chance.sample(range(40), chance.choice([0, 1, 1, 2, 3])):
                (named,) = conn.execute(
                    "INSERT INTO hedera_ids (project_id, entity_id, network, said_kind, found_in, "
                    "words_around, in_hashscan_link) VALUES (%s, %s, NULL, 'topic', 'readme', '', "
                    "false) RETURNING id", (pid, f"0.0.{5000 + n}")).fetchone()  # fmt: skip
                for network in chance.sample(["testnet", "mainnet"], chance.choice([0, 1, 2])):
                    conn.execute("INSERT INTO id_checks (hedera_id, network, status) "
                                 "VALUES (%s, %s, %s)", (named, network, chance.choice(
                                     ["proof_found", "found_but_empty", "not_found"])))  # fmt: skip
    return ids


@pytest.mark.integration
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_only_what_can_link_two_projects_is_read_and_every_link_is_found(
    empty_database: str, seed: int
) -> None:
    """The database sends only the IDs that the ledger found for two projects or more, and who
    names them (23 December 2026): the groups and the links are those of the whole collection."""
    every = invented_links(empty_database, seed)
    with psycopg.connect(empty_database) as conn:
        members = [Member(pid, (site, slug), code) for pid, site, slug, code in conn.execute(
            "SELECT p.id, e.site, e.slug, p.repository_id FROM projects p "
            "JOIN events e ON e.id = p.event_id")]  # fmt: skip
        ids = conn.execute(seen._FOUND, (list(seen.CONFIRMED),)).fetchall()
        named = [(pid, key) for pid, key, *_ in conn.execute(seen._NAMED).fetchall()]
        accounts = {key for (key,) in conn.execute(seen._ACCOUNTS).fetchall()}
        public = public_keys(conn)
        read = seen._collection(conn)
    together = groups(members, ids, named, public, accounts)
    assert together and seen.came_back(empty_database) == together
    linked = {pid: links(members, ids, named, pid, public, accounts) for pid in every}
    assert any(linked.values()) and seen.links_within(empty_database, every) == linked
    assert len(read[1]) < len(ids) and len(read[2]) < len(named)  # less is read

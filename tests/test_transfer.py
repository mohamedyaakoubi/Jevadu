"""How much a page makes the database send (design 12.5, 23 December 2026).

The hosted database of the public copy may send 5 GB in a month, and crawlers that opened the graph
used them up: on a new copy of the site, one graph made it send 21.7 MB. Here each page is counted
on an invented collection of 120 projects, on a copy of the site that has nothing in its memory.
"""

from __future__ import annotations

from pathlib import Path

import psycopg
import pytest
from psycopg.types.json import Jsonb
from pydantic import SecretStr

from hackathon_memory.db.migrate import migrate
from hackathon_memory.llm.card_form import INSTRUCTIONS_VERSION
from hackathon_memory.search import closeness, filters, kept_graphs
from hackathon_memory.settings import Settings
from hackathon_memory.web import app as web_app
from hackathon_memory.web.data import FIELD_TITLES, summaries
from searchfakes import google

pytestmark = [
    pytest.mark.integration,
    pytest.mark.filterwarnings("ignore:Using `httpx` with `starlette.testclient`"),
]
PROJECTS = 120  # more than kept_graphs.LONG
# What a page may cost: a fixed part for its own card, and a part for each project of the
# collection. The real collection of 933 projects took 573 KB for its dearest page, the graph on a
# new copy of the site: 614 bytes for each project (measured on 23 December 2026).
MOST = 60_000 + 1_000 * PROJECTS


def crowd(database: str) -> None:
    """The invented projects, each with a long text, a card whose sentence has long quotes, three
    IDs of its own that the ledger found, and an embedding."""
    settings = Settings(_env_file=None)
    said = {"label": "stated", "value": "It does an invented thing.", "state": "kept", "why": "",
            "quotes": ["a long quote of the page " * 40] * 3, "removed": 0}  # fmt: skip
    payments = {**said, "value": "Payments"}
    migrate(database)
    with psycopg.connect(database) as conn:
        conn.execute(
            "INSERT INTO events (site, slug, name, starts_at, ends_on) SELECT 'ethglobal.com', "
            "'event-' || n, 'Invented Event ' || n, timestamptz '2025-01-10 12:00Z' + "
            "n * interval '60 days', date '2025-01-12' + n * 60 FROM generate_series(1, 4) AS n"
        )
        conn.execute(
            "INSERT INTO projects (site, page_url, site_key, entry_kind, event_id, name, "
            "short_line, prize_state, has_video, page_sha256, parser, proof_status) "
            "SELECT 'ethglobal.com', 'https://ethglobal.com/showcase/invented-' || n, "
            "'invented-' || n, 'full_card', e.id, 'Invented ' || n, 'An invented line.', "
            "'no_prize', false, repeat('a', 64), 'test', 'proof_found' "
            "FROM generate_series(1, %s) AS n JOIN events e ON e.slug = 'event-' || (n %% 4 + 1)",
            (PROJECTS,),
        )
        conn.execute(
            "INSERT INTO sections (project_id, position, kind, title, body, blocks) "
            "SELECT id, 1, 'description', 'Description', "
            "repeat('A long text of an invented page. ', 600), '[]' FROM projects"
        )
        conn.execute(
            "INSERT INTO cards (project_id, model, instructions_version, thinking_level, "
            "input_sha256, fields, answer, quotes_given, quotes_found, fields_dropped, attempts) "
            "SELECT id, %s, %s, 'HIGH', repeat('b', 64), %s, '{}', 3, 3, 0, 1 FROM projects",
            (settings.gemini_rewrite_model, INSTRUCTIONS_VERSION,
             Jsonb({**dict.fromkeys(FIELD_TITLES, said), "category": payments})),
        )  # fmt: skip
        conn.execute(
            "INSERT INTO project_embeddings (project_id, text_kind, model, text_sha256, "
            "embedding) SELECT p.id, 'page', %s, encode(sha256(p.name::bytea), 'hex'), "
            "(SELECT array_agg(sin(p.id * d) ORDER BY d) FROM generate_series(1, 3072) AS d)"
            "::vector FROM projects p",
            (settings.gemini_embedding_model,),
        )
        conn.execute(
            "INSERT INTO hedera_ids (project_id, entity_id, network, said_kind, found_in, "
            "words_around, in_hashscan_link) SELECT p.id, '0.0.' || (3000000 + 3 * p.id + n), "
            "'testnet', 'topic', 'readme', '', false FROM projects p, generate_series(1, 3) AS n"
        )
        conn.execute("INSERT INTO id_checks (hedera_id, network, status) "
                     "SELECT id, 'testnet', 'proof_found' FROM hedera_ids")  # fmt: skip
        conn.execute(
            "INSERT INTO ledger_facts (entity_id, network, asked_at, found, kind, ledger_id) "
            "SELECT entity_id, 'testnet', now(), true, 'topic', entity_id FROM hedera_ids"
        )


class Sent:
    """The bytes of the rows that the database sent, from every connection."""

    def __init__(self) -> None:
        self.bytes = 0


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> Sent:
    counted = Sent()

    class Weighed(psycopg.Cursor):
        def execute(self, *args: object, **more: object) -> psycopg.Cursor:
            done = super().execute(*args, **more)
            rows = self.pgresult
            for row in range(rows.ntuples if rows is not None else 0):
                counted.bytes += sum(len(rows.get_value(row, column) or b"") + 4
                                     for column in range(rows.nfields)) + 7  # fmt: skip
            return done

    connect = psycopg.connect
    monkeypatch.setattr(psycopg, "connect", lambda *args, **more: connect(
        *args, **{"cursor_factory": Weighed, **more}))  # fmt: skip
    return counted


@pytest.fixture
def new_copy(empty_database: str, tmp_path: Path):  # noqa: ANN201
    """Makes a new copy of the public site on the crowd, as the host does: nothing in memory."""
    from fastapi.testclient import TestClient

    crowd(empty_database)
    settings = Settings(_env_file=None, database_url=empty_database, public_salt=SecretStr("s"),
                        data_dir=str(tmp_path / "data"))  # fmt: skip
    client, _, _ = google()
    return lambda: TestClient(web_app.create_app(
        settings, google=client, llm=client, public=True, serverless=True))  # fmt: skip


@pytest.mark.parametrize("page", [
    "/", "/?page=2", "/?open={id}", "/project/{id}", "/project/{id}/panel", "/?view=graph",
    "/?view=graph&open={id}", "/?view=charts", "/?view=mainnet",
])  # fmt: skip
def test_no_page_makes_the_database_send_much(new_copy, sent, empty_database, page) -> None:  # noqa: ANN001
    with psycopg.connect(empty_database) as conn:
        (project,) = conn.execute("SELECT max(id) FROM projects").fetchone()
    if "view=graph" in page:
        assert new_copy().get("/?view=graph").status_code == 200  # some copy drew it before
    copy = new_copy()
    sent.bytes = 0
    assert copy.get(page.format(id=project)).status_code == 200
    assert 0 < sent.bytes < MOST


def test_another_copy_of_the_site_reads_the_groups_of_a_long_list(new_copy, monkeypatch) -> None:  # noqa: ANN001
    """The first copy that draws the graph keeps its groups in the database: another copy shows
    the same page and never asks for the similarity of each pair."""
    first = new_copy().get("/?view=graph").text
    assert f"{PROJECTS} projects" in first

    def refused(*_: object, **__: object) -> None:
        raise AssertionError("the similarity of each pair was asked for again")

    monkeypatch.setattr(closeness, "similarities", refused)
    assert new_copy().get("/?view=graph").text == first


def test_a_database_that_cannot_keep_the_groups_stops_no_graph(new_copy, monkeypatch) -> None:  # noqa: ANN001
    def refused(*_: object, **__: object) -> None:
        raise psycopg.errors.ReadOnlySqlTransaction("cannot execute INSERT")

    monkeypatch.setattr(kept_graphs, "keep", refused)
    page = new_copy().get("/?view=graph")
    assert page.status_code == 200 and f"{PROJECTS} projects" in page.text


def test_the_text_of_a_page_comes_only_where_the_card_keeps_no_sentence(new_copy, sent,
                                                                       empty_database) -> None:  # noqa: ANN001, E501  # fmt: skip
    with psycopg.connect(empty_database) as conn:
        (bare,) = conn.execute("DELETE FROM cards WHERE project_id = (SELECT min(project_id) "
                               "FROM cards) RETURNING project_id").fetchone()  # fmt: skip
        conn.execute("UPDATE projects SET short_line = '' WHERE id = %s", (bare,))
        ids = [pid for (pid,) in conn.execute("SELECT id FROM projects ORDER BY id")]
    settings = Settings(_env_file=None)
    sent.bytes = 0
    found = summaries(empty_database, ids, models=settings.card_models(),
                      version=INSTRUCTIONS_VERSION)  # fmt: skip
    assert found[bare].source == "page" and found[bare].text == "A long text of an invented page."
    assert {found[pid].text for pid in ids if pid != bare} == {"It does an invented thing."}
    assert sent.bytes < 20_000 + 100 * PROJECTS  # one text of 19,800 characters, and 119 lines


def test_the_hosted_copy_reads_the_facts_of_the_filters_every_ten_minutes(new_copy,
                                                                         monkeypatch) -> None:  # noqa: ANN001, E501  # fmt: skip
    read = []
    facts = filters.facts
    monkeypatch.setattr(filters, "facts", lambda *a, **k: read.append(1) or facts(*a, **k))
    copy = new_copy()
    for page in ("/", "/?page=2", "/?view=charts"):
        assert copy.get(page).status_code == 200
    assert len(read) == 1
    assert web_app.HOSTED_FACTS_SECONDS == 600 and web_app.FACTS_SECONDS == 60
    monkeypatch.setattr(web_app, "HOSTED_FACTS_SECONDS", -1)  # the ten minutes are over
    later = new_copy()
    assert later.get("/").status_code == 200
    before = len(read)
    assert later.get("/").status_code == 200 and len(read) > before

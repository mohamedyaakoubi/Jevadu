"""The groups of the graph of a long list on the public copy (design 8.6, 23 December 2026): the
first copy of the site that draws them keeps them in the database, for every other copy. On an
invented collection of 120 projects."""

from __future__ import annotations

from pathlib import Path

import psycopg
import pytest
from psycopg.types.json import Jsonb
from pydantic import SecretStr

from hackathon_memory.db.migrate import migrate
from hackathon_memory.llm.card_form import INSTRUCTIONS_VERSION
from hackathon_memory.search import closeness, kept_graphs
from hackathon_memory.settings import Settings
from hackathon_memory.web import app as web_app
from hackathon_memory.web.data import FIELD_TITLES
from searchfakes import google

pytestmark = [
    pytest.mark.integration,
    pytest.mark.filterwarnings("ignore:Using `httpx` with `starlette.testclient`"),
]
PROJECTS = 120  # more than kept_graphs.LONG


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

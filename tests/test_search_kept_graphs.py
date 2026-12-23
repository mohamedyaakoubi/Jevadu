"""The groups of the graph of a long list, kept in the database (search/kept_graphs.py, design
8.6): what comes back is what was kept, to the last bit, and only for the same list. Invented."""

from __future__ import annotations

import math

import psycopg
import pytest

from hackathon_memory.db.embeddings import EmbeddingStore
from hackathon_memory.llm.embeddings import Embedding
from hackathon_memory.search import closeness, kept_graphs
from searchfakes import ids_of, three_projects

pytestmark = pytest.mark.integration
MODEL = "a-model"


@pytest.fixture
def embedded(empty_database: str) -> tuple[str, list[int]]:
    """The three invented projects, each with an embedding, and their list."""
    database = three_projects(empty_database)
    ids = list(ids_of(database).values())
    for place, pid in enumerate(ids):
        turned = [math.cos(place / 3), math.sin(place / 3)] + [0.0] * 3070
        EmbeddingStore(database).save(pid, MODEL, f"{place}" * 64, Embedding(turned, 4, False))
    return database, ids


def test_what_comes_back_is_what_was_kept(embedded) -> None:  # noqa: ANN001
    database, ids = embedded
    order = ids[::-1]
    pairs = closeness.similarities(database, order, model=MODEL)
    made = closeness.grouping(order, pairs, 2)
    key = kept_graphs.fingerprint(database, order, model=MODEL)
    assert kept_graphs.read(database, key, order) is None
    kept_graphs.keep(database, key, order, made)
    kept_graphs.keep(database, key, order, made)  # another copy of the site, at the same moment
    assert kept_graphs.read(database, key, order) == made  # the same numbers, to the last bit
    assert set(made.typical) == set(order) - set(made.centres)


def test_another_list_model_or_text_has_another_fingerprint(embedded) -> None:  # noqa: ANN001
    database, ids = embedded
    key = kept_graphs.fingerprint(database, ids, model=MODEL)
    assert key == kept_graphs.fingerprint(database, ids, model=MODEL)
    others = {kept_graphs.fingerprint(database, ids[::-1], model=MODEL),  # the order of the list
              kept_graphs.fingerprint(database, ids[:2], model=MODEL),
              kept_graphs.fingerprint(database, ids, model="another-model")}  # fmt: skip
    # the page of a project changed, so its embedding was made again
    EmbeddingStore(database).save(
        ids[0], MODEL, "f" * 64, Embedding([1.0] + [0.0] * 3071, 4, False)
    )
    others.add(kept_graphs.fingerprint(database, ids, model=MODEL))
    assert key not in others and len(others) == 4


def test_a_new_method_never_reads_the_rows_of_the_old_one(embedded, monkeypatch) -> None:  # noqa: ANN001
    database, ids = embedded
    key = kept_graphs.fingerprint(database, ids, model=MODEL)
    monkeypatch.setattr(kept_graphs, "METHOD", kept_graphs.METHOD + 1)
    assert kept_graphs.fingerprint(database, ids, model=MODEL) != key


def test_only_the_newest_rows_stay(embedded, monkeypatch) -> None:  # noqa: ANN001
    database, ids = embedded
    monkeypatch.setattr(kept_graphs, "NEWEST", 2)
    made = closeness.grouping(ids, closeness.similarities(database, ids, model=MODEL), 1)
    for key in ("first", "second", "third"):
        kept_graphs.keep(database, key, ids, made)
    with psycopg.connect(database) as conn:
        rows = conn.execute("SELECT list_sha256 FROM kept_graphs ORDER BY made_at").fetchall()
    assert [key for (key,) in rows] == ["second", "third"]

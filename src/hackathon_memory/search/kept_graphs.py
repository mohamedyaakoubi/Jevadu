"""The groups of the graph of a long list, kept in the database (design 8.6, migration 0036).

To group the projects of a list, the site reads the similarity of each pair of them: 434,778 for
the whole collection. A copy of the site kept the groups in its own memory only, for ten minutes,
and the public copy runs as many short-lived copies, so the hosted database sent the same numbers
again and again (23 December 2026). Now the first copy that groups a long list keeps the result
here, and every other copy reads it: about 30 KB in place of the pairs, and no work.

A row is found by the fingerprint of all that the groups come from: the version of the method, the
model, the projects in the order of the list, and the text that each embedding was made from. When
one of them changes, the fingerprint changes too, and the groups are made again: nothing has to be
emptied by hand, and a row can never speak for another list.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

import psycopg
from psycopg.types.json import Jsonb

from hackathon_memory.db.embeddings import PAGE
from hackathon_memory.search.closeness import Grouping

# Raise it when search/closeness.py groups in another way, or web/graph.py cuts a list into another
# number of groups: the rows of the older method are then never read again.
METHOD = 1
# Only a list of more projects than this is kept. The pairs of a shorter one weigh no more than its
# row here (at most 40 KB), and each search makes a list of its own.
LONG = 100
NEWEST = 100  # the rows that stay: a filter makes a list of its own too


def fingerprint(conninfo: str, order: Sequence[int], *, model: str, kind: str = PAGE) -> str:
    """The fingerprint of what the groups of the projects of `order` come from."""
    with psycopg.connect(conninfo) as conn:
        (texts,) = conn.execute(
            "SELECT encode(sha256(convert_to(coalesce(string_agg("
            "project_id || ' ' || text_sha256, ',' ORDER BY project_id), ''), 'UTF8')), 'hex') "
            "FROM project_embeddings WHERE model = %s AND text_kind = %s AND project_id = ANY(%s)",
            (model, kind, list(order)),
        ).fetchone()
    parts = (str(METHOD), model, kind, ",".join(map(str, order)), texts)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def read(conninfo: str, list_sha256: str, order: Sequence[int]) -> Grouping | None:
    """The groups kept under this fingerprint, or None."""
    with psycopg.connect(conninfo) as conn:
        row = conn.execute(
            "SELECT grouping FROM kept_graphs WHERE list_sha256 = %s", (list_sha256,)
        ).fetchone()
    if row is None:
        return None
    kept = row[0]
    return Grouping(
        groups=kept["groups"],
        centres=kept["centres"],
        nearest=dict(zip(order, kept["nearest"], strict=True)),
        typical={
            pid: close
            for pid, close in zip(order, kept["typical"], strict=True)
            if close is not None
        },
    )


def keep(conninfo: str, list_sha256: str, order: Sequence[int], made: Grouping) -> None:
    """Keep the groups of a list for every copy of the site, and only the newest rows."""
    row = {
        "groups": made.groups,
        "centres": made.centres,
        "nearest": [made.nearest[pid] for pid in order],
        "typical": [made.typical.get(pid) for pid in order],  # none for the centre of a group
    }
    with psycopg.connect(conninfo) as conn:
        conn.execute(
            "INSERT INTO kept_graphs (list_sha256, grouping) VALUES (%s, %s) "
            "ON CONFLICT (list_sha256) DO NOTHING",
            (list_sha256, Jsonb(row)),
        )
        conn.execute(
            "DELETE FROM kept_graphs WHERE list_sha256 NOT IN "
            "(SELECT list_sha256 FROM kept_graphs ORDER BY made_at DESC, list_sha256 LIMIT %s)",
            (NEWEST,),
        )

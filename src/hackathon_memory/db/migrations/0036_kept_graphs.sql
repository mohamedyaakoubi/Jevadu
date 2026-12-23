-- The groups of the graph of a long list (design 8.6), kept so that they are worked out once and not
-- by every copy of the site (23 December 2026). To group the whole collection, the database sent the
-- similarity of 434,778 pairs, and each copy of the public site asked for them again: crawlers that
-- opened the graph used up the month's transfer of the hosted database. A row is found by the
-- fingerprint of everything that the groups come from (search/kept_graphs.py), so it is never wrong for
-- another list, and never changed. Only the newest rows stay.
CREATE TABLE kept_graphs (
    list_sha256  text        PRIMARY KEY,
    grouping     jsonb       NOT NULL,
    made_at      timestamptz NOT NULL DEFAULT now()
);

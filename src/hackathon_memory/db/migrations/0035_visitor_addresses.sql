-- The address of each visitor of the public copy (design 12.5, S9, 18 December 2026), so that the
-- copy's owner can block a program that abuses the copy (python -m hackathon_memory.web.visits
-- block). One row for each visitor code of visit_actions: the address it is counted by (an IPv6
-- address by its /64 network), when it was first and last seen. A row not seen for 30 days is
-- deleted when the next visit is noted (web/visits.py, KEPT_DAYS).
CREATE TABLE visitor_addresses (
    visitor   text PRIMARY KEY,
    address   text NOT NULL,
    first_at  timestamptz NOT NULL DEFAULT now(),
    last_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX visitor_addresses_by_last ON visitor_addresses (last_at);

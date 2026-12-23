"""The entrance of the public copy (design 12.5, screen S11, 23 December 2026).

Before the first page, Cloudflare's Turnstile says whether the visitor is a person. Until it does,
the visitor gets a small page with the check, made without the database, and nothing of the
collection. Once Cloudflare says yes, the browser keeps a pass and the page asked for opens.

The pass is a cookie that this server seals (web/sealed.py), so a page with a pass waits for
nobody: no question to Cloudflare, none to the database, only a signature to compute. It is sealed
for one browser's name, and it opens the pages from any address: on some networks the address of
a visitor changes from one request to the next, and a pass for one address would keep them at the
entrance. It also keeps for which visitor Cloudflare said yes (web/public.py: an address and a
browser's name): Gemini, GitHub and Hedera take it from that visitor only, so that another address
passes the check again before it gets an allowance of its own.

A pass holds for half an hour, as Cloudflare's own does by default ("the cf_clearance cookie has a
lifetime of 30 minutes. Cloudflare recommends a setting between 15 and 45 minutes",
developers.cloudflare.com/cloudflare-challenges, read on 23 December 2026). It held a day at
first: a person could have passed once and left a program in the same browser for the day. When it
ends, the check runs again behind the page that is open.

Cloudflare can also stand in front of a whole site and show a page of its own. Every request then
goes through its proxy: "An extra proxy adds a network hop and can hide the visitor's IP address
from Vercel Firewall" (vercel.com/docs/security/reverse-proxy, read on 23 December 2026). Here
only the check goes to Cloudflare, from the visitor's browser, and the pages keep coming straight
from the host.

A check that cannot run locks nobody out. When the browser or its network blocks it, or when
Cloudflare does not answer, the visitor may go in after a few seconds without it: the pages
open, and Gemini, GitHub and Hedera stay closed until the check says yes. A visitor may do so a few
times and no more (web/public.py, ALLOWANCE), or a program would come in that way for ever.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass

from hackathon_memory.web.public import Visitor
from hackathon_memory.web.sealed import seal, unseal
from hackathon_memory.web.visits import PITCH_DECK

COOKIE = "hm-entrance"
# The site that the visitor came from, for the next page alone: a browser that asks an address again
# names this site as the one it comes from (measured in Chromium), so the visits (S9) would lose it.
FROM = "hm-from"
FROM_SECONDS = 60
# On the answer to a request of a page that is already open: its pass ended, and the page's script
# runs the check again (site.js, enterAgain).
HEADER = "X-Jevadu-Entrance"
CLOSED = "closed"
PERSON, UNCHECKED = "person", "unchecked"  # Cloudflare said yes; or the check could not run
SECONDS = {PERSON: 30 * 60, UNCHECKED: 30 * 60}
WAIT_SECONDS = 8  # before a visitor whose check cannot run may go in without it
PAGE_SECONDS = 3600  # how long the time written in an entrance page is taken
# What a visitor with no pass still reaches: the check itself, the site's own files, what the
# scripts of the copy's owner ask, what is written for robots, and the link of the pitch deck.
OPEN = frozenset(("/person-check", "/health", "/robots.txt", PITCH_DECK))
OPEN_FOLDERS = ("/static/",)


def stands_before(path: str) -> bool:
    """Whether a visitor with no pass is stopped at this address."""
    return path not in OPEN and not path.startswith(OPEN_FOLDERS)


def asked_by_a_page(method: str, headers: Mapping[str, str]) -> bool:
    """Whether the script of a page that is already open asks this, and not a person who opens an
    address: a browser says for what it asks, in Sec-Fetch-Dest."""
    return (
        method != "GET"
        or headers.get("hx-request") == "true"
        or headers.get("sec-fetch-dest", "document") != "document"
    )


@dataclass(frozen=True)
class Pass:
    """What a visitor's browser holds: a pass of a kind, given to this visitor or, before the
    address changed, to another."""

    kind: str
    own: bool


def _purpose(what: str, agent: str) -> str:
    """What a record is sealed for: one use, in the browser of one name."""
    return f"{what}-{hashlib.sha256(agent.encode('utf-8', 'replace')).hexdigest()}"


def pass_for(who: Visitor, agent: str, kind: str, secret: str, now: float) -> str:
    """The pass of one visitor, PERSON or UNCHECKED, for as long as its kind holds; `agent` is the
    name that the browser gives itself."""
    record = {"kind": kind, "until": now + SECONDS[kind], "of": who.key[:16]}
    return seal(record, secret, _purpose("entrance", agent))


def held(cookie: str, who: Visitor, agent: str, secret: str, now: float) -> Pass | None:
    """The pass that this visitor's browser holds, or None when there is none, when it was changed
    or is another browser's, or when it has ended."""
    record = unseal(cookie, secret, _purpose("entrance", agent))
    if record is None:
        return None
    kind, until = record.get("kind"), record.get("until")
    if kind not in SECONDS or not isinstance(until, (int, float)) or until <= now:
        return None
    return Pass(kind, own=record.get("of") == who.key[:16])


def opened_at(agent: str, secret: str, now: float) -> str:
    """The time at which this browser was given the entrance's page, sealed: the page carries it."""
    return seal({"at": now}, secret, _purpose("entrance-page", agent))


def has_waited(page: str, agent: str, secret: str, now: float) -> bool:
    """Whether the entrance's page of this browser has been open for WAIT_SECONDS, and not for
    more than PAGE_SECONDS: only then may its visitor go in without the check."""
    record = unseal(page, secret, _purpose("entrance-page", agent))
    at = record.get("at") if record is not None else None
    return isinstance(at, (int, float)) and WAIT_SECONDS <= now - at <= PAGE_SECONDS

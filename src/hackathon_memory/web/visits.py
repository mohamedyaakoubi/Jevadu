"""What the visitors of the public copy do (design 12.5, screen S9; 1 November 2026).

To learn what interests the visitors of the public copy, the jury of a hackathon above all, each
action of a visitor is one row: a search and its words, the filters, a card opened, the graph or
the charts, a check of a repository, a registration, a comparison by Gemini, a note read, the pitch
deck opened (its link goes through the copy, which then sends the visitor on to the file), and the
tour of the page started, declined, skipped at one of its steps, or finished (7 November 2026: the
tour runs in the browser, so its script tells the copy, POST /tour/<what>). An
action that failed keeps what went wrong (3 November 2026): the words that the page showed the
visitor, such as a refusal, a fall back to the keyword search or a Gemini that did not answer, or
the kind of an error that no page answers, never its message. A row
keeps the visitor's salted code (web/public.py), never a name; the place that Vercel finds for
the address (its headers x-vercel-ip-country, -country-region and -city); the other site that the
visitor came from, without its query; and the browser and the system, in two words. The address
itself is kept apart, one row for each visitor code (visitor_addresses, 18 December 2026), and
deleted 30 days after the visitor was last seen: it is kept only so that a program that abuses
the copy can be blocked in the firewall of Vercel. The copy's owner is left out. Only the copy's
owner reads the rows, on /owner/visits, next to what is left of the public budget, and deletes
them when the event is over:

    python -m hackathon_memory.web.visits show            a summary in the terminal
    python -m hackathon_memory.web.visits delete --yes    every noted action and address, for good
    python -m hackathon_memory.web.visits block <code>    block a visitor's address on Vercel
    python -m hackathon_memory.web.visits unblock <ip>    take a block away
    python -m hackathon_memory.web.visits blocked         the addresses blocked now

They work on the public copy's database (PUBLIC_DATABASE_URL), or with --laptop on the laptop's;
the last three on the public copy's project on Vercel (VERCEL_TOKEN).
"""

from __future__ import annotations

import argparse
import ipaddress
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote, urlsplit

import psycopg
from psycopg.types.json import Jsonb

from hackathon_memory.web.public import UNKNOWN

FILTERS = ("event", "year", "category", "proof", "life", "winner", "organiser", "mainnet")
# No action of its own: files, sign-ins, the copy's own pages, and the steps of a running check.
NOT_ACTIONS = ("/static/", "/_vercel/", "/owner", "/github/", "/health", "/robots.txt",
               "/person-check", "/check/progress")  # fmt: skip
PITCH_DECK = "/jevadu-pitch.pdf"  # the link of the pitch deck's PDF that the submission form gives
# What a visitor did with the tour of the page (design 12.1, S8), as its script tells it.
TOUR = ("start", "decline", "skip", "done")
TOUR_FROM = ("offer", "link")  # started from the offer of a first visit, or "Take the tour"
TOUR_HOW = {"button": "with “Skip the tour”", "escape": "with the Escape key",
            "close": "with its close button", "click": "with a click outside its note"}  # fmt: skip
TYPING = timedelta(seconds=20)  # searches typed one after another count as the last one
KEPT_DAYS = 30  # an address not seen for this long is deleted
LONGEST = 300  # the characters kept of an address, a site, or the words of a search
FAILURES_KEPT = 5  # the failures kept with one action
# What went wrong for the visitor of one request: the middleware gives each noted request a list
# of its own, which the code that serves the request fills with failed().
failures: ContextVar[list[str] | None] = ContextVar("failures", default=None)
_BROWSERS = (("edg/", "Edge"), ("opr/", "Opera"), ("firefox/", "Firefox"), ("chrome/", "Chrome"),
             ("safari/", "Safari"))  # fmt: skip
_SYSTEMS = (("android", "Android"), ("iphone", "iOS"), ("ipad", "iOS"), ("windows", "Windows"),
            ("mac os", "macOS"), ("linux", "Linux"))  # fmt: skip


@dataclass(frozen=True)
class Action:
    at: datetime
    action: str
    detail: dict


@dataclass
class Visit:
    """What one visitor did, its actions in their order."""

    visitor: str
    place: str
    referrer: str | None
    device: str
    actions: list[Action] = field(default_factory=list)
    address: str | None = None  # the address of its last visit, while it is kept

    @property
    def first(self) -> datetime:
        return self.actions[0].at

    @property
    def last(self) -> datetime:
        return self.actions[-1].at


def whole_number(text: str, digits: int = 12) -> int | None:
    """A whole number as the site's own links write it, in at most `digits` ASCII digits; None
    for anything else. Also for the pages: str.isdigit() takes signs such as "²", which int()
    refuses, and int() refuses a text of more than 4,300 digits; either made a page fail, on the
    public copy wherever a visit is noted (7 November 2026)."""
    return int(text) if len(text) <= digits and text.isascii() and text.isdigit() else None


def action_of(path: str, params: Mapping[str, str]) -> tuple[str, dict] | None:
    """What one request of a visitor did, and about what; None for a request that is no action
    of its own. `params` holds each parameter once, its values joined by |."""
    if any(path == one or path.startswith(one) for one in NOT_ACTIONS):
        return None
    if path == PITCH_DECK:
        return "deck", {}
    parts = [part for part in path.split("/") if part]
    if path == "/":
        detail = {k: params[k][:LONGEST] for k in ("idea", "mode", "ai", "view", "page")
                  if params.get(k)}  # fmt: skip
        chosen = {k: params[k] for k in FILTERS if params.get(k)}
        if chosen:
            detail["filters"] = chosen
        opened = whole_number(params.get("open", ""))
        if opened is not None:
            return "card", {**detail, "project": opened}
        if params.get("view") in ("graph", "charts", "overview", "mainnet"):
            view = params["view"]
            return (view if view in ("graph", "mainnet") else "charts"), detail
        if params.get("idea"):
            return ("gemini" if params.get("ai") == "1" else "search"), detail
        if chosen:
            return "filter", detail
        return ("list" if params.get("page", "1") not in ("", "1") else "home"), detail
    project = whole_number(parts[1]) if len(parts) >= 2 and parts[0] == "project" else None
    if project is not None:
        if parts[-1] == "read-again":
            return "read-again", {"project": project}
        if parts[-1] == "mainnet":
            return "mainnet-path", {"project": project}
        return "card", {"project": project}
    if path == "/check" and params.get("repo"):
        return "check", {k: params[k][:LONGEST] for k in ("repo", "event", "starts", "ends")
                         if params.get(k)}  # fmt: skip
    if path == "/compare":
        return "compare", {k: v[:LONGEST] for k, v in params.items()}
    if len(parts) == 2 and parts[0] == "tour":
        return tour_of(parts[1], params)
    if parts and parts[0] == "register":
        return "register", {"step": parts[1] if len(parts) > 1 else "send"}
    if len(parts) == 2 and parts[0] == "about":
        return "about", {"note": parts[1][:60]}
    if path == "/method":
        return "about", {"note": "method"}
    return None


def tour_of(what: str, params: Mapping[str, str]) -> tuple[str, dict] | None:
    """What a visitor did with the tour, from its script's request: only the values that the
    script sends are kept, so a request made up by hand notes nothing more."""
    if what not in TOUR:
        return None
    detail: dict = {}
    for name in ("step", "of"):
        number = whole_number(params.get(name, ""), digits=3)
        if number is not None:
            detail[name] = number
    if params.get("from") in TOUR_FROM:
        detail["from"] = params["from"]
    if params.get("how") in TOUR_HOW:
        detail["how"] = params["how"]
    return f"tour-{what}", detail


def tour_words(action: str, detail: Mapping) -> str:
    """What a visitor did with the tour, in words, for the copy's owner."""
    if action == "tour-start":
        where = {"offer": ", from the offer of a first visit",
                 "link": ", from the link “Take the tour”"}.get(detail.get("from"), "")  # fmt: skip
        return "started the tour" + where
    if action == "tour-decline":
        return "said “No thanks” to the tour"
    if action == "tour-done":
        return "finished the tour" + (f", all {detail['of']} steps" if detail.get("of") else "")
    words = "skipped the tour"
    if detail.get("step"):
        words += f" at step {detail['step']}" + (f" of {detail['of']}" if detail.get("of") else "")
    return words + (f", {TOUR_HOW[detail['how']]}" if detail.get("how") in TOUR_HOW else "")


def failed(words: object) -> None:
    """Note that what the visitor of this request asked for failed, in the words that the page
    showed them, once; nothing outside a request that is noted."""
    kept = failures.get()
    text = " ".join(str(words or "").split())[:LONGEST]
    if kept is not None and text and text not in kept:
        kept.append(text)


def unexpected(error: BaseException) -> str:
    """An error that no page answers, by its kind only: its message can hold an address or a
    secret, its kind cannot."""
    return f"The site failed on an error that it did not expect ({type(error).__name__})."


def place_of(headers: Mapping[str, str]) -> tuple[str | None, str | None, str | None]:
    """The place that Vercel finds for the visitor's address: its country (ISO 3166-1), region
    and city. The letters of a city beyond ASCII come escaped, as in an address."""

    def one(name: str) -> str | None:
        return unquote(headers.get(name, "").strip())[:80] or None

    return one("x-vercel-ip-country"), one("x-vercel-ip-country-region"), one("x-vercel-ip-city")


def referrer_of(headers: Mapping[str, str], host: str) -> str | None:
    """The other site that the visitor came from: its name and the path of its page, never its
    query; None for a page of the copy itself, and for a text that is no address."""
    try:
        given = urlsplit(headers.get("referer", "").strip())
    except ValueError:  # such as "https://[", which a visitor may send
        return None
    if not given.netloc or given.netloc.lower() == host.lower():
        return None
    return (given.netloc + given.path)[:LONGEST]


def device_of(agent: str) -> str:
    """The browser and the system of a visitor, in two words; "robot" for a program."""
    text = agent.lower()
    if any(word in text for word in ("bot", "crawler", "spider", "headless")):
        return "robot"
    browser = next((name for key, name in _BROWSERS if key in text), "a browser")
    system = next((name for key, name in _SYSTEMS if key in text), "another system")
    return f"{browser} on {system}"


def record(conninfo: str, visitor: str, action: str, detail: dict, path: str,
           place: tuple[str | None, str | None, str | None], referrer: str | None,
           device: str, address: str | None = None) -> None:  # fmt: skip
    """One action of a visitor, and its address (when it reads as one), kept KEPT_DAYS after it
    was last seen; the addresses kept longer are deleted at the same time."""
    with psycopg.connect(conninfo, connect_timeout=5) as conn:
        conn.execute(
            "INSERT INTO visit_actions (visitor, action, detail, path, country, region, city, "
            "referrer, device) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (visitor, action, Jsonb(detail), path[:LONGEST], *place, referrer, device),
        )
        if address and address != UNKNOWN:
            conn.execute(
                "INSERT INTO visitor_addresses AS v (visitor, address) VALUES (%s, %s) "
                "ON CONFLICT (visitor) DO UPDATE SET address = excluded.address, last_at = now()",
                (visitor, address[:LONGEST]),
            )
        conn.execute(
            "DELETE FROM visitor_addresses WHERE last_at < now() - make_interval(days => %s)",
            (KEPT_DAYS,),
        )


def visits(conninfo: str) -> list[Visit]:
    """Every visitor's actions in their order, the visitor seen last first. Searches that a
    visitor typed one after another, each within TYPING of the one before, count as the last."""
    with psycopg.connect(conninfo, connect_timeout=10) as conn:
        rows = conn.execute(
            "SELECT visitor, at, action, detail, country, city, referrer, device "
            "FROM visit_actions ORDER BY visitor, at"
        ).fetchall()
        addresses = dict(conn.execute(
            "SELECT visitor, address FROM visitor_addresses "
            "WHERE last_at >= now() - make_interval(days => %s)", (KEPT_DAYS,)
        ).fetchall())  # fmt: skip
    found: dict[str, Visit] = {}
    for visitor, at, action, detail, country, city, referrer, device in rows:
        visit = found.setdefault(visitor, Visit(visitor, "", None, device or "a browser",
                                                address=addresses.get(visitor)))  # fmt: skip
        place = ", ".join(one for one in (city, country) if one)
        if place:
            visit.place = place
        if referrer and visit.referrer is None:
            visit.referrer = referrer
        one = Action(at, action, detail or {})
        last = visit.actions[-1] if visit.actions else None
        if (last is not None and action == last.action and action in ("search", "gemini")
                and at - last.at <= TYPING):  # fmt: skip
            visit.actions[-1] = one
        else:
            visit.actions.append(one)
    return sorted(found.values(), key=lambda visit: visit.last, reverse=True)


def summary(found: Sequence[Visit]) -> dict[str, list[tuple[object, int]]]:
    """The places, the sites, the projects, the searches, the checks and the actions that come
    most, at most 15 of each."""
    actions = [one for visit in found for one in visit.actions]
    counted = {
        "places": Counter(visit.place or "not known" for visit in found),
        "sources": Counter(visit.referrer for visit in found if visit.referrer),
        "projects": Counter(one.detail["project"] for one in actions
                            if one.action == "card" and "project" in one.detail),
        "ideas": Counter(one.detail["idea"] for one in actions
                         if one.action in ("search", "gemini") and one.detail.get("idea")),
        "checks": Counter(one.detail["repo"] for one in actions
                          if one.action == "check" and one.detail.get("repo")),
        "actions": Counter(one.action for one in actions),
        "failures": Counter(words for one in actions for words in one.detail.get("failed") or ()),
    }  # fmt: skip
    return {name: counter.most_common(15) for name, counter in counted.items()}


def described(one: Action, projects: Mapping[int, str], events: Mapping[str, str]) -> str:
    """One action in words, for the copy's owner."""
    detail = one.detail
    project = detail.get("project")
    named = projects.get(project, f"project {project}") if project is not None else ""
    idea = f"“{detail['idea']}”" if detail.get("idea") else ""
    words = {
        "home": "opened the start page",
        "list": f"went to page {detail.get('page')} of the list",
        "search": f"searched {idea}" + (" by meaning" if detail.get("mode") == "meaning" else ""),
        "gemini": f"asked Gemini to sort {idea}",
        "filter": "filtered the list",
        "card": f"opened the card of {named}",
        "graph": "looked at the graph" + (f" of {idea}" if idea else ""),
        "charts": "looked at the charts" + (f" of {idea}" if idea else ""),
        "mainnet": "looked at the main network" + (f" of {idea}" if idea else ""),
        "compare": "asked Gemini to compare",
        "register": f"registration, step {detail.get('step')}",
        "about": f"read the note “{detail.get('note')}”",
        "read-again": f"asked to read {named} again",
        "mainnet-path": f"opened the path of {named} on the main network",
        "deck": "opened the pitch deck",
    }.get(one.action, one.action)
    if one.action in (f"tour-{what}" for what in TOUR):
        words = tour_words(one.action, detail)
    if one.action == "check":
        event = detail.get("event", "")
        words = f"checked {detail.get('repo')}"
        if event == "other":
            words += f" with the dates {detail.get('starts')} to {detail.get('ends')}"
        elif event:
            words += f" against {events.get(event, event)}"
    filters = detail.get("filters") or {}
    if filters:
        chosen = "; ".join(
            f"{name}: " + ", ".join(events.get(value, value) if name == "event" else value
                                    for value in text.split("|"))
            for name, text in filters.items()
        )  # fmt: skip
        words += f" ({chosen})"
    if detail.get("status"):
        words += f", answered {detail['status']}"
    if detail.get("failed"):
        words += ", and failed: " + " ".join(detail["failed"])
    return words


def delete(conninfo: str) -> int:
    """Every noted action and every kept address, for good; how many actions there were."""
    with psycopg.connect(conninfo, connect_timeout=10) as conn:
        conn.execute("DELETE FROM visitor_addresses")
        return conn.execute("DELETE FROM visit_actions").rowcount


def address_kept(conninfo: str, visitor: str) -> str | None:
    """The address kept for a visitor code, as /owner/visits shows it (its first 12
    characters); None when none is kept."""
    with psycopg.connect(conninfo, connect_timeout=10) as conn:
        row = conn.execute("SELECT address FROM visitor_addresses WHERE visitor = %s",
                           (visitor,)).fetchone()  # fmt: skip
    return row[0] if row else None


def block_target(given: str) -> str | None:
    """What Vercel's firewall blocks for an address that a visitor was counted by: an IPv4
    address as it is, an IPv6 address by its /64 network (public.address_of keeps the network's
    first address), and a range (CIDR) as it is; None for anything else."""
    try:
        if "/" in given:
            return str(ipaddress.ip_network(given, strict=False))
        address = ipaddress.ip_address(given)
    except ValueError:
        return None
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


FIREWALL_COMMANDS = ("block", "unblock", "blocked")


def firewall(what: str, given: str, conninfo: str, api: object, team_id: str,
             project: str) -> tuple[int, list[str]]:  # fmt: skip
    """block, unblock or blocked, on the firewall of the public copy's project on Vercel: an exit
    code and the lines to print. `given` is a visitor code as /owner/visits shows it, or an
    address or a range."""
    from hackathon_memory.web import vercel  # noqa: PLC0415  (only for these commands)

    if what == "blocked":
        found = vercel.blocked_addresses(api, team_id, project)
        lines = [f"{one.get('ip')} on {one.get('hostname')}: {one.get('action')}"
                 + (f" ({one['notes']})" if one.get("notes") else "") for one in found]  # fmt: skip
        return 0, lines or ["No address is blocked."]
    if not given:
        return 1, [f"Name a visitor code or an address: {what} <code or address>."]
    visitor = given.lower() if len(given) == 12 and all(c in "0123456789abcdef" for c in
                                                        given.lower()) else None  # fmt: skip
    address = address_kept(conninfo, visitor) if visitor else given
    if address is None:
        return 1, [f"No address is kept for visitor {given}: it was noted before 18 December "
                   f"2026, or not seen for {KEPT_DAYS} days."]  # fmt: skip
    target = block_target(address)
    if target is None:
        return 1, [f"{given} is neither a visitor code nor an address."]
    if what == "unblock":
        taken = vercel.unblock_address(api, team_id, project, target)
        return (0, [f"{target} is no longer blocked."]) if taken else (
            1, [f"{target} was not blocked."])  # fmt: skip
    if any(one.get("ip") == target for one in vercel.blocked_addresses(api, team_id, project)):
        return 0, [f"{target} is already blocked."]
    notes = f"Jevadu visitor {visitor}" if visitor else "Jevadu"
    vercel.block_address(api, team_id, project, target,
                         f"{notes}, blocked {datetime.now(UTC):%Y-%m-%d}")  # fmt: skip
    return 0, [f"{target} is blocked on every address of the public copy, at once."]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m hackathon_memory.web.visits")
    parser.add_argument("what", choices=("show", "delete", *FIREWALL_COMMANDS))
    parser.add_argument("given", nargs="?", default="",
                        help="for block and unblock: a visitor code or an address")  # fmt: skip
    parser.add_argument("--yes", action="store_true", help="delete with no question")
    parser.add_argument("--laptop", action="store_true", help="the laptop's database")
    arguments = parser.parse_args(argv)
    from hackathon_memory.settings import Settings  # noqa: PLC0415  (only for the command)

    settings = Settings()
    conninfo = (settings.database_conninfo() if arguments.laptop
                else settings.public_database_url.get_secret_value())  # fmt: skip
    if not conninfo:
        print("PUBLIC_DATABASE_URL is not set in .env.")
        return 1
    if arguments.what in FIREWALL_COMMANDS:
        from hackathon_memory.web import vercel  # noqa: PLC0415  (only for these commands)

        token = settings.vercel_token.get_secret_value()
        if not token:
            print("VERCEL_TOKEN is not set in .env.")
            return 1
        try:
            with vercel.client(token) as api:
                team_id, _ = vercel.team(api)
                code, lines = firewall(arguments.what, arguments.given, conninfo, api, team_id,
                                       vercel.project_id(api, team_id))  # fmt: skip
        except vercel.VercelError as error:
            code, lines = 1, [str(error)]
        print("\n".join(lines))
        return code
    if arguments.what == "delete":
        if not arguments.yes:
            print("Nothing deleted: add --yes to delete every noted action, for good.")
            return 1
        print(f"Deleted {delete(conninfo)} noted actions, and every kept address.")
        return 0
    found = visits(conninfo)
    print(f"{len(found)} visitors, {sum(len(visit.actions) for visit in found)} actions.")
    for name, top in summary(found).items():
        print(f"{name}: " + ", ".join(f"{value} ({count})" for value, count in top[:8]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

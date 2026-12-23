"""The entrance of the public copy (web/entrance.py, design 12.5, S11): Cloudflare's Turnstile
before the first page, a pass that the browser keeps, and a way in when the check cannot run.
Cloudflare is played by a stand-in, on the page and on the server. Everything is invented."""

from __future__ import annotations

import re
import time
from html import unescape

import httpx
import psycopg
import pytest
from pydantic import SecretStr
from test_web import (  # noqa: F401  (the fixtures of the website's tests)
    COMMIT,
    SEARCH,
    check_in_window,
    checkable,
    chromium,
    fake_metamask,
    metamask_signature,
    own_id,
    served,
    signing_account,
    site,
)
from test_web_public import (
    GIVES_TOKENS,
    HX,
    SALT,
    SECRET,
    SITE_KEY,
    TOKEN,
    Cloudflare,
    guarded_site,
    played,
)

from hackathon_memory.web import entrance, public, visits

CHECKING = "Checking your browser"
PAGES = ("/", "/?view=graph", "/?idea=a+coin", "/project/1", "/check?repo=x", "/owner")
CONFIRM = "asks Cloudflare whether you are a person"
WIDE = {"viewport": {"width": 1440, "height": 900}}


def entered_by(client, cloudflare: Cloudflare, **changes):  # noqa: ANN001, ANN003, ANN201
    """The public copy with the check at its entrance."""
    return guarded_site(client, cloudflare, public_entrance=True, **changes)


def page_mark(text: str) -> str:
    """The time at which an entrance page was made, as the page carries it."""
    return unescape(re.search(r'data-page="([^"]+)"', text)[1])


def forged(sealed: str) -> str:
    """The same text with another last character. A fixed one changed nothing when the text ended
    with it, one time in 16, and then the test failed by chance (GitHub, 23 December 2026)."""
    return sealed[:-1] + ("1" if sealed[-1] == "0" else "0")


def cookie_of(answer: httpx.Response) -> str:
    return answer.headers["set-cookie"]


def later(monkeypatch, seconds: float) -> None:  # noqa: ANN001
    """The clock of the site, `seconds` later than it was."""
    now = time.time
    monkeypatch.setattr("hackathon_memory.web.app.time.time", lambda: now() + seconds)


def with_kept(copy) -> dict[str, str]:  # noqa: ANN001
    """The pass that the test client holds, as a header, and no longer in its jar: a jar forgets a
    cookie at its end by itself, and then the server's own end of a pass would not be tested."""
    kept = {"Cookie": f"{entrance.COOKIE}={copy.cookies[entrance.COOKIE]}"}
    copy.cookies.clear()
    return kept


def test_a_forged_text_is_never_the_same_text() -> None:
    for last in "0123456789abcdef":
        assert forged(f"mark{last}") != f"mark{last}"


# ---------------------------------------------------------------------------- with no pass


def test_with_no_pass_nothing_is_read_from_the_database(site, monkeypatch) -> None:  # noqa: ANN001, F811
    """A program that opens every page used up a month of the database's transfer (23 December
    2026). Now it gets the page of the check, and no connection to the database is opened."""
    client, _, _, _ = site
    copy = entered_by(client, Cloudflare())
    refused = lambda *_, **__: pytest.fail("the database was asked")  # noqa: E731
    with monkeypatch.context() as patched:
        patched.setattr(psycopg, "connect", refused)
        answers = {address: copy.get(address) for address in PAGES}
    for address, answer in answers.items():
        assert answer.status_code == 200 and CHECKING in answer.text, address
        assert "Pebble" not in answer.text and "ethglobal" not in answer.text.lower()
        assert answer.headers[entrance.HEADER] == "closed"
        assert answer.headers["cache-control"] == "no-store"
        assert answer.headers["x-robots-tag"] == "noindex, nofollow"
        assert answer.headers["x-frame-options"] == "DENY"
        assert "set-cookie" not in answer.headers
    assert f'data-sitekey="{SITE_KEY}"' in answer.text
    assert '<meta name="description" content="Search past Hedera hackathon' in answer.text


def test_the_entrance_page_is_small_and_an_unknown_address_stays_unknown(site) -> None:  # noqa: ANN001, F811
    """A program that tries the addresses of other sites is told that they are not here."""
    client, _, _, _ = site
    copy = entered_by(client, Cloudflare())
    assert len(copy.get("/?view=graph").content) < 12_000
    for address in ("/wp-login.php", "/.env", "/favicon.ico"):
        answer = copy.get(address)
        assert answer.status_code == 404 and CHECKING in answer.text
    assert copy.head("/").status_code == 403


def test_what_stays_open_without_a_pass(site) -> None:  # noqa: ANN001, F811
    client, _, _, _ = site
    copy = entered_by(client, Cloudflare())
    assert copy.get("/health").json()["database"] is True
    assert copy.get("/robots.txt").text.startswith("User-agent: *")
    assert copy.get("/static/icon.svg").status_code == 200
    deck = copy.get(visits.PITCH_DECK, follow_redirects=False)
    assert deck.status_code == 302 and CHECKING not in deck.text


def test_what_an_open_page_asks_is_refused_with_a_header(site) -> None:  # noqa: ANN001, F811
    """The page's script reads the header; a whole page inside a part of it would be no use."""
    client, _, ids, _ = site
    copy = entered_by(client, Cloudflare())
    panel = f"/project/{ids['Pebble Pay']}/panel"
    asked = (
        copy.get(panel, headers=HX),
        copy.get("/register/account", headers={"Sec-Fetch-Dest": "empty"}),
        copy.post("/register", data={"repo": "x"}),
        copy.post("/tour/start"),
    )
    for answer in asked:
        assert answer.status_code == 403 and answer.headers[entrance.HEADER] == "closed"
        assert len(answer.text) < 200 and "Pebble" not in answer.text
    assert CHECKING in copy.get("/", headers={"Sec-Fetch-Dest": "document"}).text


def test_no_visit_is_noted_before_the_entrance_is_passed(site) -> None:  # noqa: ANN001, F811
    client, _, _, database = site
    copy = entered_by(client, Cloudflare())

    def noted() -> int:
        with psycopg.connect(database) as conn:
            return conn.execute("SELECT count(*) FROM visit_actions").fetchone()[0]

    for address in PAGES:
        copy.get(address)
    assert noted() == 0
    assert copy.post("/person-check", data={"token": TOKEN}).status_code == 204
    copy.get("/?view=graph")
    assert noted() == 1


def test_a_visit_says_once_where_the_visitor_came_from(site) -> None:  # noqa: ANN001, F811
    """The page of the check passes the other site on; the next page notes it and forgets it."""
    client, _, _, database = site
    copy = entered_by(client, Cloudflare())
    for own in ("", "http://testserver/?view=graph", "not an address", "https://"):
        answer = copy.post("/person-check", data={"token": TOKEN, "from": own})
        assert answer.status_code == 204 and entrance.FROM not in str(answer.headers), own
    given = {"token": TOKEN, "from": "https://www.example.org/projects?secret=1"}
    assert f"{entrance.FROM}=" in str(copy.post("/person-check", data=given).headers)
    copy.get("/?view=graph")
    assert entrance.FROM not in copy.cookies
    copy.get("/?view=charts")
    with psycopg.connect(database) as conn:
        rows = conn.execute("SELECT action, referrer FROM visit_actions ORDER BY id").fetchall()
    assert rows == [("graph", "www.example.org/projects"), ("charts", None)]


# ----------------------------------------------------------------------------- with a pass


def test_cloudflare_saying_yes_opens_the_pages_for_half_an_hour(site, monkeypatch) -> None:  # noqa: ANN001, F811
    """Not for a day: a person could pass once and leave a program in the same browser. No page
    says how long it holds."""
    client, _, _, database = site
    cloudflare = Cloudflare()
    copy = entered_by(client, cloudflare)
    answer = copy.post("/person-check", data={"token": TOKEN})
    assert answer.status_code == 204
    assert cloudflare.asked == [{"secret": [SECRET], "response": [TOKEN]}]
    cookie = cookie_of(answer).lower()
    assert cookie.startswith(f"{entrance.COOKIE}=") and "max-age=1800" in cookie
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    page = copy.get("/")
    assert "Pebble Pay" in page.text and CHECKING not in page.text
    assert 'id="person-check"' not in page.text  # nothing more to ask
    assert "One cookie remembers that you passed" in page.text  # the foot of the page says so
    for text in (page.text, entered_by(client, Cloudflare()).get("/").text):
        assert "for a day" not in text and "once a day" not in text
    with psycopg.connect(database) as conn:  # the pass is the browser's: no row is written
        assert conn.execute("SELECT count(*) FROM visitor_passes").fetchone()[0] == 0
    kept = with_kept(copy)
    later(monkeypatch, 1800 - 60)
    assert "Pebble Pay" in copy.get("/", headers=kept).text
    later(monkeypatch, 120)
    assert CHECKING in copy.get("/", headers=kept).text


def test_the_pass_of_the_entrance_is_the_one_that_gemini_asks_for(site) -> None:  # noqa: ANN001, F811
    """Gemini, GitHub and Hedera ask for a person too: the pass of the entrance says so, and the
    database is not asked for another."""
    client, _, ids, database = site
    copy = entered_by(client, Cloudflare())
    copy.post("/person-check", data={"token": TOKEN})
    asked = {"idea": "a coin", "ids": str(ids["Pebble Pay"]), "one": "1"}
    assert CONFIRM not in copy.get("/compare", params=asked).text
    limits = public.Limits(lambda: "no_such_option=1", 1, needs_pass=True)
    somebody = public.Visitor("key", "address", person=True)
    assert limits.passed(somebody) is True
    assert limits.passed(public.Visitor("key", "address")) is False


def test_a_new_address_keeps_the_pages_and_passes_again_for_gemini(site) -> None:  # noqa: ANN001, F811
    """On a network that changes the visitor's address, the pages stay open. An allowance is
    counted for each address, so a new one passes the check again before it gets one."""
    client, _, ids, _ = site
    cloudflare = Cloudflare()
    copy = entered_by(client, cloudflare)
    copy.post("/person-check", data={"token": TOKEN})
    asked = {"idea": "a coin", "ids": str(ids["Pebble Pay"]), "one": "1"}
    moved = {"cf-connecting-ip": "192.0.2.77"}
    assert CONFIRM not in copy.get("/compare", params=asked).text
    page = copy.get("/", headers=moved)
    assert "Pebble Pay" in page.text and 'id="person-check"' in page.text  # it checks by itself
    refused = copy.get("/compare", params=asked, headers=moved)
    assert refused.status_code == 403 and CONFIRM in refused.text
    assert copy.post("/person-check", data={"token": TOKEN}, headers=moved).status_code == 204
    assert CONFIRM not in copy.get("/compare", params=asked, headers=moved).text


def test_a_pass_opens_nothing_in_another_browser_or_once_changed(site) -> None:  # noqa: ANN001, F811
    client, _, _, _ = site
    copy = entered_by(client, Cloudflare())
    copy.post("/person-check", data={"token": TOKEN})
    assert "Pebble Pay" in copy.get("/").text
    assert CHECKING in copy.get("/", headers={"User-Agent": "another browser"}).text
    body, _, mark = copy.cookies[entrance.COOKIE].rpartition(".")
    for changed in (f"{body}A.{mark}", f"{body}.{forged(mark)}", f"{body}.", "x", "", f"{body}.é"):
        copy.cookies.clear()
        sent = {"Cookie": f"{entrance.COOKIE}={changed}".encode()}
        assert CHECKING in copy.get("/", headers=sent).text, changed


def test_cloudflare_saying_no_or_nothing_gives_no_pass(site) -> None:  # noqa: ANN001, F811
    client, _, _, _ = site
    cloudflare = Cloudflare()
    copy = entered_by(client, cloudflare)
    cases = (
        ({"success": False, "error-codes": ["timeout-or-duplicate"]}, 403),
        ({"success": True, "action": "another"}, 403),
        (500, 503),
        (httpx.ConnectError("down"), 503),
    )
    for said, status in cases:
        cloudflare.answer = said
        answer = copy.post("/person-check", data={"token": TOKEN})
        assert answer.status_code == status and "set-cookie" not in answer.headers
    assert CHECKING in copy.get("/").text


# --------------------------------------------------------------- when the check cannot run


def test_a_check_that_cannot_run_locks_nobody_out(site, monkeypatch) -> None:  # noqa: ANN001, F811
    """After a few seconds on the entrance's page, a visitor whose check cannot run goes in without
    it: the pages open, what asks for a person stays closed, and the page runs the check again by
    itself."""
    client, _, ids, _ = site
    copy = entered_by(client, Cloudflare())
    mark = page_mark(copy.get("/").text)
    assert copy.post("/person-check", data={"page": mark}).status_code == 403  # too early
    later(monkeypatch, entrance.WAIT_SECONDS + 1)
    another = copy.post("/person-check", data={"page": mark}, headers={"User-Agent": "another"})
    assert another.status_code == 403 and "set-cookie" not in another.headers
    for made_up in ("x", "", forged(mark)):
        assert copy.post("/person-check", data={"page": made_up}).status_code == 403
    answer = copy.post("/person-check", data={"page": mark})
    assert answer.status_code == 204 and "max-age=1800" in cookie_of(answer).lower()
    page = copy.get("/")
    assert "Pebble Pay" in page.text and 'id="person-check"' in page.text
    asked = {"idea": "a coin", "ids": str(ids["Pebble Pay"]), "one": "1"}
    assert copy.get("/compare", params=asked).status_code == 403
    assert copy.post("/person-check", data={"token": TOKEN}).status_code == 204  # it works now
    assert 'id="person-check"' not in copy.get("/").text


def test_the_pages_open_without_the_check_three_times_and_no_more(site, monkeypatch) -> None:  # noqa: ANN001, F811
    """Or a program would come in that way for ever. The check itself still opens them."""
    client, _, _, database = site
    copy = entered_by(client, Cloudflare())
    for _ in range(3):
        mark = page_mark(copy.get("/").text)
        later(monkeypatch, 60)
        assert copy.post("/person-check", data={"page": mark}).status_code == 204
        assert "Pebble Pay" in copy.get("/").text
        copy.cookies.clear()
    mark = page_mark(copy.get("/").text)
    later(monkeypatch, 60)
    refused = copy.post("/person-check", data={"page": mark})
    assert refused.status_code == 429 and "set-cookie" not in refused.headers
    assert CHECKING in copy.get("/").text
    with psycopg.connect(database) as conn:
        counted = conn.execute(
            "SELECT count FROM visitor_uses WHERE scope = 'visitor' AND kind = 'unchecked'"
        ).fetchall()
    assert counted == [(3,)]
    assert copy.post("/person-check", data={"token": TOKEN}).status_code == 204
    assert "Pebble Pay" in copy.get("/").text


def test_without_the_check_the_pages_close_after_half_an_hour(site, monkeypatch) -> None:  # noqa: ANN001, F811
    client, _, _, _ = site
    copy = entered_by(client, Cloudflare())
    mark = page_mark(copy.get("/").text)
    later(monkeypatch, 60)
    assert copy.post("/person-check", data={"page": mark}).status_code == 204
    kept = with_kept(copy)
    later(monkeypatch, 1795)
    assert "Pebble Pay" in copy.get("/", headers=kept).text
    later(monkeypatch, 10)
    assert CHECKING in copy.get("/", headers=kept).text
    later(monkeypatch, entrance.PAGE_SECONDS)
    assert copy.post("/person-check", data={"page": mark}).status_code == 403


# ----------------------------------------------------------------------- where it stands


def test_the_entrance_stands_on_the_public_copy_with_its_keys_only(site) -> None:  # noqa: ANN001, F811
    client, _, _, _ = site
    cloudflare = Cloudflare()
    keys = {"turnstile_site_key": SITE_KEY, "turnstile_secret_key": SecretStr(SECRET)}
    without = (
        client,  # the laptop's own site
        guarded_site(client, cloudflare),  # not turned on
        client.make(
            app_options={"public": True}, public_salt=SecretStr(SALT), public_entrance=True
        ),
        client.make(app_options={"public": True}, public_entrance=True, **keys),  # no salt
        client.make(public_salt=SecretStr(SALT), public_entrance=True, **keys),  # not public
    )
    for number, copy in enumerate(without):
        page = copy.get("/")
        assert "Pebble Pay" in page.text and CHECKING not in page.text, number
        assert "One cookie remembers" not in page.text
    assert CHECKING in entered_by(client, cloudflare).get("/").text


def test_the_copys_owner_passes_with_the_sign_in(site, monkeypatch) -> None:  # noqa: ANN001, F811
    from hackathon_memory.web import github_app

    client, _, _, _ = site
    copy = entered_by(client, Cloudflare(), github_app_slug="jevadu-register",
                      github_app_client_id="Iv1.standin",
                      github_app_client_secret=SecretStr("standin-secret"),
                      public_owner_github="MohamedYaakoubi")  # fmt: skip
    assert CHECKING in copy.get("/").text
    sealed = github_app.owner_pass("MohamedYaakoubi", "standin-secret", time.time() + 60)
    copy.cookies.set(github_app.OWNER_COOKIE, sealed)
    assert "Pebble Pay" in copy.get("/").text


# --------------------------------------------------------------------------- in a browser


@pytest.mark.browser
def test_the_page_asked_for_opens_once_cloudflare_says_yes(site, chromium) -> None:  # noqa: ANN001, F811
    """The address stays, nothing is added to the history, the site's first screen is not shown a
    second time, and the visit still says where the visitor came from: the browser itself names
    this site when it asks the address again."""
    client, _, _, database = site
    cloudflare = Cloudflare()
    page = served(chromium, entered_by(client, cloudflare), **WIDE)
    played(page, GIVES_TOKENS)
    named = []
    page.on("request", lambda one: one.is_navigation_request() and named.append(
        one.headers.get("referer")))  # fmt: skip
    page.goto("http://site.test/?view=graph", referer="https://www.example.org/")
    page.wait_for_selector("#results")
    assert page.url == "http://site.test/?view=graph"
    assert page.evaluate("window.history.length") <= 2  # the empty page of the test, and this one
    assert page.locator(".hm-splash").count() == 0
    assert named == ["https://www.example.org/", "http://site.test/?view=graph"]
    with psycopg.connect(database) as conn:
        rows = conn.execute("SELECT action, referrer FROM visit_actions").fetchall()
    assert rows == [("graph", "www.example.org/")]
    assert cloudflare.asked == [{"secret": [SECRET], "response": [TOKEN]}]
    page.context.close()


@pytest.mark.browser
def test_a_click_that_cloudflare_asks_for_is_said_and_waited_for(site, chromium) -> None:  # noqa: ANN001, F811
    """Cloudflare's box starts a new check by itself when nobody ticks it, unless it is told not to:
    a browser that nobody was using was let in that way (23 December 2026)."""
    client, _, _, _ = site
    page = served(chromium, entered_by(client, Cloudflare()), **WIDE)
    asks = """window.turnstile = { render: function (box, options) { window.tsOptions = options;
      setTimeout(options["before-interactive-callback"], 100); return "widget-1"; } };
      window.jevaduPerson();"""
    played(page, asks)
    page.goto("http://site.test/")
    page.wait_for_selector("#words:has-text('tick the box above')")
    assert page.locator("#ways").is_hidden()
    assert page.evaluate("window.tsOptions['refresh-timeout']") == "manual"
    # in Cloudflare's own order: the end of the wait, then the end of the question
    page.evaluate("window.tsOptions['timeout-callback']()")
    page.evaluate("window.tsOptions['after-interactive-callback']()")
    assert "Nobody ticked the box in time" in page.locator("#words").inner_text()
    # the visitor refreshes the box and ticks it
    page.evaluate("window.tsOptions['before-interactive-callback']()")
    assert "tick the box above" in page.locator("#words").inner_text()
    page.evaluate("window.tsOptions['after-interactive-callback']()")
    assert CHECKING in page.locator("#words").inner_text()
    page.context.close()


@pytest.mark.browser
def test_a_refused_token_is_asked_again_three_times_then_said(site, chromium, monkeypatch) -> None:  # noqa: ANN001, F811
    monkeypatch.setattr(entrance, "WAIT_SECONDS", 0)
    client, _, _, _ = site
    cloudflare = Cloudflare()
    cloudflare.answer = {"success": False}
    page = served(chromium, entered_by(client, cloudflare), **WIDE)
    played(page, GIVES_TOKENS)
    page.goto("http://site.test/")
    page.wait_for_selector("#words:has-text('could not confirm that you are a person')")
    page.wait_for_selector("#ways:visible")
    assert len(cloudflare.asked) == 3
    page.context.close()


@pytest.mark.browser
def test_a_browser_that_blocks_cloudflare_can_still_come_in(site, chromium, monkeypatch) -> None:  # noqa: ANN001, F811
    monkeypatch.setattr(entrance, "WAIT_SECONDS", 0)
    client, _, _, _ = site
    page = served(chromium, entered_by(client, Cloudflare()), **WIDE)
    played(page, None)
    page.goto("http://site.test/?page=1")
    page.wait_for_selector("#words:has-text('could not load')")
    page.locator("#without").click()
    page.wait_for_selector("#results")
    assert page.url == "http://site.test/?page=1"
    page.context.close()


@pytest.mark.browser
def test_the_last_opening_without_the_check_is_said(site, chromium, monkeypatch) -> None:  # noqa: ANN001, F811
    monkeypatch.setattr(entrance, "WAIT_SECONDS", 0)
    monkeypatch.setattr(public.Limits, "take", lambda *_: False)  # as if all were used
    client, _, _, _ = site
    page = served(chromium, entered_by(client, Cloudflare()), **WIDE)
    played(page, None)
    page.goto("http://site.test/")
    page.locator("#without").click()
    page.wait_for_selector("#words:has-text('without the check 3 times')")
    page.wait_for_selector("#again:visible")
    assert page.locator("#without").is_hidden() and page.locator("#without-words").is_hidden()
    page.context.close()


@pytest.mark.browser
def test_a_wallet_connected_after_the_pass_ended_says_so(site, chromium) -> None:  # noqa: ANN001, F811
    """The script of the wallets asks the server by itself, outside htmx: the box says that the
    pass has ended, the check runs, and the next press of the button connects the wallet."""
    client, _, _, database = site
    public.turn(database, public.REGISTER, True)
    event = checkable(database)
    key, account, address = signing_account(client)
    cloudflare = Cloudflare()
    copy = entered_by(client, cloudflare)
    page = served(chromium, copy, reduced_motion="reduce")
    played(page, GIVES_TOKENS)
    signatures = {COMMIT: metamask_signature(key, "ethglobal.com/sample-event")}
    page.add_init_script(fake_metamask(address, signatures))
    check_in_window(page, event)
    copy.cookies.clear()
    page.locator("[data-sign-with=evm]").click()
    page.wait_for_selector(".hm-sign-status:has-text('Your pass for this site has ended')")
    page.wait_for_selector(".hm-person-note:has-text('You can try again now')")
    assert len(cloudflare.asked) == 2
    page.locator("[data-sign-with=evm]").click()
    page.wait_for_selector(".hm-sign-status[data-state=done]")
    assert page.locator("[name=signer]").input_value() == account
    page.context.close()


@pytest.mark.browser
def test_a_browser_with_no_cookies_is_told_so_once(site, chromium, monkeypatch) -> None:  # noqa: ANN001, F811
    monkeypatch.setattr(entrance, "WAIT_SECONDS", 0)
    monkeypatch.setattr(entrance, "held", lambda *_: None)  # as if the pass never came back
    client, _, _, _ = site
    cloudflare = Cloudflare()
    page = served(chromium, entered_by(client, cloudflare), **WIDE)
    played(page, GIVES_TOKENS)
    page.goto("http://site.test/")
    page.wait_for_selector("#words:has-text('Allow cookies for this site')")
    page.wait_for_selector("#again:visible")
    assert page.locator("#without").is_hidden() and page.locator("#without-words").is_hidden()
    page.wait_for_timeout(700)
    assert len(cloudflare.asked) == 1
    page.context.close()


@pytest.mark.browser
def test_a_pass_that_ends_on_an_open_page_is_renewed_and_the_click_goes_on(site, chromium) -> None:  # noqa: ANN001, F811
    """The visitor clicks a project after the pass ended: the check runs behind the page, and the
    window opens by itself, with no reload and nothing to click again."""
    client, _, ids, _ = site
    cloudflare = Cloudflare()
    copy = entered_by(client, cloudflare)
    page = served(chromium, copy, **WIDE)
    played(page, GIVES_TOKENS)
    page.goto(SEARCH)
    page.wait_for_selector("#results")
    page.evaluate("window.hmBefore = true")
    copy.cookies.clear()
    page.locator(f"#result-{ids['Pebble Pay']} .result-link").click()
    page.wait_for_selector("#viewer[open] .project-title:has-text('Pebble Pay')")
    assert page.evaluate("window.hmBefore") is True and len(cloudflare.asked) == 2
    assert page.locator(".hm-failed").count() == 0 and page.locator("#person-check").count() == 0
    page.context.close()


# Cloudflare's script, played: it trusts the visitor at the entrance, and in the middle of the visit
# it asks for a click, which the test gives with window.hmTick().
ASKS_A_CLICK_LATER = """
window.turnstile = {
  render: function (box, options) {
    var token = function () { options.callback("XXXX.DUMMY.TOKEN.XXXX"); };
    window.tsOptions = options;
    if (document.getElementById("words")) setTimeout(token, 0);
    else {
      window.hmTick = token;
      setTimeout(function () { options["before-interactive-callback"](); }, 100);
    }
    return "widget-1";
  },
  reset: function () {}, remove: function () {}
};
window.jevaduPerson();
"""


@pytest.mark.browser
def test_a_click_asked_in_the_middle_of_a_visit_brings_the_project_back(site, chromium) -> None:  # noqa: ANN001, F811
    """Seen live on 23 December 2026: half an hour later, Cloudflare asked for the click. The
    window over the page closes so that the box can be reached; after the click, the project that
    the visitor had asked for opens by itself."""
    client, _, ids, _ = site
    cloudflare = Cloudflare()
    copy = entered_by(client, cloudflare)
    page = served(chromium, copy, **WIDE)
    played(page, ASKS_A_CLICK_LATER)
    page.goto(SEARCH)
    page.wait_for_selector("#results")
    page.evaluate("window.hmBefore = true")
    copy.cookies.clear()
    page.locator(f"#result-{ids['Pebble Pay']} .result-link").click()
    page.wait_for_selector("#person-check.shown:has-text('Your pass for this site has ended')")
    page.wait_for_selector("#viewer", state="hidden")
    # nobody ticks: the box waits for somebody, and says so
    assert page.evaluate("window.tsOptions['refresh-timeout']") == "manual"
    page.evaluate("window.tsOptions['timeout-callback']()")
    page.wait_for_selector("#person-check.shown:has-text('Nobody ticked the box in time')")
    page.evaluate("window.hmTick()")
    page.wait_for_selector("#viewer[open] .project-title:has-text('Pebble Pay')")
    assert page.evaluate("window.hmBefore") is True and len(cloudflare.asked) == 2
    assert page.locator("#person-check").count() == 0
    assert f"open={ids['Pebble Pay']}" in page.url
    page.context.close()


@pytest.mark.browser
def test_a_pass_not_renewed_brings_the_entrance_back(site, chromium, monkeypatch) -> None:  # noqa: ANN001, F811
    client, _, ids, _ = site
    cloudflare = Cloudflare()
    copy = entered_by(client, cloudflare)
    page = served(chromium, copy, **WIDE)
    played(page, GIVES_TOKENS)
    page.goto(SEARCH)
    page.wait_for_selector("#results")
    copy.cookies.clear()
    cloudflare.answer = {"success": False}
    page.locator(f"#result-{ids['Pebble Pay']} .result-link").click()
    page.wait_for_selector("#words:has-text('could not confirm that you are a person')")
    page.context.close()


@pytest.mark.browser
def test_a_check_whose_pass_ended_runs_by_itself(site, chromium) -> None:  # noqa: ANN001, F811
    """The check of a submission on Vercel is read as a stream, outside htmx: its own request is
    answered by the entrance too, and starts again once the pass is back."""
    client, _, _, database = site
    checkable(database)
    cloudflare = Cloudflare()
    asker = httpx.Client(transport=httpx.MockTransport(cloudflare))
    copy = client.make(app_options={"public": True, "serverless": True, "turnstile_client": asker},
                       public_salt=SecretStr(SALT), turnstile_site_key=SITE_KEY,
                       turnstile_secret_key=SecretStr(SECRET), public_entrance=True)  # fmt: skip
    page = served(chromium, copy, reduced_motion="reduce")
    played(page, GIVES_TOKENS)
    page.goto("http://site.test/")
    page.fill("#check-repo", "github.com/sample-org/pebble-pay")
    copy.cookies.clear()
    page.locator("#check button[type=submit]").click()
    page.wait_for_selector("#viewer[open] .check-result")
    assert len(cloudflare.asked) == 2
    page.context.close()


@pytest.mark.browser
def test_a_form_is_not_sent_twice_by_itself(site, chromium) -> None:  # noqa: ANN001, F811
    """What writes something, such as reading a project again, waits for the visitor to press."""
    client, _, ids, database = site
    checkable(database)
    own_id(database, ids["Pebble Pay"], "0.0.4870201", "topic")
    copy = entered_by(client, Cloudflare())
    page = served(chromium, copy, **WIDE)
    played(page, GIVES_TOKENS)
    page.goto(f"http://site.test/project/{ids['Pebble Pay']}")
    button = page.locator("[hx-post*='/read-again']").first
    button.wait_for()
    posted = []
    page.on("request", lambda one: one.method == "POST" and posted.append(one.url))
    copy.cookies.clear()
    button.click()
    page.wait_for_selector(".hm-person-note:has-text('You can try again now')")
    assert sum("/read-again" in url for url in posted) == 1
    page.context.close()

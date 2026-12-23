"""Small records that a visitor's browser keeps and gives back, sealed by this server: the request
that waits while GitHub signs a person in and the pass of the copy's owner (web/github_app.py), and
the pass of the entrance (web/entrance.py).

A record is its JSON in base64 with an HMAC-SHA256 under a key made for one purpose, so a record
sealed for one use is refused for another. It is signed, not hidden: whoever holds it can read it.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from typing import Any


def _key(secret: str, purpose: str) -> bytes:
    """A key of its own for each purpose, made from a secret of this server."""
    return hashlib.sha256(f"jevadu-{purpose}-cookie|{secret}".encode()).digest()


def seal(record: dict[str, Any], secret: str, purpose: str) -> str:
    """A small record for a cookie: its JSON in base64, and their HMAC-SHA256 under the key of
    `purpose`."""
    body = base64.urlsafe_b64encode(json.dumps(record).encode("utf-8")).decode("ascii")
    mark = hmac.new(_key(secret, purpose), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{mark}"


def unseal(cookie: str, secret: str, purpose: str) -> dict[str, Any] | None:
    """The record of a cookie sealed for `purpose`, or None when it is missing or changed. A mark
    that is not plain ASCII is refused, since hmac.compare_digest refuses to compare it."""
    body, _, mark = (cookie or "").rpartition(".")
    if not body or not secret or not mark.isascii():
        return None
    good = hmac.new(_key(secret, purpose), body.encode("ascii", "replace"),
                    hashlib.sha256).hexdigest()  # fmt: skip
    if not hmac.compare_digest(good, mark):
        return None
    try:
        record = json.loads(base64.urlsafe_b64decode(body.encode("ascii")))
    except (binascii.Error, ValueError):
        return None
    return record if isinstance(record, dict) else None

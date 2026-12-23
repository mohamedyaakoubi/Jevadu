"""The real Chromium of the tests that drive a browser (the mark "browser"), for every test file."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest


@contextmanager
def real_chromium() -> Iterator[Any]:
    """Chromium, started by Playwright. Where it is not installed (python -m playwright install
    chromium), the tests that need it are skipped. With BROWSER_TESTS_REQUIRED, as on GitHub, they
    fail: a run that found no browser never looks like a good one."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as driver:
        try:
            browser = driver.chromium.launch()
        except sync_api.Error as error:
            words = f"no Chromium for Playwright here: {error.message.splitlines()[0]}"
            if os.environ.get("BROWSER_TESTS_REQUIRED"):
                pytest.fail(words)
            pytest.skip(words)
        yield browser
        browser.close()

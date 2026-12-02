"""Polite HTTP access: honest user agent, robots.txt, timeouts."""

from __future__ import annotations

import time
import urllib.robotparser
from urllib.parse import urlparse

import requests

USER_AGENT = (
    "TeleCardUssdCodesBot/1.0 "
    "(+https://github.com/elsycharles/telecard-ussd-codes)"
)
TIMEOUT = (15, 60)  # seconds to connect, seconds to read
ATTEMPTS = 3
RETRY_PAUSE = 10  # seconds, times the attempt
PAUSE = 1.0  # seconds between two pages


class Fetcher:
    """Downloads pages, refusing URLs disallowed by robots.txt."""

    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.session.headers.update(
            {"User-Agent": USER_AGENT, "Accept-Language": "fr,en;q=0.8"}
        )
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last_request: float | None = None

    def _allowed(self, url: str) -> bool:
        parts = urlparse(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser = urllib.robotparser.RobotFileParser()
            try:
                response = self.session.get(f"{origin}/robots.txt", timeout=TIMEOUT)
            except requests.RequestException:
                response = None
            if response is not None and response.status_code == 200:
                parser.parse(response.text.splitlines())
                self._robots[origin] = parser
            else:
                self._robots[origin] = None  # no robots.txt: nothing disallowed
        parser = self._robots[origin]
        return parser is None or parser.can_fetch(USER_AGENT, url)

    def get(self, url: str) -> requests.Response:
        if not self._allowed(url):
            raise PermissionError(f"robots.txt disallows {url}")
        # One page at a time, with a pause between them: the operators' sites are read
        # once a day, and there is no reason to read them any faster than a person would.
        if self._last_request is not None:
            wait = PAUSE - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
        # A slow site is not a broken one: yas.mg can take more than half a minute for a
        # page, and a network blip is not a reason to wait until tomorrow.
        for attempt in range(1, ATTEMPTS + 1):
            self._last_request = time.monotonic()
            try:
                response = self.session.get(url, timeout=TIMEOUT)
                if response.status_code < 500 or attempt == ATTEMPTS:
                    response.raise_for_status()
                    return response
            except (requests.ConnectionError, requests.Timeout):
                if attempt == ATTEMPTS:
                    raise
            time.sleep(RETRY_PAUSE * attempt)
        raise RuntimeError("unreachable")  # the loop always returns or raises

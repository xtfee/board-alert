from __future__ import annotations

import random
import time

from curl_cffi import requests


class SourceError(RuntimeError):
    pass


class Source:
    """Shared by all sites: a browser-like session and a pause after every request."""
    name = ""
    pause = (2.0, 4.5)

    def __init__(self, session=None, sleep=time.sleep):
        self.session = session or requests.Session(impersonate="chrome")
        self.sleep = sleep

    def get(self, url: str):
        r = self.session.get(url, timeout=30)
        self.sleep(random.uniform(*self.pause))
        return r

    def search(self, queries: list[str], max_price: float) -> list:
        raise NotImplementedError

    def complete(self, listing) -> None:
        """Fills in what the search results leave out. Nothing by default."""

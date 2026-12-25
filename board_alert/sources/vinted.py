from __future__ import annotations

import html
import re
from urllib.parse import quote

from ..models import Listing
from .base import Source, SourceError

HOME = "https://www.vinted.pl"
URL = HOME + "/catalog?search_text={q}&order=newest_first&price_to={price:.0f}&currency=PLN"
TILE = re.compile(r'alt="([^"]*)" class="web_ui__Image__content" data-testid="product-item-id-(\d+)--image--img"')
LINK = re.compile(r'href="(/items/(\d+)-[^"?]*)')
ALT = re.compile(
    r"^(?P<title>.*?)(?:, brand: (?P<brand>[^,]*))?(?:, condition: (?P<condition>[^,]*))?(?:, size: (?P<size>[^,]*))?"
    r", (?P<price>[\d.]+) zł(?:, (?P<total>[\d.]+) zł)?$", re.S)
OG_DESCRIPTION = re.compile(r'<meta property="og:description" content="([^"]*)"')


class Vinted(Source):
    """The ordinary search page: every tile carries title, condition and price in its alt text."""
    name = "Vinted"
    attempts = 3

    def search(self, queries, max_price):
        self.get(HOME + "/")                                    # anonymous session cookies
        found = {}
        for q in queries:
            page = self._page(URL.format(q=quote(q), price=max_price))
            found |= {x.id: x for x in parse_search(page)}
        return list(found.values())

    def _page(self, url: str) -> str:
        for attempt in range(self.attempts):
            r = self.get(url)
            if r.status_code == 200 and "product-item-id" in r.text:
                return r.text
            self.sleep(8 + attempt * 10)
            self.session.cookies.clear()
            self.get(HOME + "/")
        raise SourceError(f"HTTP {r.status_code}, no listings on the page")

    def complete(self, listing):
        """The description is only on the listing's own page, and that is where sizes hide."""
        r = self.get(listing.url)
        if r.status_code != 200:
            raise SourceError(f"HTTP {r.status_code}")
        m = OG_DESCRIPTION.search(r.text)
        listing.description = html.unescape(m.group(1)) if m else ""


def parse_search(page: str) -> list[Listing]:
    links = {item: href for href, item in LINK.findall(page)}
    out = []
    for alt, item in TILE.findall(page):
        m = ALT.match(html.unescape(alt).strip())
        if m:
            out.append(Listing(
                id=f"vinted:{item}", source="Vinted", title=" ".join(m["title"].split()), price=float(m["price"]),
                total=float(m["total"]) if m["total"] else None, condition=m["condition"] or "",
                url=HOME + links.get(item, f"/items/{item}")))
    return out

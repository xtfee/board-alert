from __future__ import annotations

import html
import re
from urllib.parse import quote

from ..models import Listing
from .base import Source, SourceError

URL = ("https://www.olx.pl/api/v1/offers/?offset=0&limit=40&query={q}"
       "&sort_by=created_at:desc&filter_float_price:to={price:.0f}")


class Olx(Source):
    """The JSON the OLX web app itself uses; it already contains the full description."""
    name = "OLX"

    def search(self, queries, max_price):
        found = {}
        for q in queries:
            r = self.get(URL.format(q=quote(q), price=max_price))
            if r.status_code != 200:
                raise SourceError(f"HTTP {r.status_code}")
            for offer in r.json().get("data", []):
                x = parse_offer(offer)
                found[x.id] = x
        return list(found.values())


def parse_offer(o: dict) -> Listing:
    price = next(((p.get("value") or {}).get("value") for p in o.get("params") or [] if p.get("key") == "price"), None)
    description = html.unescape(re.sub(r"<[^>]+>", " ", o.get("description") or ""))
    return Listing(
        id=f"olx:{o['id']}", source="OLX", title=o.get("title", ""), price=price, url=o.get("url", ""),
        place=((o.get("location") or {}).get("city") or {}).get("name", ""),
        description=" ".join(description.split()))

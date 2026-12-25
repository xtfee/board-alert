from types import SimpleNamespace

import pytest

from board_alert.sources.base import SourceError
from board_alert.sources.olx import Olx
from board_alert.sources.vinted import Vinted, parse_search


class Session:
    """Answers with the given responses in order and repeats the last one."""
    def __init__(self, *responses):
        self.responses, self.urls = list(responses), []
        self.cookies = SimpleNamespace(clear=lambda: None)

    def get(self, url, timeout):
        self.urls.append(url)
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        return r


def page(text="", status=200, json=None):
    return SimpleNamespace(status_code=status, text=text, json=lambda: json)


def quiet(seconds):
    pass


def test_olx_offer():
    offer = {"id": 7, "title": "Wiązania M", "url": "https://example.test/7", "description": "Stan <b>dobry</b>&amp; komplet<br>śrub",
             "params": [{"key": "state"}, {"key": "price", "value": {"value": 250}}], "location": {"city": {"name": "Kraków"}}}
    x, = Olx(Session(page(json={"data": [offer]})), quiet).search(["wiązania", "burton"], 500)
    assert (x.id, x.price, x.place, x.description) == ("olx:7", 250, "Kraków", "Stan dobry & komplet śrub")


def test_olx_error():
    with pytest.raises(SourceError, match="403"):
        Olx(Session(page(status=403)), quiet).search(["x"], 500)


TILE = ('<a href="/items/55-wiazania?ref=1"></a><img alt="Wiązania Burton, M, brand: Burton, condition: Very good, size: M, 200.00 zł, '
        '212.90 zł" class="web_ui__Image__content" data-testid="product-item-id-55--image--img">')


def test_vinted_tile_with_a_comma_in_the_title():
    x, = parse_search(TILE)
    assert (x.id, x.title, x.price, x.total, x.condition) == ("vinted:55", "Wiązania Burton, M", 200, 212.9, "Very good")
    assert x.url == "https://www.vinted.pl/items/55-wiazania"


def test_vinted_retries_and_then_gives_up():
    home, blocked = page(), page("captcha")
    assert len(Vinted(Session(home, blocked, home, page(TILE)), quiet).search(["x"], 500)) == 1
    with pytest.raises(SourceError):
        Vinted(Session(blocked), quiet).search(["x"], 500)


def test_vinted_description():
    x, = parse_search(TILE)
    Vinted(Session(page('<meta property="og:description" content="Rozmiar &quot;M&quot;, 37-41">')), quiet).complete(x)
    assert x.description == 'Rozmiar "M", 37-41'

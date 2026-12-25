import pytest
from helpers import PROFILE, ad, facts

from board_alert.assessors.llm import AssessorError
from board_alert.notify import LIMIT, Telegram, format_digest, format_one
from board_alert.decide import decide
from board_alert.pipeline import run
from board_alert.store import Store


class Source:
    name = "OLX"

    def __init__(self, *listings, fail=False):
        self.listings, self.fail, self.opened = list(listings), fail, 0

    def search(self, queries, max_price):
        if self.fail:
            raise RuntimeError("HTTP 403")
        return self.listings

    def complete(self, x):
        self.opened += 1
        if x.title.endswith("broken page"):
            raise RuntimeError("HTTP 500")
        x.description = "opened"


class Backend:
    name = "fake"

    def __init__(self, result=None):
        self.result, self.read = result or facts(), []

    def assess(self, listings):
        if isinstance(self.result, Exception):
            raise self.result
        self.read += [x.id for x in listings]
        return {x.id: dict(self.result) for x in listings}


class Inbox:
    def __init__(self, broken=False):
        self.messages, self.broken = [], broken

    def send(self, text):
        if self.broken:
            raise RuntimeError("no network")
        self.messages.append(text)


@pytest.fixture
def store():
    s = Store()
    s.mark_seen(PROFILE, [ad(id="old")])        # so that the next run is not the first one
    return s


def go(store, source, backend=None, inbox=None, **kw):
    inbox = inbox or Inbox()
    return run(PROFILE, store, [source], inbox, backends=[backend or Backend()], **kw), inbox.messages


def test_a_match_is_sent_once(store):
    source = Source(ad())
    assert len(go(store, source)[1]) == 1
    assert go(store, source)[1] == []


def test_first_run_sends_one_digest():
    _, messages = go(Store(), Source(ad(id="1"), ad(id="2")))
    assert len(messages) == 1 and "2 matching now" in messages[0]


def test_model_is_not_asked_about_obvious_misses(store):
    backend = Backend()
    go(store, Source(ad("Narty + wiązania", id="ski"), ad(id="ok"), ad(id="dear", price=900)), backend)
    assert backend.read == ["ok"]


def test_listing_is_retried_when_every_backend_fails(store):
    source = Source(ad())
    stats, messages = go(store, source, Backend(AssessorError("limit", fatal=True)))
    assert messages == [] and stats["retry_later"] == 1
    assert len(go(store, source)[1]) == 1


def test_listing_is_retried_when_the_message_did_not_go_out(store):
    source, backend = Source(ad()), Backend()
    go(store, source, backend, Inbox(broken=True))
    _, messages = go(store, source, backend)
    assert len(messages) == 1 and backend.read == ["olx:1"]      # facts came from the cache


def test_page_that_cannot_be_opened_is_retried(store):
    stats, _ = go(store, Source(ad("Wiązania M broken page", description="")))
    assert stats["retry_later"] == 1 and stats["assessed"] == 0


def test_dry_run_remembers_nothing(store):
    source = Source(ad())
    assert len(go(store, source, dry=True)[1]) == 1
    assert len(go(store, source)[1]) == 1


def test_changed_text_is_read_again(store):
    backend = Backend()
    go(store, Source(ad()), backend, dry=True)
    go(store, Source(ad(description="Jednak rozmiar S.")), backend, dry=True)
    assert backend.read == ["olx:1", "olx:1"]


def test_unsure_listings_are_sent_only_if_the_profile_says_so(store, monkeypatch):
    no_size = Backend(facts(size_letters=[]))
    assert go(store, Source(ad(id="1")), no_size)[1] == []
    monkeypatch.setattr(PROFILE, "notify_unsure", True)
    _, messages = go(store, Source(ad(id="2")), no_size)
    assert "ask the seller" in messages[0]


def test_broken_source_warns_once_and_reports_recovery(store):
    inbox = Inbox()
    for _ in range(5):
        go(store, Source(fail=True), inbox=inbox)
    assert len(inbox.messages) == 1 and "has not answered" in inbox.messages[0]
    go(store, Source(), inbox=inbox)
    assert "works again" in inbox.messages[1]


def test_one_broken_source_does_not_stop_the_other(store):
    inbox = Inbox()
    run(PROFILE, store, [Source(fail=True), Source(ad())], inbox, backends=[Backend()])
    assert len(inbox.messages) == 1


def test_ad_cannot_inject_html():
    x = ad("<a href='x'>M</a>")
    assert "<a" not in format_one(x, decide(facts(), PROFILE), PROFILE)


def test_long_digest_is_split():
    d = decide(facts(), PROFILE)
    parts = format_digest([(ad("Wiązania " + "x" * 80, id=str(i), url="https://example.test/" + "y" * 60), d) for i in range(60)], PROFILE)
    assert len(parts) > 1 and all(len(p) <= LIMIT for p in parts)
    assert sum(p.count("•") for p in parts) == 60


def test_telegram_error_does_not_leak_the_token():
    class Response:
        status_code = 401
    with pytest.raises(RuntimeError) as e:
        Telegram("SECRET", "1", post=lambda *a, **k: Response(), sleep=lambda s: None).send("hi")
    assert "SECRET" not in str(e.value)


def test_backends_can_be_chosen_by_the_environment(monkeypatch, tmp_path):
    from board_alert import __main__ as cli
    used = []
    monkeypatch.setenv("BACKENDS", "openai, rules")
    monkeypatch.setattr("sys.argv", ["board_alert", "dry", "--state", str(tmp_path / "s.db")])
    monkeypatch.setattr(cli, "run", lambda profile, *a, **k: used.extend(profile.backends))
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **k: None, raising=False)
    cli.main()
    assert used == ["openai", "rules"]

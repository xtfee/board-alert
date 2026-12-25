"""Command line: python -m board_alert {demo,dry,run,reset}."""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from .models import Listing
from .notify import Console, Telegram
from .pipeline import run
from .profile import Profile
from .sources import SOURCES
from .store import Store

ROOT = Path(__file__).resolve().parent.parent


class DemoSource:
    name = "OLX"

    def __init__(self, listings: list[Listing]):
        self.listings = listings

    def search(self, queries, max_price):
        return self.listings


class RecordedAssessor:
    """Replays the answers Codex gave for the demo listings, so the demo needs no login."""
    name = "recorded"

    def __init__(self, facts: dict):
        self.facts = facts

    def assess(self, listings):
        return {x.id: self.facts[x.id] for x in listings if x.id in self.facts}


def demo(live: bool) -> None:
    data = json.loads((ROOT / "demo" / "listings.json").read_text(encoding="utf-8"))
    profile = Profile.load("snowboard-bindings")
    profile.notify_unsure = True
    backends = None if live else [RecordedAssessor(json.loads((ROOT / "demo" / "facts.json").read_text(encoding="utf-8")))]
    store = Store()
    store.mark_seen(profile, [Listing("demo:0", "OLX", "", 0)])     # not a first run: separate messages
    run(profile, store, [DemoSource([Listing(**x) for x in data])], Console(), backends=backends)


def telegram() -> Telegram:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, eq, value = line.partition("=")
            if eq and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip('"'))
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT")
    if not token or not chat:
        sys.exit("Set TELEGRAM_TOKEN and TELEGRAM_CHAT in the environment or in .env")
    return Telegram(token, chat)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    p = argparse.ArgumentParser(prog="board_alert", description=__doc__)
    p.add_argument("command", choices=["demo", "dry", "run", "reset"],
                   help="demo: sample listings, no accounts needed; dry: real search, printed only; "
                        "run: real search, new matches go to Telegram; reset: forget seen listings")
    p.add_argument("--profile", default="snowboard-bindings", help="name of a file in profiles/")
    p.add_argument("--state", default=str(ROOT / "state.db"))
    p.add_argument("--live", action="store_true", help="demo: ask the real model instead of the recorded answers")
    a = p.parse_args()

    if a.command == "demo":
        return demo(a.live)
    profile, store = Profile.load(a.profile), Store(a.state)
    if os.environ.get("BACKENDS"):          # the same profile runs with other models elsewhere
        profile.backends = [name.strip() for name in os.environ["BACKENDS"].split(",")]
    if a.command == "reset":
        store.db.execute("DELETE FROM seen WHERE profile=?", (profile.name,))
        store.db.commit()
        return print(f"Forgot all listings seen for {profile.name}.")
    dry = a.command == "dry"
    run(profile, store, [SOURCES[name]() for name in profile.queries], Console() if dry else telegram(), dry=dry)


if __name__ == "__main__":
    main()

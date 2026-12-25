"""What the bot remembers between runs, in one SQLite file."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time

from .models import Facts, Listing
from .profile import Profile

KEEP_DAYS = 60


class Store:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS seen (profile TEXT, id TEXT, at REAL, PRIMARY KEY (profile, id));
            CREATE TABLE IF NOT EXISTS facts (key TEXT PRIMARY KEY, facts TEXT, at REAL);
            CREATE TABLE IF NOT EXISTS health (source TEXT PRIMARY KEY, failures INTEGER, warned REAL);""")

    def is_seen(self, profile: Profile, listing: Listing) -> bool:
        return self.db.execute("SELECT 1 FROM seen WHERE profile=? AND id=?", (profile.name, listing.id)).fetchone() is not None

    def is_first_run(self, profile: Profile) -> bool:
        return self.db.execute("SELECT 1 FROM seen WHERE profile=? LIMIT 1", (profile.name,)).fetchone() is None

    def mark_seen(self, profile: Profile, listings: list[Listing]) -> None:
        # The date moves forward while a listing is still online, so only dead ones expire.
        self.db.executemany("INSERT OR REPLACE INTO seen VALUES (?,?,?)",
                            [(profile.name, x.id, time.time()) for x in listings])
        self.db.commit()

    @staticmethod
    def _key(profile: Profile, x: Listing) -> str:
        return hashlib.sha256(f"{profile.fingerprint}|{x.id}|{x.text}".encode()).hexdigest()

    def cached_facts(self, profile: Profile, x: Listing) -> Facts | None:
        row = self.db.execute("SELECT facts FROM facts WHERE key=?", (self._key(profile, x),)).fetchone()
        return json.loads(row[0]) if row else None

    def save_facts(self, profile: Profile, x: Listing, facts: Facts) -> None:
        self.db.execute("INSERT OR REPLACE INTO facts VALUES (?,?,?)",
                        (self._key(profile, x), json.dumps(facts, ensure_ascii=False), time.time()))
        self.db.commit()

    def source_ok(self, source: str) -> bool:
        """Resets the failure count. True if a warning had been sent, so recovery is worth a message."""
        row = self.db.execute("SELECT warned FROM health WHERE source=?", (source,)).fetchone()
        self.db.execute("INSERT OR REPLACE INTO health VALUES (?,0,0)", (source,))
        self.db.commit()
        return bool(row and row[0])

    def source_failed(self, source: str, warn_after: int = 3, warn_every_h: float = 12) -> bool:
        """Counts a failure. True if it is time to warn: not on the first hiccup, not every run."""
        failures, warned = self.db.execute("SELECT failures, warned FROM health WHERE source=?",
                                           (source,)).fetchone() or (0, 0)
        warn = failures + 1 >= warn_after and time.time() - warned > warn_every_h * 3600
        self.db.execute("INSERT OR REPLACE INTO health VALUES (?,?,?)",
                        (source, failures + 1, time.time() if warn else warned))
        self.db.commit()
        return warn

    def cleanup(self) -> None:
        old = time.time() - KEEP_DAYS * 86400
        self.db.execute("DELETE FROM seen WHERE at<?", (old,))
        self.db.execute("DELETE FROM facts WHERE at<?", (old,))
        self.db.commit()

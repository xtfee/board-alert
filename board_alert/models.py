"""The three objects that travel through the pipeline."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Listing:
    """One second-hand ad, whatever site it came from."""
    id: str                     # "olx:123", "vinted:456"
    source: str
    title: str
    price: float | None
    url: str = ""
    place: str = ""
    description: str = ""
    condition: str = ""
    total: float | None = None  # price with buyer fees, if the site shows it

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.description}"


# Facts are a plain dict whose keys are the [[fields]] of the active profile,
# e.g. {"item": "bindings", "boot_ranges": [...], "mount": "disc", ...}
Facts = dict


@dataclass
class Decision:
    verdict: str                # "match" | "ask" | "reject"
    reasons: list[str]
    preferred: bool = False     # also meets the nice-to-have in [prefer]

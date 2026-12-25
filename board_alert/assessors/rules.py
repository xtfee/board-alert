"""Regular expressions instead of a model: the first version of this project.

Kept for two reasons: it is the fallback when the model is unavailable, and it is the baseline
the model is measured against. It only knows snowboard bindings.
"""
from __future__ import annotations

import re

from ..models import Facts, Listing
from ..profile import Profile
from .llm import AssessorError

I = re.I
BOARD = re.compile(r"\bdesk[aęiąo]\w*|\bboard\b|\b1[0-7]\d\s*(?:cm)?\b", I)
SKI = re.compile(r"\bnart\w*|narciarsk|\bski\b|skitur|skitour|\bdin\b", I)
PART = re.compile(r"cleat|wkładk|\bheel\b|\btoe\b|części|\bpart\b|\bpasek\b|\bpaski\b|\bdysk|highback|\bklucz|\bpin", I)
OTHER = re.compile(r"kurtk|spodnie|pokrowiec|torb[ay]|gogle|kask|r[eę]kawic|\bsplit|wakeboard|\bbuty?\b", I)
BINDINGS = re.compile(r"wi[aą]zani|wi[aą]za[nń]\b|binding", I)
WOMEN = re.compile(r"damsk|women|wmn|\blady\b|dla kobiet|dla pań|stiletto|scribe|lexa|citizen|escapade|\bjuliet|"
                   r"trilogy|\brosa\b|\blegacy\b|vendetta|rhythm|cassette|\bbean\b|\bfay\b|\bmint\b|limelight", I)
KIDS = re.compile(r"dzieci|junior|youth|\bkids?\b|smalls|\bgrom\b|cadet|micron|minishred|zipline", I)
EST = re.compile(r"\best\b", I)
BROKEN = re.compile(r"uszkodz|na części|pękni[eę]|kruszy|złaman|do naprawy", I)
REAR = re.compile(r"\bflow\b|fastec|supermatic|cinch|\bnx\s?(?:one|two|2|1)?\b|rear[\s-]?entry", I)
STEP_ON, STEP_IN = re.compile(r"step[\s-]?on", I), re.compile(r"step[\s-]?in\b|clicker|\bsi\b|wpinan", I)

LETTER = r"XS|S\s*[/\\-]\s*M|S|M\s*[/\\-]\s*L|M|L\s*[/\\-]\s*XL|L|XL"
SIZE_WORD = re.compile(rf"(?:rozm\w*\.?|size|wielko\w*)\s*:?\s*({LETTER})(?!\w)", I)
SIZE_BARE = re.compile(rf"(?<![\w/])({LETTER})(?![\w/])")

EU, US, CM = r"(3[4-9](?:\.5)?|4[0-9](?:\.5)?)", r"(\d{1,2}(?:\.5)?)", r"(2[2-9](?:\.5)?|3[0-2](?:\.5)?)"
TO = r"\s*(?:[-–—/]|do|to)\s*"
RANGES = [("eu", rf"(?<![\d.]){EU}{TO}{EU}(?!\d|\.\d|\s*(?:zł|pln|cm|kg|%))"),
          ("us", rf"\bus\s*:?\s*(?:od\s*)?{US}{TO}{US}\b"), ("us", rf"(?<![\d.]){US}{TO}{US}\s*us\b"),
          ("cm", rf"(?<![\d.]){CM}{TO}{CM}\s*(?:cm|mondo)"), ("cm", rf"\(\s*{CM}{TO}{CM}\s*\)")]
MAX_EU = rf"(?:but\w*|rozmiar\w*|rozm\.)\s+(?:\w+\s+)?(?:do|max\.?|maks\.?)\s*{EU}(?!\d|\.\d)"


def boot_ranges(text: str) -> list[dict]:
    t = text.replace(",", ".")
    out = [{"system": system, "from": float(a), "to": float(b)}
           for system, rx in RANGES for a, b in re.findall(rx, t, I) if float(a) < float(b)]
    return out + [{"system": "eu", "from": None, "to": float(x)} for x in re.findall(MAX_EU, t, I)]


def size_letters(listing: Listing) -> list[str]:
    m = SIZE_WORD.search(listing.title) or SIZE_WORD.search(listing.description) or SIZE_BARE.search(listing.title)
    return [re.sub(r"\s*[\\-]\s*|\s*/\s*", "/", m.group(1).upper())] if m else []


class RulesAssessor:
    name = "rules"

    def __init__(self, profile: Profile):
        self.profile = profile

    def assess(self, listings: list[Listing]) -> dict[str, Facts]:
        if self.profile.name != "snowboard-bindings":
            raise AssessorError("the rules only cover snowboard bindings", fatal=True)
        return {x.id: self.facts(x) for x in listings}

    @staticmethod
    def facts(x: Listing) -> Facts:
        title, text = x.title, x.text
        item = ("ski" if SKI.search(title) else "board_set" if BOARD.search(title) else
                "part" if PART.search(title) else "other" if OTHER.search(title) or not BINDINGS.search(title) else
                "bindings")
        entry = ("rear_entry" if REAR.search(title) else "step_on" if STEP_ON.search(title) else
                 "step_in" if STEP_IN.search(title) else "unknown")
        return {"item": item, "size_letters": size_letters(x), "boot_ranges": boot_ranges(text), "size_quotes": [],
                "mount": "est_only" if EST.search(text) else "unknown", "entry": entry,
                "audience": "women" if WOMEN.search(text) else "kids" if KIDS.search(text) else "unknown",
                "state": "broken" if BROKEN.search(x.description) else "unknown", "flex": None}

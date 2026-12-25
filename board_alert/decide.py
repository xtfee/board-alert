"""Facts + profile rules -> match / ask / reject.

The model never decides whether something fits. It reads the ad; this module, which is ordinary
code with ordinary tests, compares the facts with the profile and can say why.
"""
from __future__ import annotations

from .models import Decision, Facts
from .profile import Profile

UNKNOWN = "unknown"


def check_size(facts: Facts, rule: dict) -> tuple[str, str]:
    """A stated range beats a letter: an "M" is 37-41 at one brand and 41-44 at another."""
    slack = rule.get("slack_below", 0)
    ranges = [fix_unit(r) for r in facts.get(rule["ranges"]) or [] if r["from"] is not None or r["to"] is not None]
    if ranges:
        for r in ranges:
            want = rule["want"][r["system"]]
            low = r["from"] if r["from"] is not None else float("-inf")
            high = r["to"] if r["to"] is not None else float("inf")
            # Half a size of slack at the bottom ("43-44" is fine for a 42.5 boot), none at the
            # top: a binding that ends at 42 does not close around a 42.5 boot.
            if low - slack <= want <= high:
                return "match", f"size {show(r)} covers {want:g} {r['system'].upper()}"
        return "reject", "size " + ", ".join(show(r) for r in ranges) + " does not fit"
    letters = facts.get(rule["letters"]) or []
    if not letters:
        return "ask", "size not stated"
    if set(letters) & set(rule["accept_letters"]):
        return "match", "size " + ", ".join(letters)
    return "reject", "size " + ", ".join(letters)


def fix_unit(r: dict) -> dict:
    """EU sizes (34-50), cm (22-32) and US (4-15) do not overlap, so the number gives the unit away."""
    n = r["from"] if r["from"] is not None else r["to"]
    system = "us" if 4 <= n <= 15 else "cm" if 20 <= n <= 32 else "eu" if 33 <= n <= 52 else r["system"]
    return r | {"system": system}


def show(r: dict) -> str:
    unit = r["system"].upper()
    if r["from"] is None:
        return f"up to {r['to']:g} {unit}"
    if r["to"] is None:
        return f"{r['from']:g}+ {unit}"
    if r["from"] == r["to"]:
        return f"{r['to']:g} {unit}"
    return f"{r['from']:g}-{r['to']:g} {unit}"


def check_value(facts: Facts, rule: dict) -> tuple[str, str]:
    name, value = rule["field"], facts.get(rule["field"], UNKNOWN)
    if "accept" in rule and value not in rule["accept"]:
        return ("ask" if value == UNKNOWN else "reject"), f"{name}: {value}"
    if value in rule.get("reject", []):
        return "reject", f"{name}: {value}"
    return "match", ""


def decide(facts: Facts, profile: Profile) -> Decision:
    results = [check_size(facts, r) if "ranges" in r else check_value(facts, r) for r in profile.rules]
    for verdict in ("reject", "ask", "match"):          # the worst result wins
        reasons = [why for v, why in results if v == verdict and why]
        if any(v == verdict for v, _ in results):
            break
    p = profile.prefer
    value = facts.get(p["field"]) if p else None
    preferred = verdict == "match" and value is not None and p["from"] <= value <= p["to"]
    return Decision(verdict, reasons, preferred)

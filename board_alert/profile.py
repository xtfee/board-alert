"""Loads a gear profile (TOML) and turns its fields into a JSON Schema.

A profile holds everything specific to one kind of gear: what to search for, which facts to
extract from a listing and which rules those facts must meet. New gear means a new file here,
not new code.
"""
from __future__ import annotations

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

PROFILES = Path(__file__).resolve().parent.parent / "profiles"

NUMBER_OR_NULL = {"type": ["number", "null"]}
RANGE = {
    "type": "object", "additionalProperties": False,
    "required": ["system", "from", "to"],
    "properties": {"system": {"type": "string", "enum": ["eu", "us", "cm"]},
                   "from": NUMBER_OR_NULL, "to": NUMBER_OR_NULL},
}


def field_schema(f: dict) -> dict:
    kind = f["type"]
    if kind == "enum":
        schema = {"type": "string", "enum": f["values"]}
    elif kind == "list":
        schema = {"type": "array", "items": {"type": "string", "enum": f["values"]}}
    elif kind == "ranges":
        schema = {"type": "array", "items": RANGE}
    elif kind == "number":
        schema = dict(NUMBER_OR_NULL)
    elif kind == "quotes":
        schema = {"type": "array", "items": {"type": "string"}}
    else:
        raise ValueError(f"unknown field type {kind!r} in field {f['name']!r}")
    return schema | {"description": " ".join(f["help"].split())}


@dataclass
class Profile:
    name: str
    title: str
    max_price: float
    deal_price: float
    queries: dict[str, list[str]]
    title_must: re.Pattern
    title_never: re.Pattern
    fields: list[dict]
    rules: list[dict]
    prefer: dict
    backends: list[str]
    batch_size: int = 10
    model: str = ""
    notify_unsure: bool = False

    @classmethod
    def load(cls, name: str) -> "Profile":
        path = Path(name) if name.endswith(".toml") else PROFILES / f"{name}.toml"
        d = tomllib.loads(path.read_text(encoding="utf-8"))
        names = {f["name"] for f in d["fields"]}
        for r in d["rules"]:
            missing = {r.get("field"), r.get("ranges"), r.get("letters")} - {None} - names
            if missing:
                raise ValueError(f"{path.name}: rule uses unknown field(s) {sorted(missing)}")
        s, a = d["search"], d["assessor"]
        return cls(
            name=path.stem, title=d["title"], max_price=s["max_price"], deal_price=s["deal_price"],
            queries=s["queries"], title_must=re.compile(s["title_must"], re.I),
            title_never=re.compile(s["title_never"], re.I | re.X), fields=d["fields"], rules=d["rules"],
            prefer=d.get("prefer", {}), backends=a["backends"], batch_size=a.get("batch_size", 10),
            model=a.get("model", ""), notify_unsure=a.get("notify_unsure", False))

    def item_schema(self) -> dict:
        props = {f["name"]: field_schema(f) for f in self.fields}
        return {"type": "object", "additionalProperties": False,
                "required": list(props), "properties": props}

    def batch_schema(self) -> dict:
        """What the model must return: one object per listing, tagged with the listing number."""
        item = self.item_schema()
        item["properties"] = {"n": {"type": "integer"}} | item["properties"]
        item["required"] = ["n"] + item["required"]
        return {"type": "object", "additionalProperties": False, "required": ["listings"],
                "properties": {"listings": {"type": "array", "items": item}}}

    @property
    def fingerprint(self) -> str:
        """Changes whenever the extracted fields change, so stale cached facts are not reused."""
        return hashlib.sha256(json.dumps(self.item_schema(), sort_keys=True).encode()).hexdigest()[:12]

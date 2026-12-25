"""Free checks that run before the model, so it is not paid to read ski bindings and dresses.

This stage may only drop a listing that is certainly wrong. Anything debatable goes to the model.
"""
from __future__ import annotations

from .models import Listing
from .profile import Profile


def why_dropped(listing: Listing, profile: Profile) -> str | None:
    """Reason for dropping the listing, or None if it should be assessed."""
    if not listing.price or listing.price <= 0:
        return "no price"
    if listing.price > profile.max_price:
        return "too expensive"
    if not profile.title_must.search(listing.title):
        return "title is about something else"
    m = profile.title_never.search(listing.title)
    return f"title says {m.group(0).strip()!r}" if m else None

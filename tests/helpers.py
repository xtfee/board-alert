from board_alert.models import Listing
from board_alert.profile import Profile

PROFILE = Profile.load("snowboard-bindings")


def ad(title="Wiązania Union Force M", description="Stan dobry.", id="olx:1", price=300, **more):
    return Listing(id=id, source=more.pop("source", "OLX"), title=title, price=price, description=description, **more)


def facts(**changes):
    """Facts of a listing that matches; tests change one thing at a time."""
    return {"item": "bindings", "size_letters": ["M"], "boot_ranges": [], "size_quotes": ["M"], "mount": "disc",
            "entry": "straps", "audience": "men_or_unisex", "state": "ok", "flex": 5} | changes


def rng(system, low, high):
    return {"system": system, "from": low, "to": high}

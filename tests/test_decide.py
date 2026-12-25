import pytest
from helpers import PROFILE, facts, rng

from board_alert.decide import decide


def verdict(**changes):
    return decide(facts(**changes), PROFILE).verdict


def test_matching_listing_with_medium_flex_is_preferred():
    d = decide(facts(), PROFILE)
    assert (d.verdict, d.preferred) == ("match", True)
    assert not decide(facts(flex=8), PROFILE).preferred
    assert not decide(facts(flex=None), PROFILE).preferred


@pytest.mark.parametrize("system, low, high, expected", [
    ("eu", 38, 43, "match"), ("eu", 41, 42.5, "match"),
    ("eu", 37, 41, "reject"), ("eu", 39, 42, "reject"),     # ends below the boot
    ("eu", 43, 44, "match"),                                # half a size of slack at the bottom
    ("eu", 43.5, 47, "reject"),
    ("us", 8, 11, "match"), ("us", 5, 8, "reject"),
    ("cm", 25, 27.5, "match"), ("cm", 28.5, 31, "reject"),
    ("eu", None, 42, "reject"), ("eu", None, 44, "match"), ("eu", 43, None, "match"), ("eu", 44, None, "reject"),
])
def test_boot_range(system, low, high, expected):
    assert verdict(boot_ranges=[rng(system, low, high)]) == expected


def test_range_beats_letter():
    assert verdict(size_letters=["M"], boot_ranges=[rng("eu", 37, 41)]) == "reject"
    assert verdict(size_letters=["L"], boot_ranges=[rng("cm", 26.5, 28.5)]) == "match"


def test_one_of_several_offered_sizes_is_enough():
    sizes = [rng("eu", 39, 42), rng("eu", 42, 44), rng("eu", 44, 46)]
    assert verdict(size_letters=["M", "L", "XL"], boot_ranges=sizes) == "match"


def test_wrong_unit_is_corrected():
    assert verdict(boot_ranges=[rng("eu", 25, 27.5)]) == "match"
    assert verdict(boot_ranges=[rng("cm", 40, 43.5)]) == "match"


def test_no_size_means_ask():
    d = decide(facts(size_letters=[], boot_ranges=[]), PROFILE)
    assert (d.verdict, d.reasons, d.preferred) == ("ask", ["size not stated"], False)
    assert verdict(size_letters=[], boot_ranges=[rng("eu", None, None)]) == "ask"


@pytest.mark.parametrize("change", [
    {"item": "board_set"}, {"item": "part"}, {"item": "ski"}, {"size_letters": ["L"]}, {"mount": "est_only"},
    {"entry": "step_on"}, {"entry": "step_in"}, {"audience": "women"}, {"audience": "kids"},
    {"state": "broken"}, {"state": "incomplete"},
])
def test_each_rule_can_reject(change):
    assert verdict(**change) == "reject"


def test_unknown_facts_do_not_reject():
    assert verdict(mount="unknown", entry="unknown", audience="unknown", state="unknown") == "match"
    assert verdict(item="unknown") == "ask"


def test_reject_beats_ask():
    d = decide(facts(size_letters=[], audience="women"), PROFILE)
    assert (d.verdict, d.reasons) == ("reject", ["audience: women"])

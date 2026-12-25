import jsonschema
import pytest
from helpers import PROFILE, ad, facts

from board_alert.prefilter import why_dropped
from board_alert.profile import PROFILES, Profile


@pytest.mark.parametrize("path", sorted(PROFILES.glob("*.toml")), ids=lambda p: p.stem)
def test_every_profile_loads_and_gives_a_strict_schema(path):
    schema = Profile.load(path.stem).batch_schema()
    jsonschema.Draft202012Validator.check_schema(schema)
    item = schema["properties"]["listings"]["items"]
    assert set(item["required"]) == set(item["properties"])     # required by OpenAI strict mode


def test_rule_with_a_typo_is_reported(tmp_path):
    text = (PROFILES / "snowboard-bindings.toml").read_text(encoding="utf-8").replace('field = "mount"', 'field = "mout"')
    bad = tmp_path / "bad.toml"
    bad.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="mout"):
        Profile.load(str(bad))


def test_example_facts_follow_the_schema():
    jsonschema.validate(facts(), PROFILE.item_schema())


@pytest.mark.parametrize("title, dropped", [
    ("Wiązania Burton Custom M", False), ("Wiazania snowboardowe", False), ("Snowboard bindings Union", False),
    ("Wiązania narciarskie Tyrolia", True), ("Narty Head + wiązania", True), ("Deska snowboardowa 156 + wiązania", True),
    ("Sukienka z wiązaniem", True), ("Buty Step On", True), ("Wiązania do deski", False),
])
def test_titles(title, dropped):
    assert bool(why_dropped(ad(title), PROFILE)) is dropped


@pytest.mark.parametrize("price, dropped", [(None, True), (0, True), (500, False), (501, True)])
def test_price(price, dropped):
    assert bool(why_dropped(ad(price=price), PROFILE)) is dropped

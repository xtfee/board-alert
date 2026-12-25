"""Asks Codex about the demo listings and saves the answers: python -m demo.record"""
import json
from pathlib import Path

from board_alert.assessors.codex_cli import CodexAssessor
from board_alert.models import Listing
from board_alert.prefilter import why_dropped
from board_alert.profile import Profile

HERE = Path(__file__).parent
profile = Profile.load("snowboard-bindings")
listings = [Listing(**x) for x in json.loads((HERE / "listings.json").read_text(encoding="utf-8"))]
facts = CodexAssessor(profile).assess([x for x in listings if not why_dropped(x, profile)])
(HERE / "facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"{len(facts)} answers saved")

"""The same prompt and schema through the OpenAI Responses API, for machines without a Codex login."""
from __future__ import annotations

import os

from curl_cffi import requests

from ..models import Facts, Listing
from ..profile import Profile
from .llm import AssessorError, build_prompt, parse_answer

URL = "https://api.openai.com/v1/responses"


class OpenAIAssessor:
    name = "openai"

    def __init__(self, profile: Profile, post=requests.post):
        self.profile, self.post = profile, post

    def assess(self, listings: list[Listing]) -> dict[str, Facts]:
        key, model = os.environ.get("OPENAI_API_KEY"), self.profile.model or os.environ.get("OPENAI_MODEL")
        if not key or not model:
            raise AssessorError("OPENAI_API_KEY or the model name is not set", fatal=True)
        r = self.post(URL, timeout=120, headers={"Authorization": f"Bearer {key}"}, json={
            "model": model, "input": build_prompt(listings, self.profile), "store": False,
            "text": {"format": {"type": "json_schema", "name": "listings", "strict": True,
                                "schema": self.profile.batch_schema()}}})
        if r.status_code != 200:
            raise AssessorError(f"HTTP {r.status_code}", fatal=r.status_code in (401, 403, 429))
        text = "".join(part.get("text", "") for item in r.json().get("output", []) if item.get("type") == "message"
                       for part in item.get("content", []))
        return parse_answer(text, listings, self.profile)

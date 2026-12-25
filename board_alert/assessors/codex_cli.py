"""Codex CLI as the model: uses the ChatGPT login of the machine it runs on, no API key."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..models import Facts, Listing
from ..profile import Profile
from .llm import AssessorError, build_prompt, parse_answer

# The ads are untrusted, so Codex gets nothing to act with: no shell, no web, no plugins, a
# read-only sandbox and an empty working directory. It can only answer, in the given schema.
TOOLS_OFF = ["shell_tool", "unified_exec", "apps", "plugins", "image_generation", "browser_use",
             "browser_use_external", "computer_use", "multi_agent", "sleep_tool", "tool_suggest", "view_image"]
TIMEOUT = 240


class CodexAssessor:
    name = "codex"

    def __init__(self, profile: Profile):
        self.profile = profile
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    def assess(self, listings: list[Listing]) -> dict[str, Facts]:
        return parse_answer(self.ask(build_prompt(listings, self.profile)), listings, self.profile)

    def ask(self, prompt: str) -> str:
        exe = shutil.which("codex")
        if not exe:
            raise AssessorError("codex is not installed", fatal=True)
        with tempfile.TemporaryDirectory(prefix="board_alert-") as tmp:
            schema = Path(tmp, "schema.json")
            schema.write_text(json.dumps(self.profile.batch_schema()), encoding="utf-8")
            work = Path(tmp, "empty")
            work.mkdir()
            cmd = [exe, "exec", "-", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules",
                   "--skip-git-repo-check", "--sandbox", "read-only", "--web-search", "disabled",
                   "--effort", "low", "--cd", str(work), "--output-schema", str(schema)]
            cmd += [arg for tool in TOOLS_OFF for arg in ("--disable", tool)]
            if self.profile.model:
                cmd += ["--model", self.profile.model]
            try:
                p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=TIMEOUT)
            except subprocess.TimeoutExpired as ex:
                raise AssessorError(f"no answer within {TIMEOUT} s") from ex
        return self._read(p.stdout, p.returncode)

    def _read(self, stdout: str, returncode: int) -> str:
        answer, error = "", ""
        for line in stdout.splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("type") == "item.completed" and e["item"].get("type") == "agent_message":
                answer = e["item"]["text"]
            elif e.get("type") == "turn.completed":
                self.usage["calls"] += 1
                for k in ("input_tokens", "output_tokens"):
                    self.usage[k] += e.get("usage", {}).get(k, 0)
            elif e.get("type") in ("error", "turn.failed"):
                error = e.get("message") or (e.get("error") or {}).get("message", "")
        if answer:
            return answer
        message = error or f"no answer, exit code {returncode}"
        raise AssessorError(message, fatal=any(w in message.lower() for w in ("limit", "logged", "login", "401")))

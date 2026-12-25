"""Interchangeable ways of turning ad text into facts. The profile lists which to try, in order."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from ..models import Facts, Listing
from ..profile import Profile
from .codex_cli import CodexAssessor
from .openai_api import OpenAIAssessor
from .rules import RulesAssessor

log = logging.getLogger("board_alert")

PARALLEL = 4         # model calls at the same time
BACKENDS = {"codex": CodexAssessor, "openai": OpenAIAssessor, "rules": RulesAssessor}


def attempt(backend, batch: list[Listing]) -> dict[str, Facts]:
    """One batch; a failure is logged and leaves the batch to the next backend."""
    if getattr(backend, "gave_up", False):          # not logged in or out of quota: do not hammer it
        return {}
    try:
        return backend.assess(batch)
    except Exception as ex:
        log.warning("%s: batch of %d failed: %s", backend.name, len(batch), str(ex)[:200])
        backend.gave_up = getattr(ex, "fatal", False)
        return {}


def assess(listings: list[Listing], profile: Profile, backends: list | None = None) -> dict[str, tuple[Facts, str]]:
    """Facts for as many listings as possible: {listing id: (facts, backend name)}.

    Listings a backend fails on go to the next one. What is still missing at the end is simply
    absent, so the caller can retry it on the next run instead of losing it.
    """
    chain = backends if backends is not None else [BACKENDS[name](profile) for name in profile.backends]
    done: dict[str, tuple[Facts, str]] = {}
    for backend in chain:
        todo = [x for x in listings if x.id not in done]
        batches = [todo[i:i + profile.batch_size] for i in range(0, len(todo), profile.batch_size)]
        with ThreadPoolExecutor(PARALLEL) as pool:
            for facts in pool.map(lambda batch: attempt(backend, batch), batches):
                done.update({k: (v, backend.name) for k, v in facts.items()})
    return done

"""One run: search -> prefilter -> read -> decide -> notify -> remember."""
from __future__ import annotations

import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from .assessors import assess
from .decide import decide
from .models import Decision, Facts, Listing
from .notify import format_digest, format_one
from .prefilter import why_dropped
from .profile import Profile
from .store import Store

log = logging.getLogger("board_alert")
MAX_DETAILS = 20        # listing pages opened per run
DIGEST_FROM = 6         # this many matches at once are sent as one digest


def run(profile: Profile, store: Store, sources: list, notifier, dry: bool = False, backends: list | None = None) -> Counter:
    """dry = show the result, but remember only the extracted facts."""
    stats: Counter = Counter()
    first = store.is_first_run(profile)

    found = collect(profile, store, sources, notifier, dry, stats)
    new = [x for x in found if dry or not store.is_seen(profile, x)]
    known = [] if dry else [x for x in found if store.is_seen(profile, x)]
    dropped = [x for x in new if why_dropped(x, profile)]
    ready = complete([x for x in new if not why_dropped(x, profile)], sources, stats)

    facts = read(ready, profile, store, stats, backends)

    decisions = [(x, decide(facts[x.id], profile)) for x in ready if x.id in facts]
    wanted = {"match", "ask"} if profile.notify_unsure else {"match"}
    hits = [(x, d) for x, d in decisions if d.verdict in wanted]
    undelivered = deliver(hits, profile, notifier, digest=first or len(hits) >= DIGEST_FROM)

    # Only what was really dealt with is remembered. A listing that could not be opened, read or
    # delivered stays unknown and is tried again next time.
    if not dry:
        store.mark_seen(profile, known + dropped + [x for x, _ in decisions if x.id not in undelivered])
        store.cleanup()
    stats.update(found=len(found), new=len(new), prefiltered=len(dropped), assessed=len(decisions),
                 matches=len(hits) - len(undelivered), retry_later=len(new) - len(dropped) - len(decisions) + len(undelivered))
    log.info(", ".join(f"{k}: {v}" for k, v in stats.items()))
    return stats


def collect(profile, store, sources, notifier, dry, stats) -> list[Listing]:
    """Searches all sites at once. One broken site does not stop the others."""
    found = []
    with ThreadPoolExecutor() as pool:
        searches = [(s, pool.submit(s.search, profile.queries.get(s.name.lower(), []), profile.max_price)) for s in sources]
    for source, search in searches:
        try:
            got = search.result()
        except Exception as ex:
            log.warning("%s: %s", source.name, str(ex)[:200])
            stats["sources_failed"] += 1
            if not dry and store.source_failed(source.name):
                tell(notifier, f"⚠️ {source.name} has not answered for several runs.")
            continue
        if not dry and store.source_ok(source.name):
            tell(notifier, f"✅ {source.name} works again.")
        found += got
    return found


def complete(listings, sources, stats) -> list[Listing]:
    """Opens the pages of listings whose search result has no description."""
    by_name = {s.name: s for s in sources}
    ready, opened = [], 0
    for x in listings:
        if not x.description:
            if opened >= MAX_DETAILS:
                continue
            opened += 1
            try:
                by_name[x.source].complete(x)
            except Exception as ex:
                log.warning("%s: could not open: %s", x.id, str(ex)[:120])
                continue
        ready.append(x)
    stats["pages_opened"] = opened
    return ready


def read(listings, profile, store, stats, backends) -> dict[str, Facts]:
    facts = {x.id: f for x in listings if (f := store.cached_facts(profile, x)) is not None}
    stats["cached"] = len(facts)
    todo = [x for x in listings if x.id not in facts]
    main = profile.backends[0] if backends is None else backends[0].name
    results = assess(todo, profile, backends)
    for x in todo:
        if x.id in results:
            facts[x.id], backend = results[x.id]
            stats[f"by_{backend}"] += 1
            if backend == main:         # answers from a fallback are used but not kept
                store.save_facts(profile, x, facts[x.id])
    return facts


def deliver(hits: list[tuple[Listing, Decision]], profile, notifier, digest: bool) -> set[str]:
    """Sends the matches; returns the ids that did not go out."""
    if not hits:
        return set()
    if digest:
        ok = all([tell(notifier, part) for part in format_digest(hits, profile)])
        return set() if ok else {x.id for x, _ in hits}
    return {x.id for x, d in hits if not tell(notifier, format_one(x, d, profile))}


def tell(notifier, text: str) -> bool:
    try:
        notifier.send(text)
        return True
    except Exception as ex:
        log.error("message not sent: %s", str(ex)[:120])
        return False

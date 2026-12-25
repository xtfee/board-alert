"""Measures an assessor against labelled listings.

  python -m evals.run evals/public.json rules codex
  python -m evals.run FILE codex --split test --save out.json --model NAME

A labelled listing is {"title", "description" or "desc", "label": match|ask|reject, "why"}.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

from board_alert.assessors import BACKENDS, assess
from board_alert.decide import decide
from board_alert.models import Listing
from board_alert.prefilter import why_dropped
from board_alert.profile import Profile


def evaluate(cases: list[dict], profile: Profile, backend_name: str) -> dict:
    """Runs the prefilter, one backend (no fallback) and the decision, exactly like the pipeline."""
    backend = BACKENDS[backend_name](profile)
    listings, verdicts, facts = [], {}, {}
    for i, c in enumerate(cases):
        # The price limit is not what is being measured, so every listing gets a price within it.
        x = Listing(str(i), "eval", c["title"], min(c.get("price") or 1, profile.max_price),
                    description=c.get("description", c.get("desc", "")))
        dropped = why_dropped(x, profile)
        if dropped:
            verdicts[i] = ("reject", dropped)
        else:
            listings.append(x)
    start = time.time()
    for key, (f, _) in assess(listings, profile, [backend]).items():
        d = decide(f, profile)
        verdicts[int(key)], facts[int(key)] = (d.verdict, "; ".join(d.reasons)), f
    seconds = time.time() - start
    rows = [{"title": c["title"], "label": c["label"], "why": c.get("why", ""),
             "got": verdicts.get(i, ("missing", ""))[0], "reason": verdicts.get(i, ("", ""))[1],
             "facts": facts.get(i)} for i, c in enumerate(cases)]
    return {"backend": backend_name, "rows": rows, "assessed": len(listings), "seconds": round(seconds, 1),
            "usage": getattr(backend, "usage", None)} | score(rows)


def score(rows: list[dict]) -> dict:
    n = Counter((r["label"], r["got"]) for r in rows)
    tp = n["match", "match"]
    sent, wanted = sum(v for (_, g), v in n.items() if g == "match"), sum(v for (w, _), v in n.items() if w == "match")
    return {"cases": len(rows), "correct": sum(v for (w, g), v in n.items() if w == g), "wanted": wanted,
            "found": tp, "sent": sent, "false_alerts": sent - tp,
            "precision": round(tp / sent, 3) if sent else None, "recall": round(tp / wanted, 3) if wanted else None}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("file", type=Path)
    a.add_argument("backends", nargs="+", choices=list(BACKENDS))
    a.add_argument("--profile", default="snowboard-bindings")
    a.add_argument("--split")
    a.add_argument("--model")
    a.add_argument("--save", type=Path)
    args = a.parse_args()
    profile = Profile.load(args.profile)
    profile.model = args.model or profile.model
    cases = [c for c in json.loads(args.file.read_text(encoding="utf-8")) if not args.split or c["split"] == args.split]
    results = [evaluate(cases, profile, b) for b in args.backends]
    for r in results:
        print(f"\n== {r['backend']}: {r['correct']}/{r['cases']} correct, found {r['found']}/{r['wanted']} good listings, "
              f"{r['false_alerts']} false alerts, {r['assessed']} assessed in {r['seconds']} s, usage {r['usage']}")
        for x in r["rows"]:
            if x["label"] != x["got"]:
                print(f"   {x['label']:6} -> {x['got']:7} {x['title'][:62]:62} | {x['why']} | {x['reason']}")
    if args.save:
        args.save.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

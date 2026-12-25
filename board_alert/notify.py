"""Message formatting and delivery."""
from __future__ import annotations

import html
import re
import time

from curl_cffi import requests

from .models import Decision, Listing
from .profile import Profile

LIMIT = 3800        # Telegram cuts messages at 4096 characters


def format_one(x: Listing, d: Decision, profile: Profile) -> str:
    e = html.escape
    deal = "🔥 " if x.price <= profile.deal_price else ""
    head = f"{deal}{'⭐ ' if d.preferred else ''}{'❓ ask the seller · ' if d.verdict == 'ask' else ''}{x.source}"
    price = f"{x.price:.0f} zł" + (f" ({x.total:.0f} zł with fees)" if x.total else "")
    info = " · ".join(filter(None, [*d.reasons, x.condition, x.place]))
    return f"<b>{e(head)}</b>\n{e(x.title)}\n<b>{e(price)}</b>\n{e(info)}\n{e(x.url)}"


def format_digest(hits: list[tuple[Listing, Decision]], profile: Profile) -> list[str]:
    """Everything at once, for the first run; split so that every part fits in one message."""
    parts = [f"<b>{html.escape(profile.title)}</b>: {len(hits)} matching now. From here on, only new ones."]
    for x, d in sorted(hits, key=lambda h: (not h[1].preferred, h[0].price)):
        line = (f"\n• {'🔥 ' if x.price <= profile.deal_price else ''}{'⭐ ' if d.preferred else ''}<b>{x.price:.0f} zł</b> · "
                f"{html.escape(x.title[:80])} · {html.escape(', '.join(d.reasons))} · {html.escape(x.url)}")
        if len(parts[-1]) + len(line) > LIMIT:
            parts.append(line.strip())
        else:
            parts[-1] += line
    return parts


class Console:
    def send(self, text: str) -> None:
        print("\n" + html.unescape(re.sub(r"</?b>", "", text)))


class Telegram:
    def __init__(self, token: str, chat: str, post=requests.post, sleep=time.sleep):
        self.token, self.chat, self.post, self.sleep = token, chat, post, sleep

    def send(self, text: str) -> None:
        r = self.post(f"https://api.telegram.org/bot{self.token}/sendMessage", timeout=30,
                      json={"chat_id": self.chat, "text": text, "parse_mode": "HTML"})
        if r.status_code != 200:
            # Never put the URL or the response in the error: the token is part of the URL.
            raise RuntimeError(f"Telegram answered HTTP {r.status_code}")
        self.sleep(1.2)

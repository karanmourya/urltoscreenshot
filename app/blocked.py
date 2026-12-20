"""Spot pages where a site refused automated access.

Bot protection (Cloudflare, Akamai, DataDome, PerimeterX, ...) often answers a
headless browser with a challenge or "access denied" page instead of the real
one. The capture still succeeds, so without this check an agent would get a
screenshot of the block page and think it saw the site.

This only reports the block; it does not try to get around it.
"""
from __future__ import annotations

import re

# Phrases that block and challenge pages use. Matched case-insensitively
# against the page title and visible text.
_PHRASES = [
    "access is temporarily restricted",
    "unusual activity from your device",
    "unusual traffic from your computer",
    "verify you are human",
    "verifying you are human",
    "are you a robot",
    "checking your browser before accessing",
    "checking if the site connection is secure",
    "enable javascript and cookies to continue",
    "please enable js and disable any ad blocker",
    "attention required! | cloudflare",
    "sorry, you have been blocked",
    "pardon our interruption",
    "press & hold to confirm you are",
    "request unsuccessful. incapsula",
    "access to this page has been denied",
    "you don't have permission to access",
    "the requested url was rejected",
    "bot or not",
]
_TITLES = re.compile(r"^(just a moment\.*|access denied|attention required.*|403 forbidden|"
                     r"forbidden|request blocked|robot check|security check)$", re.I)
# Challenge widgets served in frames.
_CHALLENGE_FRAMES = ("challenges.cloudflare.com", "captcha-delivery.com", "hcaptcha.com",
                     "google.com/recaptcha", "recaptcha.net", "perimeterx.net", "px-cdn.net")

# Real pages can mention "captcha" or "verify you are human" in passing, so
# phrase matches only count on short pages, which block pages always are.
_SHORT_PAGE_CHARS = 2500


async def detect(page, response) -> str | None:
    """Return a short reason if the loaded page looks like a block page."""
    status = response.status if response is not None else None
    try:
        title = (await page.title()).strip()
        text = await page.evaluate("() => (document.body && document.body.innerText) || ''")
    except Exception:
        return None
    text = " ".join(text.split())
    low = f"{title}\n{text}".lower()
    short = len(text) <= _SHORT_PAGE_CHARS
    http = f" (HTTP {status})" if status and status >= 400 else ""

    if _TITLES.match(title) and (short or (status or 0) >= 400):
        return f'block page titled "{title}"{http}'
    phrase = next((p for p in _PHRASES if p in low), None)
    if phrase and (short or (status or 0) in (403, 429, 503)):
        return f'block page: "{phrase}"{http}'
    if short and any(any(h in f.url for h in _CHALLENGE_FRAMES) for f in page.frames):
        return f"CAPTCHA or bot challenge{http}"
    if status in (403, 429) and short:
        return f"site refused the request (HTTP {status})"
    return None


def message(reason: str) -> str:
    return (f"This site blocked automated access ({reason}). "
            "The capture shows its block page, not the real content.")

"""Page cleanup before capture: block ad/consent networks, hide what slips through.

Three layers, because no single trick covers every site:

1. Request blocking: ad networks (block_ads) and consent-manager CDNs
   (hide_banners) are aborted, so most banners and ads never load.
2. CSS: well-known banner and ad containers are hidden.
3. Heuristic (hide_banners): fixed/sticky boxes that talk about cookies or
   consent are hidden. This catches self-hosted banners the lists miss.
"""
from urllib.parse import urlsplit

# Ad servers, exchanges and the heaviest trackers. Matched on the host and
# any subdomain of it.
AD_DOMAINS = frozenset({
    "doubleclick.net", "googlesyndication.com", "googleadservices.com",
    "adservice.google.com", "googletagservices.com", "google-analytics.com",
    "amazon-adsystem.com", "adnxs.com", "criteo.com", "criteo.net",
    "taboola.com", "outbrain.com", "pubmatic.com", "rubiconproject.com",
    "openx.net", "casalemedia.com", "moatads.com", "adsrvr.org",
    "scorecardresearch.com", "quantserve.com", "advertising.com",
    "yieldmo.com", "sharethrough.com", "smartadserver.com", "media.net",
    "revcontent.com", "mgid.com", "bidswitch.net", "3lift.com", "teads.tv",
    "ads-twitter.com", "ads.linkedin.com", "an.facebook.com", "hotjar.com",
    "adform.net", "serving-sys.com", "zemanta.com", "lijit.com",
})

# Consent-management platforms (cookie banner vendors).
CONSENT_DOMAINS = frozenset({
    "cookielaw.org", "onetrust.com", "cookiebot.com", "cookiepro.com",
    "consensu.org", "trustarc.com", "truste.com", "didomi.io",
    "usercentrics.eu", "iubenda.com", "termly.io", "osano.com",
    "cookieyes.com", "cookie-script.com", "privacy-mgmt.com",
    "consentmanager.net", "cookiefirst.com", "cookiehub.net",
})

BANNER_SELECTORS = [
    "#onetrust-banner-sdk", "#onetrust-consent-sdk", "#CybotCookiebotDialog",
    "#CybotCookiebotDialogBodyUnderlay", ".cc-window", ".cc-banner",
    "#cookie-notice", "#cookie-law-info-bar", "#cookiebanner", ".cookie-banner",
    "#usercentrics-root", "#didomi-host", ".fc-consent-root",
    "#qc-cmp2-container", ".truste_box_overlay", "#truste-consent-track",
    ".osano-cm-window", "#termly-code-snippet-support",
    '[id^="sp_message_container"]', '[class*="cookie-consent"]',
    '[id*="cookie-consent"]', '[aria-label*="cookie" i][role="dialog"]',
]

AD_SELECTORS = [
    "ins.adsbygoogle", ".adsbygoogle", '[id^="google_ads_"]',
    '[id^="div-gpt-ad"]', 'iframe[src*="doubleclick.net"]',
    'iframe[id^="google_ads_iframe"]', "[data-ad-slot]", "[data-google-query-id]",
]

# Hide fixed/sticky elements whose text is about cookies or consent, then undo
# the scroll lock that consent modals usually put on <html>/<body>.
_HIDE_BANNERS_JS = r"""
() => {
  const re = /\b(cookies?|consent|gdpr|ccpa|privacy (settings|preferences|choices))\b/i;
  let hidden = 0;
  for (const el of document.querySelectorAll('body *')) {
    const pos = getComputedStyle(el).position;
    if (pos !== 'fixed' && pos !== 'sticky') continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const text = (el.innerText || '').trim();
    if (!text || text.length > 3000 || !re.test(text)) continue;
    el.style.setProperty('display', 'none', 'important');
    hidden++;
  }
  for (const node of [document.documentElement, document.body]) {
    if (!node) continue;
    node.style.setProperty('overflow', 'auto', 'important');
    // Some modals lock scrolling with position:fixed on <body>; only undo that.
    if (getComputedStyle(node).position === 'fixed') {
      node.style.setProperty('position', 'static', 'important');
    }
  }
  return hidden;
}
"""


def _host_in(host: str, domains: frozenset[str]) -> bool:
    host = host.lower().rstrip(".")
    while host:
        if host in domains:
            return True
        _, _, host = host.partition(".")
    return False


def blocked_domains(opts: dict) -> frozenset[str]:
    domains: set[str] = set()
    if opts.get("block_ads"):
        domains |= AD_DOMAINS
    if opts.get("hide_banners"):
        domains |= CONSENT_DOMAINS
    return frozenset(domains)


def is_blocked_url(url: str, domains: frozenset[str]) -> bool:
    if not domains:
        return False
    host = urlsplit(url).hostname or ""
    return _host_in(host, domains)


async def clean_page(page, opts: dict) -> None:
    """Hide banners and ad slots on an already-loaded page."""
    selectors: list[str] = []
    if opts.get("hide_banners"):
        selectors += BANNER_SELECTORS
    if opts.get("block_ads"):
        selectors += AD_SELECTORS
    if not selectors:
        return
    css = ",\n".join(selectors) + " { display: none !important; }"
    await page.add_style_tag(content=css)
    if opts.get("hide_banners"):
        await page.evaluate(_HIDE_BANNERS_JS)

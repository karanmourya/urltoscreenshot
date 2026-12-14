"""Read data out of a rendered page: metadata (and more below).

Pages are loaded through the same open_page() as screenshots, so JavaScript
runs and SPAs fill in their tags before we read them. Images, fonts and media
are blocked: nothing here is drawn, so they only cost time.
"""
from typing import Any

from playwright.async_api import Browser

from app.screenshot import open_page

EXTRACT_BLOCKED_TYPES = frozenset({"image", "media", "font"})

_METADATA_JS = r"""
() => {
  const abs = (u) => {
    if (!u) return null;
    try { return new URL(u, document.baseURI).href; } catch { return null; }
  };
  const meta = (sel) => {
    const v = document.querySelector(sel)?.getAttribute('content');
    return v ? v.trim() : null;
  };
  // og:* is meant to use property=, but plenty of sites use name=.
  const group = (prefix) => {
    const out = {};
    const sel = `meta[property^="${prefix}" i], meta[name^="${prefix}" i]`;
    for (const m of document.querySelectorAll(sel)) {
      const key = (m.getAttribute('property') || m.getAttribute('name')).slice(prefix.length);
      const val = m.getAttribute('content');
      if (key && val && !(key in out)) out[key] = val.trim();
    }
    for (const k of ['image', 'image:url', 'image:secure_url', 'url', 'video', 'audio']) {
      if (out[k]) out[k] = abs(out[k]);
    }
    return out;
  };
  const icons = [...document.querySelectorAll(
      'link[rel~="icon" i], link[rel~="apple-touch-icon" i], link[rel~="mask-icon" i]')]
    .map(l => ({
      href: abs(l.getAttribute('href')),
      rel: l.getAttribute('rel'),
      sizes: l.getAttribute('sizes'),
      type: l.getAttribute('type'),
    }))
    .filter(i => i.href && !i.href.startsWith('data:'));
  const relIcons = icons.filter(i => /(^|\s)icon(\s|$)/i.test(i.rel));
  const favicon = (relIcons.find(i => /png|svg/i.test(i.type || i.href)) || relIcons[0] || icons[0])?.href
    || abs('/favicon.ico');
  return {
    title: (document.title || '').trim() || null,
    description: meta('meta[name="description" i]'),
    canonical: abs(document.querySelector('link[rel="canonical" i]')?.getAttribute('href')),
    lang: document.documentElement.getAttribute('lang') || null,
    author: meta('meta[name="author" i]'),
    keywords: meta('meta[name="keywords" i]'),
    theme_color: meta('meta[name="theme-color" i]'),
    robots: meta('meta[name="robots" i]'),
    favicon,
    icons,
    open_graph: group('og:'),
    twitter: group('twitter:'),
  };
}
"""


def _page_info(opts: dict, page, response) -> dict[str, Any]:
    return {
        "url": opts["url"],
        "final_url": page.url,
        "status": response.status if response is not None else None,
    }


async def get_metadata(browser: Browser, opts: dict) -> dict[str, Any]:
    async with open_page(browser, opts, blocked_types=EXTRACT_BLOCKED_TYPES) as (page, response):
        data = await page.evaluate(_METADATA_JS)
        return {**_page_info(opts, page, response), **data}


# Every <a href>, resolved to absolute URLs and de-duplicated (fragments are
# ignored, so /page#a and /page#b are one link). Same-page "#..." anchors and
# javascript: links are skipped. www. is ignored when deciding internal/external.
_LINKS_JS = r"""
() => {
  const bare = (h) => h.replace(/^www\./, '');
  const here = bare(location.hostname);
  const seen = new Map();
  for (const a of document.querySelectorAll('a[href]')) {
    const raw = (a.getAttribute('href') || '').trim();
    if (!raw || raw.startsWith('#')) continue;
    let u;
    try { u = new URL(raw, document.baseURI); } catch { continue; }
    if (u.protocol === 'javascript:') continue;
    u.hash = '';
    const href = u.href;
    let type = 'other';
    if (u.protocol === 'mailto:') type = 'email';
    else if (u.protocol === 'tel:') type = 'phone';
    else if (u.protocol === 'http:' || u.protocol === 'https:') {
      type = bare(u.hostname) === here ? 'internal' : 'external';
    }
    const text = (a.innerText || a.getAttribute('aria-label') || a.getAttribute('title')
                  || a.querySelector('img[alt]')?.getAttribute('alt') || '')
                  .replace(/\s+/g, ' ').trim().slice(0, 300);
    const prev = seen.get(href);
    if (prev) {
      prev.occurrences++;
      if (!prev.text && text) prev.text = text;
      continue;
    }
    const rel = (a.getAttribute('rel') || '').toLowerCase();
    seen.set(href, {
      href, text: text || null, type,
      nofollow: /\bnofollow\b/.test(rel),
      occurrences: 1,
    });
  }
  return [...seen.values()];
}
"""

LINK_SCOPES = ("all", "internal", "external")


async def get_links(browser: Browser, opts: dict, scope: str = "all") -> dict[str, Any]:
    if scope not in LINK_SCOPES:
        raise ValueError("scope must be all|internal|external")
    async with open_page(browser, opts, blocked_types=EXTRACT_BLOCKED_TYPES) as (page, response):
        links = await page.evaluate(_LINKS_JS)
        info = _page_info(opts, page, response)
    totals: dict[str, int] = {}
    for link in links:
        totals[link["type"]] = totals.get(link["type"], 0) + 1
    if scope != "all":
        links = [l for l in links if l["type"] == scope]
    return {**info, "count": len(links), "totals": totals, "links": links}


# Pick the content root, mark hidden nodes on the live page (computed styles
# don't survive cloning), then clone and strip everything that isn't content.
_CONTENT_JS = r"""
(mainOnly) => {
  const textLen = (el) => (el.innerText || '').trim().length;
  let root = document.body;
  if (mainOnly) {
    let best = null, bestLen = 0;
    for (const el of document.querySelectorAll('article, main, [role="main"]')) {
      const n = textLen(el);
      if (n > bestLen) { best = el; bestLen = n; }
    }
    // Only trust it if it holds a real share of the page's text.
    if (best && bestLen > textLen(document.body) * 0.25) root = best;
  }
  for (const el of root.querySelectorAll('*')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') el.setAttribute('data-pf-hidden', '');
  }
  const clone = root.cloneNode(true);
  const drop = [
    '[data-pf-hidden]', 'script', 'style', 'noscript', 'template', 'svg', 'canvas',
    'iframe', 'object', 'embed', 'form', 'button', 'input', 'select', 'textarea',
    'dialog', '[hidden]', '[aria-hidden="true"]',
  ];
  if (mainOnly) {
    drop.push('nav', 'aside', 'footer', '[role="navigation"]', '[role="complementary"]',
              '[role="contentinfo"]');
    // A site header sits outside the article; an article's own <header> holds its title.
    if (root === document.body) drop.push('header', '[role="banner"]');
  }
  clone.querySelectorAll(drop.join(',')).forEach((el) => el.remove());
  const abs = (u) => { try { return new URL(u, document.baseURI).href; } catch { return null; } };
  clone.querySelectorAll('a[href]').forEach((a) => {
    const href = a.getAttribute('href');
    if (href.startsWith('#') || /^javascript:/i.test(href)) a.removeAttribute('href');
    else a.setAttribute('href', abs(href) || href);
  });
  clone.querySelectorAll('img').forEach((img) => {
    // Lazy loaders often keep the real URL in data-src.
    const src = img.getAttribute('src');
    const real = (!src || src.startsWith('data:')) ? (img.getAttribute('data-src') || src) : src;
    if (!real || real.startsWith('data:')) { img.remove(); return; }
    img.setAttribute('src', abs(real) || real);
    img.removeAttribute('srcset');
  });
  return { title: (document.title || '').trim() || null, html: clone.innerHTML };
}
"""


def html_to_markdown(html: str, images: bool = True) -> str:
    # Imported lazily so the rest of the app doesn't pay for bs4 at startup.
    import re

    from markdownify import markdownify

    strip = [] if images else ["img"]
    md = markdownify(html, heading_style="ATX", bullets="-", strip=strip)
    md = re.sub(r"[ \t]+\n", "\n", md)       # trailing spaces
    md = re.sub(r"\n{3,}", "\n\n", md)        # runs of blank lines
    return md.strip() + "\n"


async def get_markdown(browser: Browser, opts: dict, main_only: bool = True,
                       images: bool = True) -> dict[str, Any]:
    async with open_page(browser, opts, blocked_types=EXTRACT_BLOCKED_TYPES) as (page, response):
        content = await page.evaluate(_CONTENT_JS, main_only)
        info = _page_info(opts, page, response)
    markdown = html_to_markdown(content["html"], images=images)
    return {
        **info,
        "title": content["title"],
        "word_count": len(markdown.split()),
        "markdown": markdown,
    }

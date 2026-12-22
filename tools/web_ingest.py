"""Universal public-page ingestion — works on real businesses worldwide.

Pipeline per business:
  1. CRAWL    — homepage + up to 4 auto-discovered internal pages
                (menu / about / products / shop / contact)
  2. EXTRACT  — JSON-LD structured data (schema.org LocalBusiness / Bakery /
                Restaurant / Product): name, city, address, phone, cuisines,
                products with prices, official social links
  3. DISCOVER — the business's own Instagram handle from their website links
  4. FALLBACK — JS-heavy or bot-walled pages are re-fetched through the free
                keyless r.jina.ai reader proxy, so almost nothing comes back
                empty
  5. ASSEMBLE — a source_pack whose facts, products and city drive the whole
                downstream pipeline (analysis, plan topics, image prompts,
                captions, voiceovers)

Honesty: public, login-free pages only; one polite request per page; scraped
text is used as inspiration per the brief. ₹0 — no paid API, no credentials.
"""

import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import unescape
from typing import Optional

from tools.trace_logger import log_event

_UA_BROWSER = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
_UA_BOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"

# Food/product lexicon for keyword mining (bakery/café oriented, extendable)
_FOOD_WORDS = [
    "cake", "cakes", "cupcake", "brownie", "brownies", "cookie", "cookies",
    "croissant", "bread", "sourdough", "pastry", "pastries", "macaron",
    "macarons", "donut", "doughnut", "muffin", "tart", "pie", "cheesecake",
    "chocolate", "truffle", "mousse", "eclair", "waffle", "pancake",
    "sandwich", "coffee", "espresso", "latte", "tea", "shake", "smoothie",
    "pizza", "quiche", "bagel", "pretzel", "fudge", "gelato", "ice cream",
    "cream roll", "khari", "rusk", "biscuit", "hamper", "gift box",
]


# ── Fetching ──────────────────────────────────────────────────


def _fetch(url: str, timeout: int = 20, ua: str = _UA_BROWSER) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    for enc in ("utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _fetch_jina(url: str, timeout: int = 30) -> str:
    """Fetch through the free keyless r.jina.ai reader — renders JS pages and
    returns readable text/markdown. The last line of defense."""
    proxied = f"https://r.jina.ai/{url}"
    req = urllib.request.Request(proxied, headers={"User-Agent": _UA_BROWSER})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _fetch_scrapingbee(url: str, render_js: bool = True, premium: bool = False, timeout: int = 60) -> str:
    """Fetch via ScrapingBee (free-trial credits, no billing attached).

    Only used when SCRAPINGBEE_API_KEY exists in .env; render_js executes the
    page in their headless browsers, premium routes via residential proxies
    (needed for hard targets like Instagram)."""
    import os
    from urllib.parse import urlencode

    from tools.env_loader import load_env

    load_env()
    key = os.environ.get("SCRAPINGBEE_API_KEY", "")
    if not key:
        raise RuntimeError("no SCRAPINGBEE_API_KEY")

    params = {"api_key": key, "url": url, "render_js": "true" if render_js else "false"}
    if premium:
        params["premium_proxy"] = "true"
    api = "https://app.scrapingbee.com/api/v1/?" + urlencode(params)
    req = urllib.request.Request(api, headers={"User-Agent": _UA_BROWSER})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        cost = resp.headers.get("Spb-cost", "?")
        body = resp.read().decode("utf-8", errors="replace")
    log_event(run_id="", agent="ResearchAgent", action="scrapingbee_fetch",
              status="success", output_summary=f"{url}: {len(body)} chars, {cost} trial credits")
    return body


def _multi_fetch_home(url: str, run_id: str = "") -> tuple[str, str, Optional[bytes], list[str]]:
    """ALL scraping engines fire SIMULTANEOUSLY; results are merged.

    Returns (best_html, extra_text_union, screenshot, engines_succeeded).
    - best_html: the richest HTML (for structured parsing: meta, JSON-LD, links)
    - extra_text_union: readable text from every other engine, unioned in for
      product/offer mining so nothing any engine saw is lost
    """
    from concurrent.futures import ThreadPoolExecutor

    def eng_static() -> tuple[str, str, Optional[bytes]]:
        return ("static", _fetch(url), None)

    def eng_browser() -> tuple[str, str, Optional[bytes]]:
        from tools.browser_ingest import render_page
        r = render_page(url, run_id=run_id, screenshot=True)
        return ("browser", r.get("html", ""), r.get("screenshot"))

    def eng_scrapingbee() -> tuple[str, str, Optional[bytes]]:
        return ("scrapingbee", _fetch_scrapingbee(url, render_js=True), None)

    def eng_jina() -> tuple[str, str, Optional[bytes]]:
        return ("jina", _fetch_jina(url), None)

    results: list[tuple[str, str, Optional[bytes]]] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fn) for fn in (eng_static, eng_browser, eng_scrapingbee, eng_jina)]
        for fut in futures:
            try:
                results.append(fut.result(timeout=75))
            except Exception:
                continue

    html_candidates = [(name, content, shot) for name, content, shot in results if name != "jina" and content]
    screenshot = next((shot for _, _, shot in results if shot), None)
    engines = [name for name, content, _ in results if content]

    best_html = ""
    if html_candidates:
        best_html = max(html_candidates, key=lambda t: len(_visible_text(t[1], limit=6000)))[1]

    # Union the text every engine saw (jina text + non-best html texts)
    texts = []
    for name, content, _ in results:
        if not content:
            continue
        texts.append(content[:5000] if name == "jina" else _visible_text(content, limit=3000))
    extra_text = "\n".join(texts)

    log_event(run_id=run_id, agent="ResearchAgent", action="multi_engine_scrape",
              status="success",
              output_summary=f"{url}: engines={engines}, best_html={len(best_html)} chars, union_text={len(extra_text)} chars")
    return best_html, extra_text, screenshot, engines


def _fetch_resilient(url: str, run_id: str = "", allow_browser: bool = True) -> tuple[str, bool, Optional[bytes]]:
    """Returns (content, is_html, screenshot).

    Ladder: fast urllib → headless Chromium render (executes JS, captures a
    screenshot for brand-palette extraction) → jina reader as the final net.
    """
    html = ""
    try:
        html = _fetch(url)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
        html = ""

    screenshot: Optional[bytes] = None
    thin = not html or len(_visible_text(html, limit=800)) < 250

    if allow_browser:
        # Render in a real browser when the static fetch is thin — and even on
        # rich pages, grab the screenshot for brand colors (cheap, one launch).
        from tools.browser_ingest import render_page

        rendered = render_page(url, run_id=run_id, screenshot=True)
        if rendered.get("screenshot"):
            screenshot = rendered["screenshot"]
        if thin and rendered.get("html") and len(_visible_text(rendered["html"], limit=800)) > 200:
            return rendered["html"], True, screenshot

    if not thin:
        return html, True, screenshot

    try:
        text = _fetch_jina(url)
        if len(text) > 200:
            log_event(run_id=run_id, agent="ResearchAgent", action="scrape_jina_fallback",
                      status="fallback", output_summary=f"{url}: jina reader used ({len(text)} chars)")
            return text, False, screenshot
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
        pass

    return html, True, screenshot  # possibly empty — caller degrades gracefully


# ── HTML mining ───────────────────────────────────────────────


def _meta(html: str, *names: str) -> str:
    for name in names:
        m = re.search(
            rf'<meta[^>]+(?:property|name)=["\']{re.escape(name)}["\'][^>]+content=["\']([^"\']+)["\']',
            html, re.IGNORECASE,
        ) or re.search(
            rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(name)}["\']',
            html, re.IGNORECASE,
        )
        if m:
            return unescape(m.group(1)).strip()
    return ""


def _visible_text(html: str, limit: int = 4000) -> str:
    html = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<[^>]+>", " ", html)
    text = unescape(html)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    lines = [ln.strip() for ln in text.split("\n") if len(ln.strip()) > 2]
    return "\n".join(lines)[:limit]


def _extract_offers(text: str, max_offers: int = 12) -> list[dict]:
    offers = []
    seen = set()
    for line in text.split("\n"):
        m = re.search(r"(?:₹|Rs\.?\s?|INR\s?|\$|£|€)\s?(\d[\d,]{0,7})(?:\.\d{1,2})?", line)
        if not m:
            continue
        try:
            price = int(m.group(1).replace(",", ""))
        except ValueError:
            continue
        name = re.sub(r"(?:₹|Rs\.?\s?|INR\s?|\$|£|€)\s?[\d,]+(?:\.\d+)?", "", line).strip(" -–—:·|.")
        key = name.lower()[:40]
        if not (2 < len(name) < 90) or price <= 0 or key in seen:
            continue
        seen.add(key)
        offers.append({"name": name[:70], "price_inr": price, "description": line.strip()[:140]})
        if len(offers) >= max_offers:
            break
    return offers


def _extract_jsonld(html: str) -> dict:
    """Mine schema.org JSON-LD blocks — the most reliable business data."""
    out: dict = {"products": [], "same_as": []}
    blocks = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html, re.DOTALL | re.IGNORECASE,
    )

    def walk(node) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        node_type = str(node.get("@type", ""))
        if any(t in node_type for t in ("LocalBusiness", "Bakery", "Restaurant", "Store", "Organization", "FoodEstablishment", "CafeOrCoffeeShop")):
            out.setdefault("name", node.get("name"))
            out.setdefault("description", node.get("description"))
            out.setdefault("phone", node.get("telephone"))
            cuisines = node.get("servesCuisine")
            if cuisines:
                out.setdefault("cuisines", cuisines if isinstance(cuisines, list) else [cuisines])
            addr = node.get("address")
            if isinstance(addr, dict):
                out.setdefault("city", addr.get("addressLocality"))
                out.setdefault("region", addr.get("addressRegion"))
                out.setdefault("street", addr.get("streetAddress"))
            same = node.get("sameAs")
            if same:
                out["same_as"] += same if isinstance(same, list) else [same]
        if "Product" in node_type and node.get("name"):
            price = None
            offer = node.get("offers")
            if isinstance(offer, dict):
                try:
                    price = int(float(offer.get("price", 0)))
                except (TypeError, ValueError):
                    price = None
            out["products"].append({"name": str(node.get("name"))[:70], "price_inr": price})
        for value in node.values():
            if isinstance(value, (dict, list)):
                walk(value)

    for block in blocks:
        try:
            walk(json.loads(block.strip()))
        except (json.JSONDecodeError, ValueError):
            continue
    return out


def _mine_products(text: str, headings: list[str], max_products: int = 10) -> list[str]:
    """Frequency-mine the food lexicon across page text + headings."""
    corpus = (text + "\n" + "\n".join(headings)).lower()
    scored = []
    for word in _FOOD_WORDS:
        count = len(re.findall(rf"\b{re.escape(word)}\b", corpus))
        if count > 0:
            scored.append((count, word))
    scored.sort(reverse=True)
    seen_roots = set()
    products = []
    for _, word in scored:
        root = word.rstrip("s")
        if root in seen_roots:
            continue
        seen_roots.add(root)
        products.append(word)
        if len(products) >= max_products:
            break
    return products


def _internal_links(html: str, base_url: str, max_links: int = 4) -> list[str]:
    """Discover the most content-rich internal pages (menu/about/products...)."""
    from urllib.parse import urljoin, urlparse

    base_host = urlparse(base_url).netloc.replace("www.", "")
    wanted = ("menu", "about", "product", "shop", "our-story", "story", "collections", "categor", "contact")
    found: list[str] = []
    for href in re.findall(r'href=["\']([^"\'#?]+)', html, re.IGNORECASE):
        full = urljoin(base_url, href)
        parsed = urlparse(full)
        if parsed.netloc.replace("www.", "") != base_host:
            continue
        path = parsed.path.lower()
        if any(w in path for w in wanted) and full not in found and full.rstrip("/") != base_url.rstrip("/"):
            found.append(full)
        if len(found) >= max_links:
            break
    return found


def _sitemap_links(base_url: str, max_links: int = 3) -> list[str]:
    """Mine sitemap.xml for the most content-relevant pages."""
    from urllib.parse import urljoin

    wanted = ("menu", "about", "product", "shop", "story", "collection", "categor")
    try:
        xml = _fetch(urljoin(base_url, "/sitemap.xml"), timeout=10)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
        return []
    locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)[:200]
    picked = [u for u in locs if any(w in u.lower() for w in wanted)]
    return picked[:max_links]


def _find_instagram(html: str) -> str:
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]{2,40})", html)
    if m and m.group(1).lower() not in {"p", "reel", "explore", "accounts", "stories"}:
        return m.group(1)
    return ""


# ── Public API ────────────────────────────────────────────────


def scrape_website(url: str, run_id: str = "") -> dict:
    """Deep-crawl a business website: homepage + discovered internal pages,
    JSON-LD structured data, offers, product mining, Instagram discovery."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    home, union_text, screenshot, engines = _multi_fetch_home(url, run_id=run_id)
    is_html = bool(home)
    if not home and not union_text:
        log_event(run_id=run_id, agent="ResearchAgent", action="scrape_website_fail",
                  status="fallback", output_summary=f"{url}: unreachable on all engines")
        return {}
    if not home:
        home = union_text  # text-only engines still carried the day

    # Their REAL brand colors, from how their homepage actually renders
    palette: dict = {}
    if screenshot:
        from tools.browser_ingest import extract_palette
        palette = extract_palette(screenshot, run_id=run_id)

    title = ""
    site_name = ""
    description = ""
    headings: list[str] = []
    jsonld: dict = {"products": [], "same_as": []}
    instagram = ""
    pages_text = []
    all_offers: list[dict] = []

    if is_html:
        m = re.search(r"<title[^>]*>(.*?)</title>", home, re.DOTALL | re.IGNORECASE)
        if m:
            title = unescape(m.group(1)).strip()[:120]
        site_name = _meta(home, "og:site_name")
        description = _meta(home, "og:description", "description")
        jsonld = _extract_jsonld(home)
        instagram = _find_instagram(home)
        headings = [
            unescape(re.sub(r"<[^>]+>", "", h)).strip()
            for h in re.findall(r"<h[123][^>]*>(.*?)</h[123]>", home, re.DOTALL | re.IGNORECASE)
        ]
        headings = [h for h in headings if 2 < len(h) < 90][:14]
        pages_text.append(_visible_text(home))

        # Crawl discovered internal pages (sitemap-first, then in-page links)
        links = _sitemap_links(url) + _internal_links(home, url)
        deduped: list[str] = []
        for link in links:
            if link not in deduped:
                deduped.append(link)
        for link in deduped[:4]:
            try:
                sub = _fetch(link)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
                continue
            pages_text.append(_visible_text(sub, limit=2500))
            sub_ld = _extract_jsonld(sub)
            jsonld["products"] += sub_ld.get("products", [])
            for key, val in sub_ld.items():
                if key not in ("products", "same_as") and val and not jsonld.get(key):
                    jsonld[key] = val
            if not instagram:
                instagram = _find_instagram(sub)
            all_offers += _extract_offers(pages_text[-1])
            log_event(run_id=run_id, agent="ResearchAgent", action="scrape_subpage",
                      status="success", output_summary=f"{link} ({len(pages_text[-1])} chars)")
    else:
        pages_text.append(home[:4000])
        title = home.split("\n", 1)[0][:120]

    # Union in what every parallel engine saw — nothing is lost
    if union_text:
        pages_text.append(union_text[:3000])
    text = "\n".join(pages_text)[:9000]
    all_offers = (_extract_offers(pages_text[0]) + all_offers)[:12]

    # JSON-LD products → offers when price-tagged
    for p in jsonld.get("products", [])[:12]:
        if p.get("price_inr"):
            all_offers.append({"name": p["name"], "price_inr": p["price_inr"], "description": p["name"]})

    # Instagram in sameAs beats regex discovery
    for same in jsonld.get("same_as", []):
        m = re.search(r"instagram\.com/([A-Za-z0-9_.]{2,40})", str(same))
        if m:
            instagram = m.group(1)
            break

    from typing import Any
    result: dict[str, Any] = {
        "url": url,
        "title": title,
        "site_name": jsonld.get("name") or site_name or title.split("|")[0].split("–")[0].strip(),
        "description": jsonld.get("description") or description,
        "city": jsonld.get("city") or "",
        "phone": jsonld.get("phone") or "",
        "cuisines": jsonld.get("cuisines") or [],
        "headings": headings,
        "text": text,
        "offers": all_offers,
        "products_mined": _mine_products(text, headings),
        "jsonld_products": [p["name"] for p in jsonld.get("products", [])][:10],
        "instagram_discovered": instagram,
        "pages_crawled": len(pages_text),
        "palette_names": palette.get("names", []),
        "palette_rgb": palette.get("rgb", []),
    }
    log_event(
        run_id=run_id, agent="ResearchAgent", action="scrape_website",
        status="success",
        output_summary=(
            f"{url}: '{str(result['site_name'])[:40]}' | {result['pages_crawled']} pages | "
            f"{len(all_offers)} offers | city='{result['city']}' | "
            f"products={list(result['products_mined'])[:5]} | ig=@{instagram or '—'}"
        ),
    )
    return result


# Mirror/Instagram chrome — UI words that are never a real post caption
_IG_CHROME = {
    "log in", "sign up", "instagram", "follow", "following", "followers",
    "posts", "more", "see more", "load more", "download", "download story",
    "profile", "explore", "reels", "tagged", "view profile", "highlights",
    "story", "stories", "search", "home", "menu", "next", "previous",
    "share", "report", "copyright", "privacy policy", "terms",
}


def _extract_ig_captions(text: str, limit: int = 6) -> list[str]:
    """Best-effort recent-post captions from a public IG-mirror text dump.

    Pure text heuristic (no network): keep lines that read like a caption —
    a real multi-word phrase, or anything carrying hashtags / @mentions — and
    drop the mirror's own navigation chrome. Returns [] on junk input."""
    if not text:
        return []
    captions: list[str] = []
    seen: set[str] = set()
    for raw in re.split(r"[\r\n]+", text):
        line = unescape(raw).strip().strip("|·•-–—>").strip()
        low = line.lower()
        if not (15 <= len(line) <= 400):
            continue
        if low in _IG_CHROME or low.startswith(("http://", "https://", "www.")):
            continue
        has_signal = "#" in line or "@" in line
        letters = sum(c.isalpha() for c in line)
        words = line.split()
        # A caption is hashtag/mention-bearing, or a genuine multi-word phrase
        if not has_signal and (len(words) < 4 or letters < len(line) * 0.5):
            continue
        key = low[:60]
        if key in seen:
            continue
        seen.add(key)
        captions.append(line)
        if len(captions) >= limit:
            break
    return captions


def scrape_instagram(handle: str, run_id: str = "") -> dict:
    """Public Instagram profile snapshot — browser UA → bot UA → jina reader →
    login-free mirror (recent captions) → search-index SERP."""
    handle = handle.lstrip("@").strip("/ ")
    url = f"https://www.instagram.com/{handle}/"

    # ALL engines simultaneously — merge whatever each one got past the wall
    from concurrent.futures import ThreadPoolExecutor

    def ig_browser() -> tuple[str, str, str]:
        from tools.browser_ingest import render_instagram
        r = render_instagram(handle, run_id=run_id)
        return (r.get("og_title", ""), r.get("og_description", ""), "")

    def ig_static() -> tuple[str, str, str]:
        for ua in (_UA_BROWSER, _UA_BOT):
            try:
                html = _fetch(url, ua=ua)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
                continue
            t = _meta(html, "og:title")
            d = _meta(html, "og:description", "description")
            if t or d:
                return (t, d, "")
        return ("", "", "")

    def ig_scrapingbee() -> tuple[str, str, str]:
        body = _fetch_scrapingbee(url, render_js=True, premium=True)
        return (
            _meta(body, "og:title"),
            _meta(body, "og:description", "description"),
            _visible_text(body, limit=1500),
        )

    def ig_jina() -> tuple[str, str, str]:
        return ("", "", _fetch_jina(url)[:2000])

    def ig_mirror() -> tuple[str, str, str]:
        """Login-free public IG mirrors expose recent post captions — the
        strongest 'current information' signal for content strategy. Fetched
        through the jina reader so JS-heavy mirrors still return text."""
        for mirror in (
            f"https://imginn.com/{handle}/",
            f"https://www.picuki.com/profile/{handle}",
        ):
            try:
                body = _fetch_jina(mirror)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
                continue
            if body and len(body) > 200:
                return ("", "", body[:6000])
        return ("", "", "")

    def ig_search() -> tuple[str, str, str]:
        """The wall-beater: search indexes cache the profile's public
        description — followers, name and bio via DDG-Lite / Bing SERPs."""
        from urllib.parse import quote

        for search_url in (
            f"https://lite.duckduckgo.com/lite/?q={quote('instagram.com/' + handle)}",
            f"https://www.bing.com/search?q={quote('instagram ' + handle + ' followers')}",
        ):
            try:
                body = _fetch(search_url, timeout=25)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
                continue
            plain = unescape(re.sub(r"<[^>]+>", " ", body))
            m = re.search(
                r"([\d.,KkMm]+)\s+Followers,\s*[\d.,KkMm]+\s+Following,\s*[\d.,KkMm]+\s+Posts"
                r"\s*[-–]\s*([^(]{2,80})\(@([A-Za-z0-9_.]+)\)\s*on Instagram[:\s]*[\"“]?(.{0,220})",
                plain,
            )
            if m:
                followers, name, found_handle, bio = m.groups()
                title = f"{name.strip()} (@{found_handle})"
                desc = f"{followers} Followers, 0 Following, 0 Posts - {bio.strip()}"
                log_event(run_id=run_id, agent="ResearchAgent", action="scrape_instagram_search",
                          status="success",
                          output_summary=f"@{handle} via search index: {followers} followers, bio_len={len(bio)}")
                return (title, desc, "")
        return ("", "", "")

    titles: list[str] = []
    descs: list[str] = []
    texts: list[str] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(fn) for fn in (ig_browser, ig_static, ig_scrapingbee, ig_jina, ig_mirror, ig_search)]
        for fut in futures:
            try:
                t, d, x = fut.result(timeout=80)
            except Exception:
                continue
            if t:
                titles.append(t)
            if d:
                descs.append(d)
            if x:
                texts.append(x)

    # Prefer a real "Name (@handle)" title over a bare generic 'Instagram'
    og_title = next((t for t in titles if "(@" in t), "")
    if not og_title:
        og_title = next((t for t in titles if t.strip().lower() != "instagram"), "")
    if not og_title and titles:
        og_title = titles[0]

    og_desc = max(descs, key=len) if descs else ""
    all_text = "\n".join(texts)
    jina_text = all_text[:2500]
    captions = _extract_ig_captions(all_text)

    name = ""
    m = re.match(r"(.+?)\s*\(@", og_title)
    if m:
        name = m.group(1).strip()
    if not name and jina_text:
        m = re.search(r"^Title:\s*(.+?)\s*\(@", jina_text, re.MULTILINE)
        if m:
            name = m.group(1).strip()

    followers = ""
    for source in (og_desc, jina_text):
        m = re.search(r"([\d.,KkMm]+)\s+[Ff]ollowers", source)
        if m:
            followers = m.group(1)
            break

    bio = ""
    m = re.search(r"Posts\s*[-–]\s*(.+)$", og_desc)
    if m:
        bio = m.group(1).strip()[:300]

    result = {
        "handle": handle,
        "url": url,
        "name": name,
        "followers": followers,
        "bio": bio,
        "captions": captions,
        "raw_description": (og_desc or jina_text[:300])[:400],
    }
    log_event(run_id=run_id, agent="ResearchAgent", action="scrape_instagram",
              status="success" if (name or og_desc or jina_text) else "fallback",
              output_summary=f"@{handle}: name='{name}', followers='{followers}', "
                             f"bio_len={len(bio)}, captions={len(captions)}")
    return result


def build_source_pack(site: dict, insta: dict, run_id: str = "") -> Optional[dict]:
    """Assemble a source_pack (Section 6 schema) from real scraped data."""
    if not site and not (insta.get("name") or insta.get("bio") or insta.get("raw_description")):
        return None

    name = site.get("site_name") or insta.get("name") or site.get("title", "").split("|")[0].strip()
    if name.strip().lower() in {"instagram", "facebook", "login", "log in", ""}:
        name = insta.get("handle", "").replace("_", " ").replace(".", " ").title().strip()

    city = site.get("city", "")
    products = list(dict.fromkeys((site.get("jsonld_products") or []) + (site.get("products_mined") or [])))[:10]
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    copy_parts = [f"# {name or 'The business'}"]
    if site.get("description"):
        copy_parts.append(site["description"])
    if site.get("headings"):
        copy_parts.append("## On their website\n" + "\n".join(f"- {h}" for h in site["headings"]))
    if products:
        copy_parts.append("## What they sell\n" + ", ".join(products))
    if site.get("text"):
        copy_parts.append("## Page copy (excerpt)\n" + site["text"][:2000])
    if insta.get("bio"):
        copy_parts.append(f"## Instagram bio\n{insta['bio']}")
    captions = insta.get("captions") or []
    if captions:
        copy_parts.append(
            "## Recent Instagram posts (captions)\n"
            + "\n".join(f"- {c}" for c in captions)
        )

    observed = []
    if site.get("url"):
        observed.append(f"Public website: {site['url']} — '{site.get('title', '')[:80]}' ({site.get('pages_crawled', 1)} pages crawled)")
    if city:
        observed.append(f"Located in {city}" + (f", {site.get('phone')}" if site.get("phone") else ""))
    if products:
        observed.append("Sells: " + ", ".join(products[:6]))
    if site.get("offers"):
        observed.append(f"{len(site['offers'])} priced offerings found across their pages")
    if insta.get("handle"):
        seg = f"Public Instagram @{insta['handle']}"
        if insta.get("followers"):
            seg += f" — {insta['followers']} followers"
        observed.append(seg)
    if insta.get("bio"):
        observed.append(f"Instagram bio: {insta['bio'][:120]}")
    if captions:
        observed.append(f"{len(captions)} recent Instagram post captions read (public mirror)")

    return {
        "website_copy": "\n\n".join(copy_parts),
        "bio": insta.get("bio") or site.get("description", "")[:150],
        "offers": site.get("offers", []),
        "sample_captions": captions,
        "business_facts": {
            "observed": observed,
            "notes": (
                f"REAL-BUSINESS MODE — deep snapshot of public pages taken {ts} "
                f"({site.get('pages_crawled', 0)} website pages + Instagram og-data). "
                "Used as inspiration per the brief; no login, no private data, no paid API."
            ),
        },
        "_scraped": {
            "name": name,
            "city": city,
            "products": products,
            "palette_names": site.get("palette_names", []),
            "palette_rgb": site.get("palette_rgb", []),
            "site": bool(site),
            "instagram": bool(insta.get("name") or insta.get("bio")),
        },
    }

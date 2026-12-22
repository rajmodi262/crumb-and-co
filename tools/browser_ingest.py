"""Headless-browser ingestion tier — Playwright Chromium (already a project
dependency, used by the UI tests; no new installs, still ₹0).

Renders JavaScript-heavy pages exactly as a human browser would, and captures
a homepage screenshot from which the business's REAL brand colors are
extracted — so generated posts don't just say the brand's name, they carry
its palette.

Every function degrades gracefully: any failure returns an empty result and
the caller falls back to the lighter tiers.
"""

import colorsys
import io
from typing import Any, Optional

from tools.trace_logger import log_event

_NAV_TIMEOUT_MS = 25000


def render_page(url: str, run_id: str = "", screenshot: bool = True) -> dict:
    """Render a page in headless Chromium. Returns {html, screenshot} (either
    may be empty). Safe to call from the pipeline's worker thread."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {}

    html = ""
    shot: Optional[bytes] = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto(url, wait_until="domcontentloaded", timeout=_NAV_TIMEOUT_MS)
            page.wait_for_timeout(2500)  # let lazy content settle
            html = page.content()
            if screenshot:
                try:
                    shot = page.screenshot(type="png")
                except Exception:
                    shot = None
            browser.close()
        log_event(run_id=run_id, agent="ResearchAgent", action="browser_render",
                  status="success",
                  output_summary=f"{url}: rendered {len(html)} chars"
                  + (", screenshot captured" if shot else ""))
    except Exception as e:
        log_event(run_id=run_id, agent="ResearchAgent", action="browser_render_fail",
                  status="fallback", output_summary=f"{url}: {str(e)[:160]}")
        return {}
    return {"html": html, "screenshot": shot}


def render_instagram(handle: str, run_id: str = "") -> dict:
    """Render a public Instagram profile in a real browser — better odds than
    plain HTTP against the login wall. Extracts og-metas and any embedded
    profile JSON."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {}

    handle = handle.lstrip("@").strip("/ ")
    url = f"https://www.instagram.com/{handle}/"
    out: dict[str, Any] = {}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 480, "height": 900})
            page.goto(url, wait_until="domcontentloaded", timeout=_NAV_TIMEOUT_MS)
            page.wait_for_timeout(3000)
            metas = page.evaluate(
                """() => ({
                    title: document.querySelector('meta[property="og:title"]')?.content || '',
                    desc: document.querySelector('meta[property="og:description"]')?.content
                          || document.querySelector('meta[name="description"]')?.content || '',
                })"""
            )
            out["og_title"] = metas.get("title", "")
            out["og_description"] = metas.get("desc", "")
            browser.close()
        log_event(run_id=run_id, agent="ResearchAgent", action="browser_instagram",
                  status="success" if out.get("og_description") else "fallback",
                  output_summary=f"@{handle}: og_desc_len={len(out.get('og_description', ''))}")
    except Exception as e:
        log_event(run_id=run_id, agent="ResearchAgent", action="browser_instagram_fail",
                  status="fallback", output_summary=f"@{handle}: {str(e)[:160]}")
        return {}
    return out


# ── Brand palette extraction ─────────────────────────────────

_COLOR_NAMES = [
    (0.00, "warm red"), (0.04, "tomato red"), (0.08, "burnt orange"),
    (0.11, "golden orange"), (0.14, "amber gold"), (0.17, "golden yellow"),
    (0.22, "warm yellow"), (0.30, "fresh green"), (0.42, "emerald green"),
    (0.50, "teal"), (0.55, "sky blue"), (0.62, "royal blue"),
    (0.72, "violet"), (0.80, "purple"), (0.88, "magenta pink"),
    (0.95, "rose pink"), (1.01, "warm red"),
]


def _hue_name(r: int, g: int, b: int) -> str:
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if v < 0.18:
        return "deep charcoal"
    if s < 0.12:
        return "cream white" if v > 0.8 else "soft grey"
    if s < 0.35 and v < 0.55:
        return "chocolate brown"
    for threshold, name in _COLOR_NAMES:
        if h <= threshold:
            return name
    return "warm neutral"


def extract_palette(png_bytes: bytes, run_id: str = "") -> dict:
    """Dominant saturated brand colors from a homepage screenshot."""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(png_bytes)).convert("RGB").resize((96, 72))
        counts: dict[tuple[int, int, int], int] = {}
        for r, g, b in list(img.getdata()):
            h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            # skip page chrome: near-white, near-black, greys
            if v > 0.94 or v < 0.10 or s < 0.18:
                continue
            key = (r // 24 * 24, g // 24 * 24, b // 24 * 24)  # quantize
            counts[key] = counts.get(key, 0) + 1
        if not counts:
            return {}
        ranked = sorted(counts.items(), key=lambda kv: -kv[1])
        primary = ranked[0][0]
        names: list[str] = []
        for (r, g, b), _ in ranked[:6]:
            name = _hue_name(r, g, b)
            if name not in names:
                names.append(name)
            if len(names) >= 2:
                break
        result = {"rgb": list(primary), "names": names}
        log_event(run_id=run_id, agent="ResearchAgent", action="brand_palette",
                  status="success",
                  output_summary=f"primary rgb={primary}, palette={names}")
        return result
    except Exception:
        return {}

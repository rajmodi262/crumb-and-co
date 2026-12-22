"""Run-scoped brand context — which business this run is generating for.

Default is the synthetic Crumb & Co. profile. When a run ingests a REAL
business (public website / Instagram handle), the orchestrator overrides this
context and every downstream consumer — offline caption templates, the image
brand overlay, video voiceovers — speaks as that business instead.
"""

import threading

_LOCK = threading.Lock()

_DEFAULT: dict = {
    "name": "Crumb & Co.",
    "city": "Pune",
    "tagline": "Eggless Artisan Bakery",
    "products": [],
    "palette_names": [],
    "palette_rgb": [],
}

_context = dict(_DEFAULT)


def set_brand(
    name: str = "",
    city: str = "",
    tagline: str = "",
    products: list | None = None,
    palette_names: list | None = None,
    palette_rgb: list | None = None,
) -> None:
    """Override the active brand (empty fields keep their current value)."""
    with _LOCK:
        if name:
            _context["name"] = name
        if city:
            _context["city"] = city
        if tagline:
            _context["tagline"] = tagline
        if products:
            _context["products"] = list(products)
        if palette_names:
            _context["palette_names"] = list(palette_names)
        if palette_rgb:
            _context["palette_rgb"] = list(palette_rgb)


def is_real_business() -> bool:
    """True when a scraped real business has replaced the synthetic default."""
    with _LOCK:
        return _context["name"] != _DEFAULT["name"]


def reset_brand() -> None:
    """Restore the synthetic default brand."""
    with _LOCK:
        _context.clear()
        _context.update(_DEFAULT)


def get_brand() -> dict:
    with _LOCK:
        return dict(_context)


def localize(text: str) -> str:
    """Rewrite default-brand mentions in template text for the active brand.

    For real businesses this ALSO strips Crumb-specific product claims
    (e.g. "100% eggless") that would be unsupported claims about a brand we
    only know from public pages — a hard rule in the brief's QA step.
    """
    brand = get_brand()
    if brand["name"] == _DEFAULT["name"] and brand["city"] == _DEFAULT["city"]:
        return text
    out = text.replace("Crumb & Co.", brand["name"]).replace("Crumb and Co.", brand["name"])
    if brand["city"] != _DEFAULT["city"]:
        out = out.replace("Pune", brand["city"])

    # Unsupported-claim scrub (ordered, most specific first)
    for old, new in [
        ("100% eggless desserts that taste like pure celebration", "desserts that taste like pure celebration"),
        ("One hundred percent eggless. No compromise on taste.", "No compromise on taste."),
        ("100% Eggless • Baked Fresh Same-Day", "Baked Fresh • Made with Care"),
        ("— no eggs, no compromise on taste", "— crafted with no compromise on taste"),
        ("no eggs, no compromise on taste", "no compromise on taste"),
        ("100% eggless, always", "made with care, always"),
        ("100% eggless", "made with care"),
        ("Why eggless?", "Why us?"),
        ("eggless", "fresh-baked"),
        ("Eggless", "Fresh-baked"),
    ]:
        out = out.replace(old, new)
    return out

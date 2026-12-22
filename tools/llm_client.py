"""LLM client with Gemini primary, Ollama fallback, and offline template mode.

Primary: Gemini API (google-generativeai SDK, free tier, no billing account)
Fallback: Ollama local (llama3.2:3b / gemma2:2b, CPU-only)
Offline: Template-based deterministic responses (zero network)

Every call logs: token count, model used, cost (always 0).
"""

import json
import os
import time
from pathlib import Path

from tools.cost_tracker import BudgetExceeded, check_budget, record
from tools.trace_logger import log_event

# Lazy imports for optional dependencies
_gemini_model = None
_ollama_available = None


def _load_config() -> dict:
    """Load LLM config from config/config.yaml."""
    config_path = Path(__file__).resolve().parent.parent / "config" / "config.yaml"
    if config_path.exists():
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f).get("llm", {})
    return {"provider": "gemini", "model": "gemini-2.0-flash"}


def _try_gemini(prompt: str, system_prompt: str = "", model_name: str = "") -> str:
    """Call Gemini API via google-generativeai SDK (free tier)."""
    global _gemini_model

    try:
        import google.generativeai as genai
    except ImportError:
        raise RuntimeError("google-generativeai not installed")

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("No GEMINI_API_KEY or GOOGLE_API_KEY set")

    # Cost check — Gemini free tier has no monetary cost
    check_budget(0.0)

    config = _load_config()
    model_id = model_name or config.get("model", "gemini-2.0-flash")

    genai.configure(api_key=api_key)

    full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
    model = genai.GenerativeModel(model_id)
    response = model.generate_content(full_prompt)

    return response.text


def _try_ollama(prompt: str, system_prompt: str = "", model_name: str = "") -> str:
    """Call local Ollama instance (free, local, no network needed)."""
    global _ollama_available

    import urllib.error
    import urllib.request

    config = _load_config()
    fallback_config = config.get("offline_fallback", {})
    model_id = model_name or fallback_config.get("model", "llama3.2:3b")

    payload = json.dumps({
        "model": model_id,
        "prompt": f"{system_prompt}\n\n{prompt}" if system_prompt else prompt,
        "stream": False,
    }).encode("utf-8")

    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("response", "")
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise RuntimeError(f"Ollama not available: {e}")


def _offline_template(prompt: str, system_prompt: str = "", **kwargs) -> str:
    """Deterministic template-based response for --offline mode.

    Returns structured, meaningful content based on prompt keywords.
    This guarantees the pipeline works with zero network access.
    """
    from tools.brand_context import localize

    prompt_lower = prompt.lower()

    # Detect agent type from system prompt or prompt content
    if "analyst" in prompt_lower or "observed facts" in prompt_lower:
        result = _template_analysis()
    elif "marketing researcher" in prompt_lower or "source_pack" in prompt_lower:
        result = _template_research()
    elif "strategist" in prompt_lower or "content_pillars" in prompt_lower:
        result = _template_strategy()
    elif "planner" in prompt_lower or "content_plan" in prompt_lower or "7 days" in prompt_lower:
        result = _template_plan()
    elif "copywriter" in prompt_lower or "caption" in prompt_lower:
        result = _template_caption(prompt)
    elif "qa" in prompt_lower or "quality" in prompt_lower:
        result = _template_qa()
    elif "image" in prompt_lower or "visual" in prompt_lower:
        result = _template_image_prompt()
    else:
        result = _template_generic(prompt)

    # Real-business mode: templates speak as the active brand
    return localize(result)


def generate(
    prompt: str,
    system_prompt: str = "",
    model_override: str = "",
    run_id: str = "",
    agent_name: str = "llm_client",
    offline: bool = False,
) -> str:
    """Generate text using the LLM chain: Gemini → Ollama → offline template.

    Args:
        prompt: The main prompt text
        system_prompt: Optional system/role instructions
        model_override: Force a specific model name
        run_id: Current run ID for tracing
        agent_name: Name of the calling agent for trace logs
        offline: If True, skip network-based providers entirely

    Returns:
        Generated text string
    """
    start_ms = int(time.time() * 1000)
    provider_used = "unknown"
    token_estimate = 0

    try:
        if not offline:
            # Try Gemini first
            try:
                result = _try_gemini(prompt, system_prompt, model_override)
                provider_used = "gemini"
                token_estimate = len(result.split()) * 2  # rough estimate
                record("gemini_api", f"{agent_name}_generation", 0.0)
                duration_ms = int(time.time() * 1000) - start_ms
                log_event(
                    run_id=run_id,
                    agent=agent_name,
                    action="llm_generate",
                    input_summary=prompt[:200],
                    output_summary=result[:200],
                    status="success",
                    duration_ms=duration_ms,
                    extra={"provider": provider_used, "tokens_est": token_estimate, "cost_inr": 0},
                )
                return result
            except (RuntimeError, BudgetExceeded, Exception) as e:
                log_event(
                    run_id=run_id,
                    agent=agent_name,
                    action="llm_generate_gemini_fail",
                    status="fallback",
                    output_summary=f"Gemini failed: {str(e)[:200]}, trying Ollama",
                    extra={"error_type": "llm_quota_or_network"},
                )

            # Try Ollama
            try:
                result = _try_ollama(prompt, system_prompt, model_override)
                provider_used = "ollama"
                token_estimate = len(result.split()) * 2
                record("ollama_local", f"{agent_name}_generation", 0.0)
                duration_ms = int(time.time() * 1000) - start_ms
                log_event(
                    run_id=run_id,
                    agent=agent_name,
                    action="llm_generate",
                    input_summary=prompt[:200],
                    output_summary=result[:200],
                    status="fallback",
                    duration_ms=duration_ms,
                    extra={"provider": provider_used, "tokens_est": token_estimate, "cost_inr": 0},
                )
                return result
            except RuntimeError as e:
                log_event(
                    run_id=run_id,
                    agent=agent_name,
                    action="llm_generate_ollama_fail",
                    status="fallback",
                    output_summary=f"Ollama failed: {str(e)[:200]}, using offline template",
                )

        # Offline template fallback — always works
        result = _offline_template(prompt, system_prompt)
        provider_used = "offline_template"
        token_estimate = len(result.split()) * 2
        record("offline_template", f"{agent_name}_generation", 0.0)
        duration_ms = int(time.time() * 1000) - start_ms
        log_event(
            run_id=run_id,
            agent=agent_name,
            action="llm_generate",
            input_summary=prompt[:200],
            output_summary=result[:200],
            status="fallback" if not offline else "success",
            duration_ms=duration_ms,
            extra={"provider": provider_used, "tokens_est": token_estimate, "cost_inr": 0},
        )
        return result

    except Exception as e:
        duration_ms = int(time.time() * 1000) - start_ms
        log_event(
            run_id=run_id,
            agent=agent_name,
            action="llm_generate",
            status="fail",
            duration_ms=duration_ms,
            output_summary=f"All LLM providers failed: {str(e)[:200]}",
        )
        raise


# ── Offline Template Responses ──────────────────────────────────────────


def _template_research() -> str:
    """Return a synthetic source pack as JSON."""
    return json.dumps({
        "website_copy": (
            "# Welcome to Crumb & Co.\n\n"
            "We're a home-based artisan eggless bakery in Pune, baking happiness "
            "one layer at a time. Every cake, cookie, and dessert box is made fresh "
            "same-day with premium ingredients — no eggs, no compromise on taste.\n\n"
            "## Our Story\n"
            "Started in a small Pune kitchen with a simple belief: everyone deserves "
            "celebration-worthy desserts, regardless of dietary preferences. Our eggless "
            "recipes have been perfected over three years of obsessive testing.\n\n"
            "## What We Bake\n"
            "- **Custom Celebration Cakes** (500g–2kg): From classic chocolate truffle to "
            "seasonal specials like Mango Delight and Rasmalai Cake. Every cake is "
            "customizable — your flavour, your design.\n"
            "- **Cookie Jars**: Assorted butter cookies, double chocolate chip, and "
            "oatmeal raisin. Perfect for gifting or keeping on your desk.\n"
            "- **Dessert Gifting Boxes**: Curated boxes with brownies, cookies, and "
            "mini dessert jars — ready to gift for any occasion.\n\n"
            "## Why Crumb & Co.?\n"
            "- Baked fresh same-day, never frozen\n"
            "- 100% eggless, always\n"
            "- Free delivery in Pune for orders above ₹999\n"
            "- WhatsApp ordering — easy as sending a message\n"
        ),
        "bio": "🍰 Eggless bakery in Pune | Cakes, cookies & gifting boxes | Baked fresh same-day | DM or WhatsApp to order 📱",
        "offers": [
            {"name": "Custom Eggless Celebration Cake (500g)", "price_inr": 650, "description": "Choose your flavour and design. Serves 4-6."},
            {"name": "Custom Eggless Celebration Cake (1kg)", "price_inr": 1200, "description": "Perfect for birthdays and small gatherings. Serves 8-10."},
            {"name": "Custom Eggless Celebration Cake (2kg)", "price_inr": 2400, "description": "Grand celebrations. Serves 16-20. Fondant or cream finish."},
            {"name": "Assorted Cookie Jar (250g)", "price_inr": 399, "description": "Mix of butter, chocolate chip, and oatmeal cookies."},
            {"name": "Premium Cookie Jar (500g)", "price_inr": 699, "description": "Larger jar with 5 cookie varieties including almond and cranberry."},
            {"name": "Dessert Gifting Box - Classic", "price_inr": 899, "description": "4 brownies + 8 cookies + 2 mini dessert jars. Gift-wrapped."},
            {"name": "Dessert Gifting Box - Premium", "price_inr": 1499, "description": "6 brownies + 12 cookies + 4 mini jars + handwritten note. Premium box."},
        ],
        "sample_captions": [
            "That moment when you cut into a fresh chocolate truffle cake and it's all gooey inside 🎂 No eggs needed, just pure cocoa love. Order yours for this weekend — DM us or WhatsApp at the link in bio. #PuneBakery #EgglessCake #CrumbAndCo",
            "Our cookie jars are back in stock! Perfect for keeping on your work desk or gifting to someone who deserves a sweet pick-me-up 🍪 Assorted flavours starting at just ₹399. Tap the link in bio to order. #CookieJar #PuneFood",
            "Diwali gifting sorted ✨ Our dessert boxes come gift-wrapped and ready to make someone's day. Brownies, cookies, and mini jars of happiness — all in one box starting at ₹899. Book early, we fill up fast. WhatsApp us to order! #DiwaliGifting #EgglessDesserts",
        ],
        "business_facts": {
            "observed": [
                "Home-based bakery, not a storefront — all orders via WhatsApp/Instagram DM",
                "100% eggless positioning as a core differentiator",
                "Pune-only delivery, free above ₹999",
                "Price range ₹399–₹2400 positions as accessible premium",
                "Customization offered on celebration cakes (flavour + design)",
                "Baked fresh same-day, not pre-made or frozen",
            ],
            "notes": "Synthetic source pack — inspired by common home bakery marketing patterns in Pune. No real business data used."
        }
    }, indent=2)


def _template_analysis() -> str:
    """Return analysis as JSON."""
    return json.dumps({
        "observed_facts": [
            "Home-based operation — no storefront overhead, all orders via DM/WhatsApp",
            "100% eggless is the core brand differentiator in a market where most bakeries are not exclusively eggless",
            "Pune-local delivery with free delivery above ₹999 — geographic focus is clear",
            "Price range ₹399–₹2400 — accessible premium, not luxury, not budget",
            "Same-day baking freshness is a stated quality claim",
            "Three clear product lines: cakes, cookies, gifting boxes",
            "Customization on cakes (flavour + design) adds perceived value",
        ],
        "assumptions": [
            "Target audience likely discovers the brand via Instagram/word-of-mouth, not search or ads",
            "Diwali/festive season is likely the highest-volume period for gifting boxes",
            "Young professionals (24-35) are the primary buyers based on the Instagram-first channel strategy",
            "Corporate gifting is an untapped growth lever — currently mentioned but likely not the core volume driver",
            "The eggless positioning likely resonates with both vegetarian families and health-conscious young adults",
        ],
        "target_audience_summary": "Primary: Young professionals (24-35) in Pune celebrating birthdays and small occasions. Secondary: Families ordering for festivals and kids' events. Tertiary: Corporate buyers for Diwali/New Year hampers. All discovered via Instagram/WhatsApp.",
        "strongest_offers": [
            "Custom celebration cakes — high personalization, emotional occasion, shareable on social media",
            "Dessert gifting boxes — the Diwali angle makes these seasonally urgent and gift-ready",
        ],
        "brand_voice_summary": "Warm, homely, playful but never salesy. Uses specific claims ('baked fresh same-day') over superlatives. Every post ends with a clear action (DM/WhatsApp). Emoji used sparingly (1 per sentence max).",
        "trust_signals": [
            "Same-day baking freshness",
            "100% eggless commitment (not just 'also available')",
            "Free delivery above ₹999",
            "Customization means personal attention to each order",
        ],
        "customer_needs": [
            "A reliable, tasty eggless option for celebrations",
            "Easy ordering process (WhatsApp is low-friction)",
            "Gift-ready packaging for festive occasions",
            "Freshness assurance — not mass-produced or frozen",
        ],
        "local_seasonal_opportunities": [
            "Diwali (Oct/Nov) — peak gifting season, dessert boxes and hampers",
            "Ganesh Chaturthi (Aug/Sep) — modak-inspired flavours, family celebrations",
            "Christmas/New Year — cookie jars and gifting boxes",
            "Birthday season (year-round) — custom cakes for young professionals",
        ],
        "gaps": [
            "No visible loyalty/repeat-order program",
            "No testimonials or social proof strategy visible",
            "Corporate gifting is mentioned but not structured with bulk pricing",
            "No seasonal/limited-edition product calendar to create urgency",
        ]
    }, indent=2)


def _template_strategy() -> str:
    """Return strategy as JSON."""
    return json.dumps({
        "week_objective": "Establish Crumb & Co. as Pune's go-to eggless bakery for celebrations and introduce the festive gifting range ahead of Diwali — driving DM/WhatsApp orders and building a base of repeat customers.",
        "target_audience": "Young professionals (24-35) in Pune celebrating birthdays and small occasions, with secondary reach to families preparing for the festive season.",
        "content_pillars": [
            "Behind-the-Bake (process & freshness) — traces to observed fact: 'baked fresh same-day'",
            "Celebration Moments (cakes in real occasions) — traces to strongest offer: custom celebration cakes",
            "Festive Gifting (Diwali-ready boxes) — traces to seasonal opportunity: Diwali peak season",
            "Menu Spotlight (offers & prices) — traces to observed fact: three clear product lines with accessible pricing",
            "Community & Trust (why eggless, customer stories) — traces to gap: no social proof strategy visible",
        ],
        "key_messages": [
            "Eggless doesn't mean compromising on taste — it means everyone at the table can enjoy it",
            "Baked fresh same-day in our Pune kitchen — never frozen, never mass-produced",
            "Diwali gifting sorted: beautifully boxed, deliciously filled, ready to make someone's day",
            "Ordering is as easy as sending a WhatsApp message",
        ],
        "tone": "Warm, homely, indulgent, trustworthy, a little playful. Show the joy of baking and sharing. No hard-sell language — let the product and the occasion do the convincing.",
        "ctas": [
            "DM us to order",
            "WhatsApp us — link in bio",
            "Tap the link in bio to browse our menu",
            "Tag someone who deserves a sweet surprise",
        ],
        "format_mix": {"posts": 5, "videos": 2},
        "reasoning": "5 static posts build visual brand identity and cover multiple content pillars. 2 videos (process reel + gifting unboxing) add dynamism and demonstrate the product in motion — critical for food content where texture and 'gooeyness' drive engagement. Videos placed on days 3 and 6 to maintain rhythm without clustering."
    }, indent=2)


def _template_plan() -> str:
    """Return content plan as JSON — exactly 7 entries, 5 post + 2 video."""
    from datetime import date, timedelta
    start = date.today()
    plan = [
        {
            "day": 1, "date": (start + timedelta(days=0)).isoformat(),
            "format": "post", "topic": "Brand Introduction",
            "hook": "Meet your new favourite bakery",
            "content_idea": "Hero shot of signature chocolate truffle cake with brand intro text overlay. Warm, inviting, first-impression post.",
            "caption_direction": "Introduce Crumb & Co., highlight eggless + same-day freshness, end with DM CTA.",
            "cta": "DM us to order your first cake",
            "business_insight": "First impression sets the tone — leads with the two strongest differentiators (eggless, fresh same-day)."
        },
        {
            "day": 2, "date": (start + timedelta(days=1)).isoformat(),
            "format": "post", "topic": "Menu Spotlight: Cookie Jars",
            "hook": "Your desk deserves better snacks",
            "content_idea": "Flat-lay of open cookie jar with assorted cookies, price tag visible (₹399).",
            "caption_direction": "Highlight variety, affordability, gifting potential. Mention specific flavours.",
            "cta": "Tap link in bio to order",
            "business_insight": "Cookie jars are the lowest price point — great for first-time buyers and gifting."
        },
        {
            "day": 3, "date": (start + timedelta(days=2)).isoformat(),
            "format": "video", "topic": "Behind the Bake: Cake Making Process",
            "hook": "Ever wondered what goes into a same-day fresh cake?",
            "content_idea": "15-20s reel showing: ingredients laid out → mixing → baking → decorating → final reveal. Warm voiceover.",
            "caption_direction": "Process-focused, emphasise freshness and care. 'From our kitchen to your celebration.'",
            "cta": "WhatsApp us to order — link in bio",
            "business_insight": "Process content builds trust and showcases the 'same-day fresh' claim visually."
        },
        {
            "day": 4, "date": (start + timedelta(days=3)).isoformat(),
            "format": "post", "topic": "Celebration Moment: Birthday Cake Showcase",
            "hook": "This cake made someone's birthday unforgettable",
            "content_idea": "Custom birthday cake in a celebration setting — candles, decorations, warm lighting.",
            "caption_direction": "Emotional angle: the joy of cutting a custom cake. Mention customization options.",
            "cta": "DM us your cake idea — we'll make it real",
            "business_insight": "Custom cakes are the highest-value product. Showing them in celebration context drives aspiration."
        },
        {
            "day": 5, "date": (start + timedelta(days=4)).isoformat(),
            "format": "post", "topic": "Why Eggless? Community & Trust",
            "hook": "No eggs, no compromise — here's why",
            "content_idea": "Text-forward post with brand colours explaining the eggless commitment. Clean, typographic design.",
            "caption_direction": "Educate on eggless benefits (inclusive, allergy-friendly). Build brand trust.",
            "cta": "Tag someone who'd love this",
            "business_insight": "Addresses the 'why eggless' question proactively. Fills the social proof gap identified in analysis."
        },
        {
            "day": 6, "date": (start + timedelta(days=5)).isoformat(),
            "format": "video", "topic": "Festive Gifting: Diwali Box Unboxing",
            "hook": "Diwali gifting, but make it delicious",
            "content_idea": "Unboxing-style video of the Premium Dessert Gifting Box (₹1499). Reveal each item with captions.",
            "caption_direction": "Build excitement for Diwali gifting. Show what's inside, emphasise 'gift-ready' packaging.",
            "cta": "Book your Diwali boxes early — WhatsApp us",
            "business_insight": "Diwali is the seasonal peak. Early awareness drives pre-orders before competitors fill the market."
        },
        {
            "day": 7, "date": (start + timedelta(days=6)).isoformat(),
            "format": "post", "topic": "Weekend Treat: Dessert Gifting Box",
            "hook": "Treat yourself this weekend — you've earned it",
            "content_idea": "Lifestyle shot of gifting box on a coffee table, cozy weekend setting. Price visible (₹899).",
            "caption_direction": "Self-treat angle for the weekend. Lower price point for impulse orders.",
            "cta": "Order before 2 PM for same-day delivery — DM us",
            "business_insight": "Weekend self-treat captures impulse orders. Ends the week with a clear, low-barrier CTA."
        },
    ]
    return json.dumps(plan, indent=2)


def _template_caption(prompt: str) -> str:
    """Generate a caption based on the plan topic.

    Matches keywords against the `TOPIC:` marker line when present (the full
    prompt embeds brand memory whose past captions would otherwise cause
    every day to match the same keyword). Falls back to the whole prompt.
    """
    import re as _re
    topic_match = _re.search(r"^TOPIC:\s*(.+)$", prompt, _re.MULTILINE)
    scope = topic_match.group(1).lower() if topic_match else prompt.lower()

    if "behind" in scope or "process" in scope or "making" in scope:
        return (
            "Ever wondered what goes into a same-day fresh cake? 🍫 From the first "
            "sift of flour to the final swirl of ganache, every Crumb & Co. bake "
            "happens the morning you order it — never frozen, never shortcut. "
            "Watch our kitchen at work, then taste the difference freshness makes. "
            "WhatsApp us to order — link in bio. #BehindTheBake #PuneBakery #EgglessCake"
        )
    if "introduction" in scope or "brand" in scope or "meet" in scope:
        return (
            "Hello Pune, we're Crumb & Co. 🍰 A home-based bakery with one simple "
            "promise: 100% eggless desserts that taste like pure celebration. "
            "Custom cakes, cookie jars, and gifting boxes — all baked fresh same-day "
            "in our kitchen and delivered to your door. This is day one of something "
            "sweet. DM us to order your first cake. #CrumbAndCo #PuneBakery #EgglessBaking"
        )
    if "weekend" in scope or "treat" in scope:
        return (
            "Weekend plans: couch, coffee, and a Crumb & Co. dessert box ☕ "
            "Our Classic Gifting Box has brownies, cookies, and mini dessert jars — enough "
            "sweetness to share, or not. We don't judge. Baked fresh this morning, "
            "starting at ₹899. Order before 2 PM for same-day delivery in Pune. "
            "DM us to order. #WeekendTreat #PuneBakery #CrumbAndCo"
        )
    if "cookie" in scope:
        return (
            "Your desk called — it wants better snacks 🍪 Our assorted cookie jars are "
            "packed with butter cookies, double chocolate chip, and oatmeal raisin goodness. "
            "Baked fresh same-day in our Pune kitchen, never from a factory line. "
            "Starting at just ₹399, they're perfect for gifting or keeping all to yourself. "
            "Tap the link in bio to order yours. #PuneBakery #CookieJar #EgglessBaking"
        )
    elif "diwali" in scope or "gift" in scope or "festive" in scope:
        return (
            "Diwali gifting, sorted ✨ Our Premium Dessert Box comes packed with brownies, "
            "cookies, and mini dessert jars — all eggless, all baked fresh, all gift-wrapped "
            "and ready to make someone's Diwali a little sweeter. Starting at ₹899, because "
            "great gifts don't need to break the bank. Book early — we fill up fast every festive "
            "season. WhatsApp us to order — link in bio. #DiwaliGifting #EgglessDesserts #CrumbAndCo"
        )
    elif "eggless" in scope or "why" in scope or "trust" in scope:
        return (
            "Why eggless? Because every table deserves desserts everyone can enjoy 🌿 "
            "At Crumb & Co., we chose to be 100% eggless from day one — not as a limitation, "
            "but as a promise. Our recipes are tested until they're indistinguishable from "
            "traditional bakes. No eggs, no compromise on taste, no one left out. "
            "Tag someone who'd love this. #EgglessBaking #PuneFood #InclusiveDesserts"
        )
    elif "birthday" in scope or "celebration" in scope or "cake" in scope:
        return (
            "That moment when the birthday cake is exactly what you imagined 🎂 "
            "Custom-designed, your favourite flavour, baked fresh same-day — no eggs, "
            "no compromise on taste. Every Crumb & Co. celebration cake is made to order "
            "because your special day deserves something made just for you. "
            "DM us your cake idea — we'll make it real. #PuneCakes #EgglessCake #CrumbAndCo"
        )
    else:
        return (
            "Fresh from our Pune kitchen to your doorstep 🍰 At Crumb & Co., everything "
            "is baked same-day, 100% eggless, and made with the kind of care you can taste. "
            "From custom celebration cakes to curated gifting boxes, we bake for your moments "
            "that matter. Explore our menu — DM us or WhatsApp at the link in bio. "
            "#CrumbAndCo #PuneBakery #EgglessBaking"
        )


def _template_qa() -> str:
    """Return a QA pass result."""
    return json.dumps({
        "status": "pass",
        "checks": {
            "caption_matches_plan": True,
            "no_unsupported_claims": True,
            "tone_matches_brand": True,
            "dimensions_correct": True,
            "no_private_data": True,
            "spend_zero": True,
        },
        "notes": "All QA checks passed."
    }, indent=2)


def _template_image_prompt() -> str:
    """Return an image generation prompt."""
    return (
        "A warm, inviting artisan bakery scene with eggless chocolate cake, "
        "cookies, and dessert boxes. Soft golden lighting, rustic wooden table, "
        "cream and brown color palette. Professional food photography style."
    )


def _template_generic(prompt: str) -> str:
    """Generic fallback for unrecognized prompts."""
    return (
        f"Based on the request about '{prompt[:100]}...': "
        "Crumb & Co. is a home-based artisan eggless bakery in Pune offering "
        "custom celebration cakes (₹650–₹2400), assorted cookie jars (₹399–₹699), "
        "and dessert gifting boxes (₹899–₹1499). All products are 100% eggless, "
        "baked fresh same-day, with free delivery in Pune above ₹999. "
        "Orders via WhatsApp/Instagram DM."
    )

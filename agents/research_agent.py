"""ResearchAgent — generates synthetic source pack from business profile.

Input: business profile (dict)
Output: source_pack (dict) — website copy, bio, offers, sample captions, business facts
All content is synthetic — clearly labeled, not scraped from any real account.
"""

import json
from typing import Any

from agents.base import BaseAgent
from tools.llm_client import generate
from tools.retry import retry_call


class ResearchAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("ResearchAgent", run_id, offline)

    def execute(self, input_data: Any) -> dict:
        """Build the source pack.

        REAL-BUSINESS MODE: when input contains `_source` with a website_url
        and/or instagram_handle, the public pages are scraped and the source
        pack is built from the real business's own data.

        SYNTHETIC MODE (default): generate a synthetic pack for the profile
        in config/business.yaml.

        Args:
            input_data: Business profile dict, optionally with `_source`

        Returns:
            source_pack dict matching Section 6 schema
        """
        business = input_data if isinstance(input_data, dict) else {}
        source = business.get("_source") or {}

        if not self.offline and (source.get("website_url") or source.get("instagram_handle")):
            real_pack = self._ingest_real_business(source)
            if real_pack is not None:
                self._persist(real_pack)
                return real_pack
            # scrape produced nothing usable — fall through to synthetic

        business_name = business.get("name", "Crumb & Co.")
        business_json = json.dumps(business, indent=2, ensure_ascii=False)

        system_prompt = (
            "You are a marketing researcher. Generate synthetic marketing materials "
            "for the given business. All content must be clearly synthetic — do not "
            "reference or imply any real business, account, or person."
        )

        prompt = f"""Given this business profile:

{business_json}

Generate a complete synthetic source pack as a JSON object with these exact fields:
- "website_copy": A markdown string (~200 words) for an About/Menu page
- "bio": A 150-character Instagram bio
- "offers": An array of 4-7 offers, each with "name" (str), "price_inr" (int), "description" (str)
- "sample_captions": An array of 3 example past social media captions in the brand voice
- "business_facts": An object with "observed" (array of factual strings) and "notes" (string noting this is synthetic)

Rules:
- Use the exact brand voice: warm, homely, playful, never hard-sell
- Price ranges must match the business profile
- Captions must be 40-90 words each with max 1 emoji per sentence
- All content must be for {business_name} specifically

Return ONLY the JSON object, no markdown formatting or extra text."""

        result = retry_call(
            generate,
            kwargs={
                "prompt": prompt,
                "system_prompt": system_prompt,
                "run_id": self.run_id,
                "agent_name": self.name,
                "offline": self.offline,
            },
            max_attempts=3,
            backoff_seconds=[1, 2, 4],
            agent_name=self.name,
            action_name="generate_source_pack",
            run_id=self.run_id,
        )

        # Parse the LLM response
        source_pack = self._parse_response(result)
        self._persist(source_pack)
        return source_pack

    def _ingest_real_business(self, source: dict) -> dict | None:
        """Scrape the real business's public pages into a source pack."""
        import re

        from tools.web_ingest import build_source_pack, scrape_instagram, scrape_website

        website_url = (source.get("website_url") or "").strip()
        handle = (source.get("instagram_handle") or "").strip()

        # Users paste full Instagram URLs as "the website" — reroute those to
        # the Instagram scraper (scraping instagram.com as a website only
        # yields Instagram's own branding, never the business's).
        if "instagram.com" in website_url:
            m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", website_url)
            if m and not handle:
                handle = m.group(1)
            website_url = ""
        if "instagram.com" in handle:
            m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", handle)
            handle = m.group(1) if m else ""

        site = {}
        insta = {}
        if website_url:
            site = scrape_website(website_url, run_id=self.run_id)
            # Auto-discover their Instagram from their own website links
            if not handle and site.get("instagram_discovered"):
                handle = site["instagram_discovered"]
        if handle:
            insta = scrape_instagram(handle, run_id=self.run_id)

        return build_source_pack(site, insta, run_id=self.run_id)

    def _persist(self, source_pack: dict) -> None:
        """Save the source pack to memory + outputs."""
        self._save_json("memory/short_term_source_pack.json", source_pack)
        self._save_json("outputs/source_pack/source_pack.json", source_pack)
        self._save_text(
            "outputs/source_pack/website_copy.md",
            source_pack.get("website_copy", "")
        )
        self._save_text(
            "outputs/source_pack/bio.txt",
            source_pack.get("bio", "")
        )

    def _parse_response(self, response: str) -> dict:
        """Parse LLM response into source_pack dict, with robust fallbacks."""
        # Try direct JSON parse
        try:
            # Strip markdown code fences if present
            cleaned = response.strip()
            if cleaned.startswith("```"):
                lines = cleaned.split("\n")
                cleaned = "\n".join(lines[1:])
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                cleaned = cleaned.strip()

            data = json.loads(cleaned)
            if isinstance(data, dict) and "website_copy" in data:
                return data
        except (json.JSONDecodeError, ValueError):
            pass

        # Try to find JSON in the response
        try:
            start = response.index("{")
            end = response.rindex("}") + 1
            data = json.loads(response[start:end])
            if isinstance(data, dict):
                return data
        except (ValueError, json.JSONDecodeError):
            pass

        # Fallback: return the response as website_copy with defaults
        return {
            "website_copy": response,
            "bio": "🍰 Eggless bakery in Pune | Baked fresh same-day | DM to order 📱",
            "offers": [
                {"name": "Custom Celebration Cake (1kg)", "price_inr": 1200, "description": "Eggless, your choice of flavour"},
                {"name": "Assorted Cookie Jar", "price_inr": 399, "description": "Mix of butter and chocolate chip cookies"},
                {"name": "Dessert Gifting Box", "price_inr": 899, "description": "Brownies, cookies, and mini jars"},
            ],
            "sample_captions": [
                "Fresh from our oven to your doorstep 🎂 Order via DM. #PuneBakery",
            ],
            "business_facts": {
                "observed": ["Home-based eggless bakery in Pune", "Orders via WhatsApp/DM"],
                "notes": "Synthetic content — parse fallback used.",
            },
        }

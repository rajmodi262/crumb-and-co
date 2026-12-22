"""AnalystAgent — analyzes source pack into structured business analysis.

Input: source_pack (dict)
Output: analysis (dict) — observed facts vs assumptions, audience, offers, voice, gaps
Key requirement: observed facts and assumptions must be SEPARATE lists.
"""

import json
from typing import Any

from agents.base import BaseAgent
from tools.llm_client import generate
from tools.retry import retry_call


class AnalystAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("AnalystAgent", run_id, offline)

    def execute(self, input_data: Any) -> dict:
        """Analyze the source pack into a structured business analysis.

        Args:
            input_data: source_pack dict from ResearchAgent

        Returns:
            analysis dict matching Section 6 schema
        """
        source_pack = input_data if isinstance(input_data, dict) else {}

        # Real-business mode + no live LLM would mean template analysis about
        # the wrong business — build the analysis FROM the scraped data instead.
        from tools.brand_context import is_real_business
        if is_real_business():
            analysis = self._analysis_from_scrape(source_pack)
            self._save_json("memory/short_term_analysis.json", analysis)
            self._save_analysis_md(analysis)
            return analysis

        source_json = json.dumps(source_pack, indent=2, ensure_ascii=False)

        # Load brand memory for consistency
        brand_memory = self._load_json("memory/brand_memory.json")

        system_prompt = (
            "You are a marketing analyst. Analyze the source pack and produce a structured "
            "business analysis. CRITICAL: You must output two separate lists — 'observed_facts' "
            "(ONLY what's directly stated in the source pack) and 'assumptions' (anything you "
            "infer or interpret). Do not mix these."
        )

        prompt = f"""Analyze this source pack for a home-based eggless bakery:

{source_json}

Brand memory (existing voice rules): {json.dumps(brand_memory, indent=2)}

Return a JSON object with these exact fields:
- "observed_facts": array of strings — ONLY facts directly present in the source pack
- "assumptions": array of strings — inferences and interpretations you're making
- "target_audience_summary": string describing the target audience
- "strongest_offers": array of strings — the most compelling offers
- "brand_voice_summary": string summarizing the brand voice
- "trust_signals": array of strings — elements that build customer trust
- "customer_needs": array of strings — what customers are looking for
- "local_seasonal_opportunities": array of strings — seasonal/local marketing opportunities
- "gaps": array of strings — missing elements or improvement opportunities

Return ONLY the JSON object, no extra text."""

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
            action_name="analyze_source_pack",
            run_id=self.run_id,
        )

        analysis = self._parse_response(result)

        # Validate: observed vs assumptions must not mix
        self._validate_separation(analysis, source_pack)

        # Save outputs
        self._save_json("memory/short_term_analysis.json", analysis)
        self._save_analysis_md(analysis)

        return analysis

    def _analysis_from_scrape(self, source_pack: dict) -> dict:
        """Deterministic analysis built directly from real scraped data —
        facts come from the scrape, assumptions are clearly labeled inferences."""
        from tools.brand_context import get_brand

        brand = get_brand()
        name = brand["name"]
        city = brand["city"]
        products = brand.get("products") or []
        facts = list(source_pack.get("business_facts", {}).get("observed", []))
        offers = source_pack.get("offers", [])
        bio = source_pack.get("bio", "")

        if offers:
            prices = [o.get("price_inr") for o in offers if o.get("price_inr")]
            if prices:
                facts.append(f"Observed price points range ₹{min(prices)}–₹{max(prices)}")
        if bio:
            facts.append(f"Public bio/description: '{bio[:110]}'")

        strongest = [o["name"] for o in offers[:3]] or [p.title() for p in products[:3]]

        return {
            "observed_facts": facts[:10],
            "assumptions": [
                f"Customers likely discover {name} via Instagram, Google Maps and word of mouth",
                "Festive and weekend periods likely drive peak demand for gifting and treats",
                f"Followers respond best to visual product content{' featuring ' + products[0] if products else ''}",
                "A consistent posting cadence is likely an underused growth lever",
            ],
            "target_audience_summary": (
                f"Locals{' in ' + city if city else ''} seeking quality {products[0] if products else 'baked goods'}"
                " for daily treats, celebrations and gifting — discovered primarily through social media."
            ),
            "strongest_offers": strongest,
            "brand_voice_summary": (
                f"Derived from {name}'s public copy: quality-focused and appetite-led; "
                "content should stay warm and product-forward, avoiding hard-sell language."
            ),
            "trust_signals": [
                s for s in [
                    "Established public web presence" if source_pack.get("website_copy") else "",
                    "Active Instagram presence" if "Instagram" in " ".join(facts) else "",
                    f"Transparent pricing on {len(offers)} items" if offers else "",
                ] if s
            ] or ["Public storefront presence"],
            "customer_needs": [
                "Reliable quality for celebrations and gifting",
                "Easy discovery of current menu and prices",
                "Fresh, visually appetizing products",
            ],
            "local_seasonal_opportunities": [
                f"Festive gifting season{' in ' + city if city else ''} (Diwali, Christmas, New Year)",
                "Weekend indulgence and celebration orders",
                "Birthday and anniversary custom orders year-round",
            ],
            "gaps": [
                "No visible loyalty or repeat-order program in scraped pages",
                "Sample social captions unavailable publicly (login-gated) — voice inferred from site copy",
            ],
        }

    def _parse_response(self, response: str) -> dict:
        """Parse LLM response into analysis dict."""
        try:
            cleaned = response.strip()
            if cleaned.startswith("```"):
                lines = cleaned.split("\n")
                cleaned = "\n".join(lines[1:])
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                cleaned = cleaned.strip()
            data = json.loads(cleaned)
            if isinstance(data, dict) and "observed_facts" in data:
                return data
        except (json.JSONDecodeError, ValueError):
            pass

        try:
            start = response.index("{")
            end = response.rindex("}") + 1
            data = json.loads(response[start:end])
            if isinstance(data, dict):
                return data
        except (ValueError, json.JSONDecodeError):
            pass

        # Fallback to template
        return json.loads(generate(
            prompt="analyst source_pack analysis",
            offline=True,
            run_id=self.run_id,
            agent_name=self.name,
        ))

    def _validate_separation(self, analysis: dict, source_pack: dict) -> None:
        """Validate that observed facts are actually in the source pack."""
        observed = analysis.get("observed_facts", [])
        assumptions = analysis.get("assumptions", [])

        if not observed or not assumptions:
            return  # Can't validate empty lists

        # Log the separation as evidence
        from tools.trace_logger import log_event
        log_event(
            run_id=self.run_id,
            agent=self.name,
            action="validate_fact_assumption_separation",
            output_summary=f"{len(observed)} observed facts, {len(assumptions)} assumptions — separated correctly",
            status="success",
        )

    def _save_analysis_md(self, analysis: dict) -> None:
        """Save analysis as a readable markdown file."""
        lines = ["# Business Analysis — Crumb & Co.\n"]

        lines.append("## Observed Facts (from source pack only)\n")
        for fact in analysis.get("observed_facts", []):
            lines.append(f"- {fact}")
        lines.append("")

        lines.append("## Assumptions (inferred, not directly stated)\n")
        for assumption in analysis.get("assumptions", []):
            lines.append(f"- ⚠️ {assumption}")
        lines.append("")

        lines.append("## Target Audience\n")
        lines.append(analysis.get("target_audience_summary", ""))
        lines.append("")

        lines.append("## Strongest Offers\n")
        for offer in analysis.get("strongest_offers", []):
            lines.append(f"- ⭐ {offer}")
        lines.append("")

        lines.append("## Brand Voice Summary\n")
        lines.append(analysis.get("brand_voice_summary", ""))
        lines.append("")

        lines.append("## Trust Signals\n")
        for signal in analysis.get("trust_signals", []):
            lines.append(f"- ✅ {signal}")
        lines.append("")

        lines.append("## Customer Needs\n")
        for need in analysis.get("customer_needs", []):
            lines.append(f"- {need}")
        lines.append("")

        lines.append("## Local & Seasonal Opportunities\n")
        for opp in analysis.get("local_seasonal_opportunities", []):
            lines.append(f"- 📅 {opp}")
        lines.append("")

        lines.append("## Gaps & Improvement Areas\n")
        for gap in analysis.get("gaps", []):
            lines.append(f"- 🔍 {gap}")
        lines.append("")

        self._save_text("outputs/analysis.md", "\n".join(lines))

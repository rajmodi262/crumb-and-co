"""CopywriterAgent — writes captions for each content plan row.

Input: one plan row (dict)
Output: caption string (40-90 words, ≤3 hashtags, ends with CTA)
"""

import json
import re
from typing import Any

from agents.base import BaseAgent
from tools.llm_client import generate
from tools.retry import retry_call


class CopywriterAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("CopywriterAgent", run_id, offline)

    def execute(self, input_data: Any) -> str:
        plan_row = input_data if isinstance(input_data, dict) else {}
        row_json = json.dumps(plan_row, indent=2, ensure_ascii=False)

        # Load brand memory for voice consistency
        brand_memory = self._load_json("memory/brand_memory.json")
        voice_rules = brand_memory.get("brand_voice_rules", [])
        past_captions = brand_memory.get("past_captions_used", [])

        system_prompt = (
            "You are a copywriter for Crumb & Co., a home-based eggless bakery in Pune. "
            "Write Instagram captions that are warm, homely, indulgent, and playful. "
            "NEVER use hard-sell language or exaggerated superlatives."
        )

        # The TOPIC marker line lets the offline template engine select a
        # caption from the topic alone (matching the full prompt is wrong —
        # brand memory below contains past captions with unrelated keywords).
        prompt = f"""TOPIC: {plan_row.get('topic', 'bakery content')}

Write an Instagram caption for this content plan row:

{row_json}

Brand voice rules:
{json.dumps(voice_rules, indent=2)}

Previously used captions (avoid repetition):
{json.dumps(past_captions[-5:], indent=2) if past_captions else "None yet"}

STRICT RULES:
1. Caption must be 40-90 words
2. Maximum 1 emoji per sentence
3. No more than 3 hashtags total
4. Must end with this exact CTA: "{plan_row.get('cta', 'DM us to order')}"
5. Use specific, provable claims only — no "world's best" or similar superlatives
6. Match the topic: {plan_row.get('topic', '')}
7. Use the hook as inspiration: {plan_row.get('hook', '')}

Return ONLY the caption text, no quotes or formatting."""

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
            action_name="write_caption",
            run_id=self.run_id,
        )

        caption = self._validate_caption(result.strip(), plan_row)

        # Update brand memory with new caption
        self._update_brand_memory(caption)

        return caption

    def _validate_caption(self, caption: str, plan_row: dict) -> str:
        """Validate and fix caption to meet constraints."""
        # Strip markdown code fences
        if caption.startswith("```"):
            lines = caption.split("\n")
            caption = "\n".join(lines[1:])
            if caption.endswith("```"):
                caption = caption[:-3]
            caption = caption.strip()

        # Strip surrounding quotes
        if caption.startswith('"') and caption.endswith('"'):
            caption = caption[1:-1]

        # Check word count
        words = caption.split()
        if len(words) > 90:
            # Truncate to ~85 words and add CTA
            cta = plan_row.get("cta", "DM us to order")
            caption = " ".join(words[:80]) + f" {cta}"
        elif len(words) < 40:
            # Too short — pad with relevant content
            cta = plan_row.get("cta", "DM us to order")
            caption += (
                f" At Crumb & Co., every treat is baked fresh same-day with care. "
                f"100% eggless, always. {cta}"
            )

        # Check hashtag count
        hashtags = re.findall(r"#\w+", caption)
        if len(hashtags) > 3:
            # Remove excess hashtags
            for tag in hashtags[3:]:
                caption = caption.replace(tag, "").strip()

        # Ensure CTA is present
        cta = plan_row.get("cta", "DM us to order")
        if cta.lower() not in caption.lower():
            caption = caption.rstrip(".!? ") + f". {cta}"

        return caption.strip()

    def _update_brand_memory(self, caption: str) -> None:
        """Add the new caption to brand memory's past_captions_used."""
        brand_memory = self._load_json("memory/brand_memory.json")
        past = brand_memory.get("past_captions_used", [])
        past.append(caption)
        brand_memory["past_captions_used"] = past[-20:]  # Keep last 20
        self._save_json("memory/brand_memory.json", brand_memory)

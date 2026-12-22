"""StrategistAgent — creates content strategy from analysis.

Input: analysis (dict)
Output: strategy (dict) — week objective, pillars tied to facts, messages, tone, CTAs
Each content pillar must trace back to a specific observed fact or opportunity.
"""

import json
from typing import Any

from agents.base import BaseAgent
from tools.llm_client import generate
from tools.retry import retry_call


class StrategistAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("StrategistAgent", run_id, offline)

    def execute(self, input_data: Any) -> dict:
        analysis = input_data if isinstance(input_data, dict) else {}
        analysis_json = json.dumps(analysis, indent=2, ensure_ascii=False)

        system_prompt = (
            "You are a social media strategist for a home-based eggless bakery in Pune. "
            "Create a first-week content strategy. Each content pillar MUST be tied to "
            "a specific observed fact or seasonal opportunity from the analysis — "
            "include the trace reference."
        )

        prompt = f"""Based on this business analysis:

{analysis_json}

Create a content strategy as a JSON object with these exact fields:
- "week_objective": string — the overarching goal for the first week
- "target_audience": string — primary audience description
- "content_pillars": array of 3-5 strings, each formatted as "Pillar Name — traces to: [specific fact/opportunity]"
- "key_messages": array of 3-4 core messages
- "tone": string describing the tone
- "ctas": array of 3-4 calls to action
- "format_mix": {{"posts": 5, "videos": 2}}
- "reasoning": string explaining why this mix and these pillars

Return ONLY the JSON object."""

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
            action_name="create_strategy",
            run_id=self.run_id,
        )

        strategy = self._parse_response(result)

        # Validate format mix
        fmt = strategy.get("format_mix", {})
        if fmt.get("posts") != 5 or fmt.get("videos") != 2:
            strategy["format_mix"] = {"posts": 5, "videos": 2}

        # Validate pillars count
        pillars = strategy.get("content_pillars", [])
        if len(pillars) < 3:
            strategy["content_pillars"] = self._default_pillars()
        elif len(pillars) > 5:
            strategy["content_pillars"] = pillars[:5]

        # Save outputs
        self._save_json("memory/short_term_strategy.json", strategy)
        self._save_strategy_md(strategy)

        return strategy

    def _parse_response(self, response: str) -> dict:
        try:
            cleaned = response.strip()
            if cleaned.startswith("```"):
                lines = cleaned.split("\n")
                cleaned = "\n".join(lines[1:])
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                cleaned = cleaned.strip()
            data = json.loads(cleaned)
            if isinstance(data, dict) and "week_objective" in data:
                return data
        except (json.JSONDecodeError, ValueError):
            pass

        try:
            start = response.index("{")
            end = response.rindex("}") + 1
            return json.loads(response[start:end])
        except (ValueError, json.JSONDecodeError):
            pass

        return json.loads(generate(
            prompt="strategist content_pillars strategy",
            offline=True, run_id=self.run_id, agent_name=self.name,
        ))

    def _default_pillars(self) -> list[str]:
        return [
            "Behind-the-Bake — traces to: 'baked fresh same-day'",
            "Celebration Moments — traces to: custom celebration cakes (strongest offer)",
            "Festive Gifting — traces to: Diwali seasonal peak opportunity",
            "Menu Spotlight — traces to: three product lines with accessible pricing",
            "Community & Trust — traces to: gap in social proof strategy",
        ]

    def _save_strategy_md(self, strategy: dict) -> None:
        lines = [
            "# Content Strategy — Crumb & Co. Week 1\n",
            f"## Week Objective\n{strategy.get('week_objective', '')}\n",
            f"## Target Audience\n{strategy.get('target_audience', '')}\n",
            "## Content Pillars\n",
        ]
        for pillar in strategy.get("content_pillars", []):
            lines.append(f"1. **{pillar}**")
        lines.append("")
        lines.append("## Key Messages\n")
        for msg in strategy.get("key_messages", []):
            lines.append(f"- {msg}")
        lines.append("")
        lines.append(f"## Tone\n{strategy.get('tone', '')}\n")
        lines.append("## Calls to Action\n")
        for cta in strategy.get("ctas", []):
            lines.append(f"- {cta}")
        lines.append("")
        fmt = strategy.get("format_mix", {})
        lines.append(f"## Format Mix\n- Posts: {fmt.get('posts', 5)}\n- Videos: {fmt.get('videos', 2)}\n")
        lines.append(f"## Reasoning\n{strategy.get('reasoning', '')}\n")

        self._save_text("outputs/strategy.md", "\n".join(lines))

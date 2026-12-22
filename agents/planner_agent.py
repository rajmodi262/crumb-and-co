"""PlannerAgent — creates 7-day content plan from strategy.

Input: strategy (dict)
Output: content_plan (list of 7 dicts) — exactly 5 posts + 2 videos, videos not consecutive
Programmatic validation + auto-repair if LLM returns wrong ratio.
"""

import json
from datetime import date, timedelta
from typing import Any

from agents.base import BaseAgent
from tools.llm_client import generate
from tools.retry import retry_call
from tools.trace_logger import log_event


class PlannerAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("PlannerAgent", run_id, offline)

    def execute(self, input_data: Any) -> list[dict]:
        strategy = input_data if isinstance(input_data, dict) else {}
        strategy_json = json.dumps(strategy, indent=2, ensure_ascii=False)

        system_prompt = (
            "You are a content planner for a home-based eggless bakery in Pune. "
            "Create a 7-day content calendar with exactly 5 static posts and 2 short videos. "
            "Videos must NOT be on consecutive days."
        )

        prompt = f"""Based on this strategy:

{strategy_json}

Create a 7-day content plan as a JSON array with exactly 7 entries. Each entry must have:
- "day": integer 1-7
- "date": "YYYY-MM-DD" starting from today
- "format": "post" or "video" (exactly 5 posts and 2 videos total)
- "topic": string describing the content topic
- "hook": string — the opening hook/attention grabber
- "content_idea": string — what the visual content shows
- "caption_direction": string — guidance for the copywriter
- "cta": string — the call to action for this post
- "business_insight": string — why this content matters for the business

CRITICAL RULES:
- Exactly 5 entries with format "post" and 2 with format "video"
- Videos must NOT be on consecutive days (e.g., day 3 and day 6, not day 3 and day 4)
- Each topic should align with one of the strategy's content pillars

Return ONLY the JSON array."""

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
            action_name="create_content_plan",
            run_id=self.run_id,
        )

        plan = self._parse_response(result)

        # Validate and auto-repair
        plan = self._validate_and_repair(plan)

        # Save outputs
        self._save_json("memory/short_term_content_plan.json", plan)
        self._save_plan_md(plan)

        return plan

    def _parse_response(self, response: str) -> list[dict]:
        try:
            cleaned = response.strip()
            if cleaned.startswith("```"):
                lines = cleaned.split("\n")
                cleaned = "\n".join(lines[1:])
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                cleaned = cleaned.strip()
            data = json.loads(cleaned)
            if isinstance(data, list) and len(data) > 0:
                return data
        except (json.JSONDecodeError, ValueError):
            pass

        try:
            start = response.index("[")
            end = response.rindex("]") + 1
            data = json.loads(response[start:end])
            if isinstance(data, list):
                return data
        except (ValueError, json.JSONDecodeError):
            pass

        # Fallback to template
        return json.loads(generate(
            prompt="planner content_plan 7 days",
            offline=True, run_id=self.run_id, agent_name=self.name,
        ))

    def _validate_and_repair(self, plan: list[dict]) -> list[dict]:
        """Ensure exactly 7 items, 5 posts + 2 videos, videos not consecutive."""
        start_date = date.today()

        # Ensure exactly 7 items
        while len(plan) < 7:
            plan.append({
                "day": len(plan) + 1,
                "date": (start_date + timedelta(days=len(plan))).isoformat(),
                "format": "post",
                "topic": f"Day {len(plan) + 1} Content",
                "hook": "Something sweet is coming",
                "content_idea": "Brand showcase post",
                "caption_direction": "Highlight the bakery's quality",
                "cta": "DM us to order",
                "business_insight": "Maintains posting consistency",
            })
        plan = plan[:7]

        # Count formats
        posts = [i for i, p in enumerate(plan) if p.get("format") == "post"]
        videos = [i for i, p in enumerate(plan) if p.get("format") == "video"]

        # Fix ratio: need exactly 5 posts, 2 videos
        if len(videos) != 2 or len(posts) != 5:
            log_event(
                run_id=self.run_id, agent=self.name,
                action="auto_repair_format_ratio",
                status="success",
                output_summary=f"Repairing: had {len(posts)} posts, {len(videos)} videos → fixing to 5+2",
            )

            # Set all to post first, then assign videos to day 3 and 6
            for item in plan:
                item["format"] = "post"
            plan[2]["format"] = "video"  # Day 3
            plan[5]["format"] = "video"  # Day 6

        # Check videos not consecutive
        video_days = [i for i, p in enumerate(plan) if p.get("format") == "video"]
        if len(video_days) == 2 and abs(video_days[0] - video_days[1]) == 1:
            log_event(
                run_id=self.run_id, agent=self.name,
                action="auto_repair_consecutive_videos",
                status="success",
                output_summary="Videos were consecutive — moving second video",
            )
            # Swap the second video with a post that's not adjacent
            second_video_idx = video_days[1]
            for i in range(6, -1, -1):
                if i != video_days[0] and abs(i - video_days[0]) > 1 and plan[i]["format"] == "post":
                    plan[second_video_idx]["format"] = "post"
                    plan[i]["format"] = "video"
                    break

        # Real-business mode: the plan features THEIR actual products
        from tools.brand_context import get_brand, is_real_business
        if is_real_business():
            brand = get_brand()
            products = brand.get("products") or []
            if products:
                top = [p.title() for p in products[:3]]
                plan[1]["topic"] = f"Menu Spotlight: {top[0]}"
                plan[1]["content_idea"] = f"Hero shot of their {top[0].lower()} — the crowd favourite."
                plan[1]["hook"] = f"The {top[0].lower()} everyone keeps coming back for"
                if len(top) > 1:
                    plan[6]["topic"] = f"Weekend Treat: {top[1]}"
                    plan[6]["content_idea"] = f"Cozy lifestyle shot featuring their {top[1].lower()}."
                    plan[6]["hook"] = f"Weekends were made for {top[1].lower()}"
                if len(top) > 2:
                    plan[3]["topic"] = f"Customer Favourite: {top[2]}"
                    plan[3]["content_idea"] = f"Celebration moment featuring their {top[2].lower()}."
                # Day 5's synthetic "Why Eggless?" pillar would be an
                # unsupported claim about a real brand — make it their story
                plan[4]["topic"] = f"Community & Trust: The {brand['name']} Story"
                plan[4]["hook"] = f"What makes {brand['name']} special"
                plan[4]["content_idea"] = "Warm brand-story post built on their public copy — quality, craft, community."

        # Fix dates and day numbers
        for i, item in enumerate(plan):
            item["day"] = i + 1
            item["date"] = (start_date + timedelta(days=i)).isoformat()

        # Final validation
        final_posts = sum(1 for p in plan if p["format"] == "post")
        final_videos = sum(1 for p in plan if p["format"] == "video")
        assert final_posts == 5 and final_videos == 2, \
            f"Format ratio validation failed: {final_posts} posts, {final_videos} videos"

        return plan

    def _save_plan_md(self, plan: list[dict]) -> None:
        lines = [
            "# Content Plan — Crumb & Co. Week 1\n",
            "| Day | Date | Format | Topic | Hook | CTA |",
            "|-----|------|--------|-------|------|-----|",
        ]
        for item in plan:
            fmt = "📸 Post" if item["format"] == "post" else "🎬 Video"
            lines.append(
                f"| {item['day']} | {item['date']} | {fmt} | "
                f"{item['topic']} | {item['hook']} | {item['cta']} |"
            )
        lines.append("\n---\n")
        for item in plan:
            lines.append(f"## Day {item['day']}: {item['topic']}")
            lines.append(f"**Format:** {item['format'].upper()} | **Hook:** {item['hook']}")
            lines.append(f"\n**Content Idea:** {item['content_idea']}")
            lines.append(f"\n**Caption Direction:** {item['caption_direction']}")
            lines.append(f"\n**CTA:** {item['cta']}")
            lines.append(f"\n**Business Insight:** {item['business_insight']}")
            lines.append("\n---\n")

        self._save_text("outputs/content_plan.md", "\n".join(lines))

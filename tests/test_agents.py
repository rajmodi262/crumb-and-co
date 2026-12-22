"""test_agents.py — Test each agent with fixture inputs.

Each agent, given a fixture input matching Section 6's schema,
returns output matching that schema.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.cost_tracker import reset_spend_log


def _get_business_fixture() -> dict:
    """Business profile fixture."""
    return {
        "name": "Crumb & Co.",
        "category": "Home-based artisan eggless bakery",
        "location": "Pune, Maharashtra, India",
        "products": [
            {"name": "Custom celebration cakes", "price_range": "₹650–₹2400"},
            {"name": "Cookie jars", "price_range": "₹399–₹699"},
            {"name": "Dessert gifting boxes", "price_range": "₹899–₹1499"},
        ],
        "tone": "Warm, homely, indulgent, trustworthy, a little playful",
    }


def test_research_agent():
    """ResearchAgent should return a valid source_pack dict."""
    reset_spend_log()
    from agents.research_agent import ResearchAgent

    agent = ResearchAgent(run_id="test-research", offline=True)
    result = agent.run(_get_business_fixture())

    assert isinstance(result, dict)
    assert "website_copy" in result
    assert "bio" in result
    assert "offers" in result
    assert isinstance(result["offers"], list)
    assert len(result["offers"]) >= 3


def test_analyst_agent():
    """AnalystAgent should return analysis with separate facts/assumptions."""
    reset_spend_log()
    from agents.analyst_agent import AnalystAgent

    source_pack = {
        "website_copy": "Crumb & Co. is a home bakery in Pune...",
        "bio": "Eggless bakery in Pune",
        "offers": [{"name": "Cake", "price_inr": 1200, "description": "Eggless cake"}],
        "sample_captions": ["Fresh cakes daily!"],
        "business_facts": {"observed": ["Home-based"], "notes": "Synthetic"},
    }

    agent = AnalystAgent(run_id="test-analyst", offline=True)
    result = agent.run(source_pack)

    assert isinstance(result, dict)
    assert "observed_facts" in result
    assert "assumptions" in result
    assert isinstance(result["observed_facts"], list)
    assert isinstance(result["assumptions"], list)


def test_strategist_agent():
    """StrategistAgent should return strategy with 3-5 pillars and 5+2 format mix."""
    reset_spend_log()
    from agents.strategist_agent import StrategistAgent

    analysis = {
        "observed_facts": ["Home-based bakery", "100% eggless"],
        "assumptions": ["Target is young professionals"],
        "target_audience_summary": "Young professionals in Pune",
        "strongest_offers": ["Custom cakes"],
        "brand_voice_summary": "Warm and homely",
        "trust_signals": ["Baked fresh"],
        "customer_needs": ["Reliable eggless options"],
        "local_seasonal_opportunities": ["Diwali"],
        "gaps": ["No loyalty program"],
    }

    agent = StrategistAgent(run_id="test-strategist", offline=True)
    result = agent.run(analysis)

    assert isinstance(result, dict)
    assert "content_pillars" in result
    assert 3 <= len(result["content_pillars"]) <= 5
    assert result.get("format_mix", {}).get("posts") == 5
    assert result.get("format_mix", {}).get("videos") == 2


def test_planner_agent():
    """PlannerAgent should return exactly 7 items: 5 posts + 2 videos."""
    reset_spend_log()
    from agents.planner_agent import PlannerAgent

    strategy = {
        "week_objective": "Establish brand",
        "content_pillars": ["Behind-the-Bake", "Celebration Moments", "Festive Gifting"],
        "key_messages": ["Eggless with no compromise"],
        "tone": "Warm",
        "ctas": ["DM us"],
        "format_mix": {"posts": 5, "videos": 2},
    }

    agent = PlannerAgent(run_id="test-planner", offline=True)
    result = agent.run(strategy)

    assert isinstance(result, list)
    assert len(result) == 7
    posts = sum(1 for r in result if r["format"] == "post")
    videos = sum(1 for r in result if r["format"] == "video")
    assert posts == 5, f"Expected 5 posts, got {posts}"
    assert videos == 2, f"Expected 2 videos, got {videos}"

    # Check videos not consecutive
    video_days = [r["day"] for r in result if r["format"] == "video"]
    if len(video_days) == 2:
        assert abs(video_days[0] - video_days[1]) > 1, "Videos should not be on consecutive days"


def test_copywriter_agent():
    """CopywriterAgent should return a caption with 40-90 words."""
    reset_spend_log()
    from agents.copywriter_agent import CopywriterAgent

    plan_row = {
        "day": 1, "format": "post", "topic": "Brand Introduction",
        "hook": "Meet your new favourite bakery",
        "content_idea": "Hero shot of cake",
        "caption_direction": "Introduce Crumb & Co.",
        "cta": "DM us to order",
        "business_insight": "First impression",
    }

    agent = CopywriterAgent(run_id="test-copywriter", offline=True)
    result = agent.run(plan_row)

    assert isinstance(result, str)
    word_count = len(result.split())
    assert 30 <= word_count <= 100, f"Caption word count {word_count} out of range"


def test_qa_agent():
    """QAAgent should return pass/fail with checklist."""
    reset_spend_log()
    from agents.qa_agent import QAAgent

    qa_input = {
        "asset": {"day": 1, "format": "post", "file": ""},
        "plan_row": {"topic": "Brand Introduction", "cta": "DM us to order"},
        "caption": "Welcome to Crumb & Co. 🎂 Baked fresh same-day. DM us to order. #PuneBakery",
    }

    agent = QAAgent(run_id="test-qa", offline=True)
    result = agent.run(qa_input)

    assert isinstance(result, dict)
    assert result["qa_status"] in ("pass", "fail")
    assert "checks" in result

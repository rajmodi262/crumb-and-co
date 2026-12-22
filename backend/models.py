"""Pydantic models matching the Section 6 shared state contract exactly.

Every field in memory/short_term.json has a corresponding Pydantic model here.
These models are used by both the backend API and the agent orchestrator.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

# ── Enums ──────────────────────────────────────────────────────────────

class ContentFormat(str, Enum):
    POST = "post"
    VIDEO = "video"


class QAStatus(str, Enum):
    PENDING = "pending"
    PASS = "pass"
    FAIL = "fail"


class HITLStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class RunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_HITL = "awaiting_hitl"
    COMPLETED = "completed"
    FAILED = "failed"


class HITLAction(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"


# ── Business Models ────────────────────────────────────────────────────

class Product(BaseModel):
    name: str
    size: Optional[str] = None
    variant: Optional[str] = None
    contents: Optional[str] = None
    price_range: str


class Business(BaseModel):
    name: str = "Crumb & Co."
    category: str = "Home-based artisan eggless bakery"
    location: str = "Pune, Maharashtra, India"
    products: list[Product] = []
    target_customers: dict[str, str] = {}
    tone: str = ""
    commercial_goal: str = ""
    brand_colors: list[str] = []
    brand_fonts: dict[str, str] = {}
    brand_voice_rules: list[str] = []


# ── Source Pack Models ─────────────────────────────────────────────────

class Offer(BaseModel):
    name: str
    price_inr: int
    description: str


class BusinessFacts(BaseModel):
    observed: list[str] = []
    notes: str = ""


class SourcePack(BaseModel):
    website_copy: str = ""
    bio: str = ""
    offers: list[Offer] = []
    sample_captions: list[str] = []
    business_facts: BusinessFacts = BusinessFacts()


# ── Analysis Models ────────────────────────────────────────────────────

class Analysis(BaseModel):
    observed_facts: list[str] = []
    assumptions: list[str] = []
    target_audience_summary: str = ""
    strongest_offers: list[str] = []
    brand_voice_summary: str = ""
    trust_signals: list[str] = []
    customer_needs: list[str] = []
    local_seasonal_opportunities: list[str] = []
    gaps: list[str] = []


# ── Strategy Models ────────────────────────────────────────────────────

class FormatMix(BaseModel):
    posts: int = 5
    videos: int = 2


class Strategy(BaseModel):
    week_objective: str = ""
    target_audience: str = ""
    content_pillars: list[str] = []
    key_messages: list[str] = []
    tone: str = ""
    ctas: list[str] = []
    format_mix: FormatMix = FormatMix()
    reasoning: str = ""


# ── Content Plan Models ────────────────────────────────────────────────

class ContentPlanItem(BaseModel):
    day: int
    date: str
    format: ContentFormat
    topic: str
    hook: str
    content_idea: str
    caption_direction: str
    cta: str
    business_insight: str


# ── Asset Models ───────────────────────────────────────────────────────

class Asset(BaseModel):
    day: int
    format: ContentFormat
    file: str = ""
    caption_file: str = ""
    caption_text: str = ""
    qa_status: QAStatus = QAStatus.PENDING
    qa_notes: str = ""


# ── Spend Models ───────────────────────────────────────────────────────

class SpendLineItem(BaseModel):
    tool: str
    purpose: str
    cost_inr: float = 0.0


class Spend(BaseModel):
    total_inr: float = 0.0
    cap_inr: int = 0
    line_items: list[SpendLineItem] = []


# ── HITL Models ────────────────────────────────────────────────────────

class HITLGate(BaseModel):
    status: HITLStatus = HITLStatus.PENDING
    feedback: Optional[str] = None


class HITLState(BaseModel):
    after_analysis: HITLGate = HITLGate()
    after_strategy: HITLGate = HITLGate()
    before_generation: HITLGate = HITLGate()


# ── Full Run State ─────────────────────────────────────────────────────

class RunState(BaseModel):
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    status: RunStatus = RunStatus.PENDING
    business: Optional[Business] = None
    source_pack: Optional[SourcePack] = None
    analysis: Optional[Analysis] = None
    strategy: Optional[Strategy] = None
    content_plan: list[ContentPlanItem] = []
    assets: list[Asset] = []
    spend: Spend = Spend()
    hitl: HITLState = HITLState()


# ── API Request/Response Models ────────────────────────────────────────

class StartRunRequest(BaseModel):
    auto_approve: bool = False
    offline: bool = False
    # Real-business mode: scrape these PUBLIC sources instead of the
    # synthetic profile (no login, no paid API — per the brief)
    website_url: Optional[str] = None
    instagram_handle: Optional[str] = None


class StartRunResponse(BaseModel):
    run_id: str
    status: str = "started"


class HITLRequest(BaseModel):
    action: HITLAction
    feedback: Optional[str] = None


class HITLResponse(BaseModel):
    run_id: str
    gate: str
    status: str


class RunListItem(BaseModel):
    run_id: str
    started_at: str
    status: str
    spend_total: float = 0.0


class HealthResponse(BaseModel):
    status: str = "healthy"
    version: str = "1.0.0"


class TraceEvent(BaseModel):
    ts: str
    run_id: str
    agent: str
    action: str
    input_summary: str = ""
    output_summary: str = ""
    status: str = "success"
    attempt: int = 1
    cost_inr: float = 0.0
    duration_ms: int = 0

"""Real generative AI video clips via Hugging Face Inference Providers.

Uses Wan-AI/Wan2.2-TI2V-5B on the fal-ai provider, routed through the user's
free Hugging Face monthly inference credits (no billing account attached —
when credits are exhausted the call simply fails and the caller falls back
to the cinematic Ken Burns assembler, keeping the run at ₹0).
"""

import os
import time

from tools.cost_tracker import record
from tools.env_loader import load_env
from tools.trace_logger import log_event

_T2V_MODEL = "Wan-AI/Wan2.2-TI2V-5B"


def generate_ai_video_clip(
    prompt: str,
    output_path: str,
    run_id: str = "",
    agent_name: str = "VideoAgent",
) -> str:
    """Generate a short real AI video clip (~3-5s, landscape) for a storyboard beat.

    Raises RuntimeError on any failure (missing token, exhausted credits,
    network error) so the caller can fall back to still-image assembly.
    """
    start_ms = int(time.time() * 1000)

    load_env()
    token = os.environ.get("HF_TOKEN", "")
    if not token:
        raise RuntimeError("No HF_TOKEN set — real-video tier unavailable")

    try:
        from huggingface_hub import InferenceClient
    except ImportError:
        raise RuntimeError("huggingface_hub not installed — real-video tier unavailable")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    try:
        client = InferenceClient(provider="fal-ai", api_key=token)
        video_bytes = client.text_to_video(prompt, model=_T2V_MODEL)
    except Exception as e:
        raise RuntimeError(f"text_to_video failed (likely free credits exhausted): {str(e)[:200]}")

    if not video_bytes or len(video_bytes) < 10_000:
        raise RuntimeError(f"text_to_video returned {len(video_bytes or b'')} bytes")

    with open(output_path, "wb") as f:
        f.write(video_bytes)

    # Routed through HF free monthly inference credits — no billing account,
    # no out-of-pocket cost. Recorded at ₹0 like every other free tier.
    record("hf_free_credit_t2v", f"ai_video_clip: {prompt[:50]}", 0.0)

    duration_ms = int(time.time() * 1000) - start_ms
    log_event(
        run_id=run_id, agent=agent_name,
        action="ai_video_clip",
        input_summary=prompt[:200],
        output_summary=f"Real AI video clip → {output_path} ({len(video_bytes)//1024} KB)",
        status="success",
        duration_ms=duration_ms,
        extra={"provider": "fal-ai via HF free credits", "model": _T2V_MODEL, "cost_inr": 0},
    )
    return output_path

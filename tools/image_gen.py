"""Image generation with a three-tier free provider chain.

Tier 1: Pollinations.ai (free, keyless, FLUX-quality, exact dimensions)
Tier 2: Hugging Face Inference — stable-diffusion-3-medium (free token, no billing)
Tier 3: Local Pillow template generator (brand colors, geometric patterns — always works)
Brand overlay applied via Pillow regardless of source.
"""

import hashlib
import json
import os
import random
import time
from typing import TYPE_CHECKING, Optional

from tools.cost_tracker import check_budget, record
from tools.trace_logger import log_event

if TYPE_CHECKING:
    from PIL import ImageDraw, ImageFont

# Brand colors from config
BRAND_COLORS = {
    "cocoa_brown": (123, 75, 42),    # #7B4B2A
    "cream": (244, 231, 216),         # #F4E7D8
    "caramel": (232, 168, 124),       # #E8A87C
    "white": (255, 255, 255),         # #FFFFFF
}


def generate_image(
    prompt: str,
    output_path: str,
    size: str = "1080x1350",
    style_guide: Optional[dict] = None,
    run_id: str = "",
    agent_name: str = "VisualAgent",
    offline: bool = False,
    add_brand_overlay: bool = True,
    overlay_text: str = "",
    variation: str = "",
) -> str:
    """Generate an image using the fallback chain: Pollinations → Pillow.

    Args:
        prompt: Image generation prompt
        output_path: Where to save the final image
        size: Image dimensions as "WxH"
        style_guide: Brand style overrides
        run_id: Current run ID
        agent_name: Calling agent name
        offline: If True, skip network providers
        add_brand_overlay: Whether to apply brand overlay
        overlay_text: Text to overlay on the image
        variation: Extra seed salt (e.g. run_id) — different value → fresh
            imagery for the same prompt; empty → deterministic per prompt

    Returns:
        Path to the generated image
    """
    start_ms = int(time.time() * 1000)
    width, height = _parse_size(size)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    # Always check budget (must be 0)
    check_budget(0.0)

    provider_used = "unknown"

    if not offline:
        try:
            _generate_pollinations(prompt, output_path, width, height, variation)
            provider_used = "pollinations"
            record("pollinations_ai", f"image_gen: {prompt[:50]}", 0.0)
        except Exception as e:
            log_event(
                run_id=run_id, agent=agent_name,
                action="image_gen_pollinations_fail",
                status="fallback",
                output_summary=f"Pollinations failed: {str(e)[:200]}, trying Hugging Face",
            )
            try:
                _generate_huggingface(prompt, output_path, width, height)
                provider_used = "huggingface_sd3"
                record("huggingface_inference", f"image_gen: {prompt[:50]}", 0.0)
            except Exception as e2:
                log_event(
                    run_id=run_id, agent=agent_name,
                    action="image_gen_hf_fail",
                    status="fallback",
                    output_summary=f"Hugging Face failed: {str(e2)[:200]}, using Pillow",
                )
                _generate_pillow(prompt, output_path, width, height, overlay_text, variation)
                provider_used = "local_pillow"
                record("local_pillow", f"image_gen_fallback: {prompt[:50]}", 0.0)
    else:
        _generate_pillow(prompt, output_path, width, height, overlay_text, variation)
        provider_used = "local_pillow"
        record("local_pillow", f"image_gen_offline: {prompt[:50]}", 0.0)

    # Apply brand overlay regardless of source
    if add_brand_overlay:
        _apply_brand_overlay(output_path, overlay_text)

    duration_ms = int(time.time() * 1000) - start_ms
    log_event(
        run_id=run_id, agent=agent_name,
        action="image_generate",
        input_summary=prompt[:200],
        output_summary=f"Saved to {output_path}",
        status="success",
        duration_ms=duration_ms,
        extra={"provider": provider_used, "size": size, "cost_inr": 0},
    )

    return output_path


def _parse_size(size: str) -> tuple[int, int]:
    """Parse 'WxH' string into (width, height) tuple."""
    parts = size.lower().split("x")
    return int(parts[0]), int(parts[1])


# Free image APIs rate-limit aggressively when a pipeline fires 13+ requests
# back-to-back. A minimum spacing between calls plus in-provider retries keeps
# the free tiers happy so the run doesn't silently degrade to Pillow templates.
_MIN_REQUEST_SPACING_S = 4.0
_last_request_ts = 0.0


def _throttle() -> None:
    """Enforce a polite minimum gap between outbound image requests."""
    global _last_request_ts
    elapsed = time.time() - _last_request_ts
    if elapsed < _MIN_REQUEST_SPACING_S:
        time.sleep(_MIN_REQUEST_SPACING_S - elapsed)
    _last_request_ts = time.time()


def _generate_pollinations(
    prompt: str, output_path: str, width: int, height: int, variation: str = ""
) -> None:
    """Download image from Pollinations.ai free API (3 attempts with backoff)."""
    import urllib.error
    import urllib.parse
    import urllib.request

    # Pollinations.ai free image API — no key, no billing. The seed derives
    # from prompt + variation salt: same run regenerates identically, but a
    # new run (new run_id) produces fresh imagery for every trigger.
    seed = int(hashlib.md5(f"{prompt}|{variation}".encode()).hexdigest()[:8], 16) % 100000
    encoded_prompt = urllib.parse.quote(prompt)
    url = (
        f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        f"?width={width}&height={height}&nologo=true&seed={seed}"
    )

    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (CrumbAndCo-Pipeline/1.0)"})

    last_error: Exception = RuntimeError("no attempts made")
    for attempt, delay_after_fail in enumerate([6, 15, 0], start=1):
        _throttle()
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                image_data = resp.read()
                if len(image_data) < 1000:
                    raise ValueError("Image too small, likely an error response")
                with open(output_path, "wb") as f:
                    f.write(image_data)
            _normalize_image(output_path, width, height)
            return
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as e:
            last_error = e
            if delay_after_fail:
                time.sleep(delay_after_fail)
    raise RuntimeError(f"Pollinations API failed after 3 attempts: {last_error}")


def _generate_huggingface(prompt: str, output_path: str, width: int, height: int) -> None:
    """Generate an image via the Hugging Face Inference API (free token tier).

    Uses stable-diffusion-3-medium on the hf-inference provider. SD3 works
    best at ~1MP with multiple-of-64 dimensions, so we request a close
    aspect-ratio match and resize to the exact target afterwards.
    """
    import urllib.error
    import urllib.request

    from tools.env_loader import load_env

    load_env()
    token = os.environ.get("HF_TOKEN", "")
    if not token:
        raise RuntimeError("No HF_TOKEN set — skipping Hugging Face tier")

    # Closest multiple-of-64 request size for the target aspect ratio
    if height >= width:  # portrait (posts 1080x1350, video frames 1080x1920)
        if height / width > 1.4:
            req_w, req_h = 832, 1216
        else:
            req_w, req_h = 832, 1024
    else:
        req_w, req_h = 1216, 832

    url = "https://router.huggingface.co/hf-inference/models/stabilityai/stable-diffusion-3-medium-diffusers"
    payload = json.dumps({
        "inputs": prompt,
        "parameters": {"width": req_w, "height": req_h},
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )

    last_error: Exception = RuntimeError("no attempts made")
    for attempt, delay_after_fail in enumerate([25, 0], start=1):
        _throttle()
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                image_data = resp.read()
                content_type = resp.headers.get("Content-Type", "")
                if "image" not in content_type or len(image_data) < 1000:
                    raise ValueError(f"Unexpected response ({content_type}, {len(image_data)} bytes)")
                with open(output_path, "wb") as f:
                    f.write(image_data)
            _normalize_image(output_path, width, height)
            return
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as e:
            last_error = e
            if delay_after_fail:
                time.sleep(delay_after_fail)  # free tier rate-limit cool-off
    raise RuntimeError(f"Hugging Face inference failed after 2 attempts: {last_error}")


def _normalize_image(image_path: str, width: int, height: int) -> None:
    """Re-encode as PNG at the exact target size (center-crop to aspect, then resize)."""
    from PIL import Image

    img = Image.open(image_path).convert("RGB")
    src_w, src_h = img.size

    # Center-crop to the target aspect ratio
    target_ratio = width / height
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))

    img = img.resize((width, height), Image.Resampling.LANCZOS)
    img.save(image_path, "PNG", quality=95)


def _generate_pillow(
    prompt: str, output_path: str, width: int, height: int,
    overlay_text: str = "", variation: str = ""
) -> None:
    """Generate a branded image using Pillow — always available, works offline."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    # Seed from prompt for reproducibility
    seed = int(hashlib.md5(f"{prompt}|{variation}".encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)

    # Create base with brand gradient
    img = Image.new("RGB", (width, height), BRAND_COLORS["cream"])
    draw = ImageDraw.Draw(img)

    # Draw warm gradient background
    for y in range(height):
        ratio = y / height
        r = int(BRAND_COLORS["cream"][0] * (1 - ratio * 0.3) + BRAND_COLORS["caramel"][0] * ratio * 0.3)
        g = int(BRAND_COLORS["cream"][1] * (1 - ratio * 0.3) + BRAND_COLORS["caramel"][1] * ratio * 0.3)
        b = int(BRAND_COLORS["cream"][2] * (1 - ratio * 0.3) + BRAND_COLORS["caramel"][2] * ratio * 0.3)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Draw decorative geometric elements (circles, rounded shapes for bakery feel)
    for _ in range(rng.randint(5, 12)):
        cx = rng.randint(0, width)
        cy = rng.randint(0, height)
        radius = rng.randint(40, 200)
        color_key = rng.choice(["cocoa_brown", "caramel", "cream"])
        base_color = BRAND_COLORS[color_key]
        alpha_color = tuple(min(255, c + rng.randint(-20, 20)) for c in base_color)
        draw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            fill=alpha_color,
            outline=BRAND_COLORS["cocoa_brown"],
            width=2,
        )

    # Draw subtle pattern lines
    for i in range(0, max(width, height), rng.randint(60, 120)):
        line_color = (*BRAND_COLORS["cocoa_brown"][:2], BRAND_COLORS["cocoa_brown"][2])
        draw.line([(i, 0), (0, i)], fill=line_color, width=1)

    # Add soft blur for depth
    img = img.filter(ImageFilter.GaussianBlur(radius=3))
    draw = ImageDraw.Draw(img)

    # Add brand name at bottom
    font_large: "ImageFont.FreeTypeFont | ImageFont.ImageFont"
    font_small: "ImageFont.FreeTypeFont | ImageFont.ImageFont"
    try:
        font_large = ImageFont.truetype("arial.ttf", max(36, width // 20))
        font_small = ImageFont.truetype("arial.ttf", max(20, width // 35))
    except (OSError, IOError):
        font_large = ImageFont.load_default()
        font_small = ImageFont.load_default()

    # Brand badge area at bottom
    badge_h = height // 6
    badge_y = height - badge_h
    draw.rectangle(
        [(0, badge_y), (width, height)],
        fill=(*BRAND_COLORS["cocoa_brown"], 200),
    )

    # Brand name
    from tools.brand_context import get_brand
    brand_text = get_brand()["name"]
    try:
        bbox = draw.textbbox((0, 0), brand_text, font=font_large)
        text_w = bbox[2] - bbox[0]
    except (AttributeError, TypeError):
        text_w = len(brand_text) * 20
    draw.text(
        ((width - text_w) // 2, badge_y + badge_h // 4),
        brand_text,
        fill=BRAND_COLORS["cream"],
        font=font_large,
    )

    # Tagline
    tagline = "Eggless Artisan Bakery • Pune"
    try:
        bbox = draw.textbbox((0, 0), tagline, font=font_small)
        tag_w = bbox[2] - bbox[0]
    except (AttributeError, TypeError):
        tag_w = len(tagline) * 12
    draw.text(
        ((width - tag_w) // 2, badge_y + badge_h // 2 + 10),
        tagline,
        fill=BRAND_COLORS["caramel"],
        font=font_small,
    )

    # Add prompt-derived content text in the main area
    if overlay_text:
        _draw_content_text(draw, overlay_text, width, height, badge_y, font_small)

    img.save(output_path, "PNG", quality=95)


def _draw_content_text(
    draw: "ImageDraw.ImageDraw", text: str, width: int, height: int,
    badge_y: int, font: "ImageFont.FreeTypeFont | ImageFont.ImageFont"
) -> None:
    """Draw content text in the main image area (above the brand badge)."""
    # Split text into lines
    max_chars = width // 15
    words = text.split()
    lines = []
    current_line = ""
    for word in words:
        if len(current_line) + len(word) + 1 <= max_chars:
            current_line = f"{current_line} {word}".strip()
        else:
            if current_line:
                lines.append(current_line)
            current_line = word
    if current_line:
        lines.append(current_line)

    # Draw centered text
    y_start = height // 4
    line_height = max(30, height // 25)
    for i, line in enumerate(lines[:6]):  # Max 6 lines
        try:
            bbox = draw.textbbox((0, 0), line, font=font)
            text_w = bbox[2] - bbox[0]
        except (AttributeError, TypeError):
            text_w = len(line) * 12
        x = (width - text_w) // 2
        y = y_start + i * line_height
        if y + line_height < badge_y:
            # Draw text shadow
            draw.text((x + 2, y + 2), line, fill=BRAND_COLORS["cocoa_brown"], font=font)
            draw.text((x, y), line, fill=BRAND_COLORS["white"], font=font)


def _apply_brand_overlay(image_path: str, overlay_text: str = "") -> None:
    """Apply brand color overlay and wordmark to any image.

    Applied regardless of whether the image came from Pollinations or Pillow.
    """
    try:
        from PIL import Image, ImageDraw, ImageFont

        img = Image.open(image_path).convert("RGB")
        width, height = img.size

        # Subtle warm tint overlay
        overlay = Image.new("RGB", (width, height), BRAND_COLORS["cream"])
        img = Image.blend(img, overlay, alpha=0.08)

        # Bottom brand strip
        draw = ImageDraw.Draw(img)
        strip_h = max(60, height // 15)
        strip_y = height - strip_h

        # Semi-transparent brown strip
        strip_rgb = BRAND_COLORS["cocoa_brown"]
        _pal = __import__("tools.brand_context", fromlist=["get_brand"]).get_brand().get("palette_rgb")
        if _pal and len(_pal) == 3:
            strip_rgb = (int(_pal[0]), int(_pal[1]), int(_pal[2]))
        strip = Image.new("RGBA", (width, strip_h), (*strip_rgb, 200))
        img.paste(
            Image.alpha_composite(
                Image.new("RGBA", (width, strip_h), (0, 0, 0, 0)),
                strip
            ).convert("RGB"),
            (0, strip_y),
        )

        draw = ImageDraw.Draw(img)
        font: "ImageFont.FreeTypeFont | ImageFont.ImageFont"
        try:
            font = ImageFont.truetype("arial.ttf", max(18, strip_h // 3))
        except (OSError, IOError):
            font = ImageFont.load_default()

        draw.text(
            (20, strip_y + strip_h // 4),
            __import__("tools.brand_context", fromlist=["get_brand"]).get_brand()["name"],
            fill=BRAND_COLORS["cream"],
            font=font,
        )

        img.save(image_path, "PNG", quality=95)

    except ImportError:
        # Pillow not available — skip overlay (image already exists)
        pass
    except Exception:
        # Don't fail the pipeline on overlay issues
        pass

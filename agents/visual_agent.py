"""VisualAgent — generates images for post-type content plan rows.

Input: plan row (dict) with format="post"
Output: path to generated image (1080x1350 PNG with brand overlay)
"""

import os
from typing import Any

from agents.base import BaseAgent
from tools.image_gen import generate_image
from tools.retry import retry_call


class VisualAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("VisualAgent", run_id, offline)

    def execute(self, input_data: Any) -> dict:
        """Generate an image for a post-type content plan row.

        Args:
            input_data: dict with "plan_row" and optionally "caption"

        Returns:
            dict with "image_path" and "day"
        """
        if isinstance(input_data, dict):
            plan_row = input_data.get("plan_row", input_data)
            caption = input_data.get("caption", "")
        else:
            plan_row = {}
            caption = ""

        day = plan_row.get("day", 1)
        topic = plan_row.get("topic", "Bakery content")
        hook = plan_row.get("hook", "")
        content_idea = plan_row.get("content_idea", "")

        # Build the image generation prompt
        prompt = self._build_prompt(topic, hook, content_idea)

        # Output path
        output_dir = str(self._project_root / f"outputs/assets/day_{day}_post")
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, "image.png")

        # Generate the image
        retry_call(
            generate_image,
            kwargs={
                "prompt": prompt,
                "output_path": output_path,
                "size": "1080x1350",
                "run_id": self.run_id,
                "agent_name": self.name,
                "offline": self.offline,
                "overlay_text": hook,
                "variation": self.run_id,
            },
            max_attempts=3,
            backoff_seconds=[1, 2, 4],
            agent_name=self.name,
            action_name="generate_post_image",
            run_id=self.run_id,
        )

        # Save caption to file
        if caption:
            caption_path = os.path.join(output_dir, "caption.txt")
            with open(caption_path, "w", encoding="utf-8") as f:
                f.write(caption)

        return {
            "image_path": output_path,
            "caption_path": os.path.join(output_dir, "caption.txt") if caption else "",
            "day": day,
        }

    # Five distinct art directions. Each run picks ONE (hashed from run_id) so
    # every trigger produces a completely different-looking campaign — not just
    # a re-rolled seed. All 7 assets within a run share the same direction for
    # visual consistency. Brand name is deliberately NOT in the prompt
    # (diffusion models render garbled text); branding comes from the overlay.
    STYLE_PACKS = [
        (
            "Editorial food photography, shot on 85mm lens, shallow depth of field, "
            "warm golden window light, soft natural shadows, cream and cocoa-brown "
            "palette, dark oak wood surface, Kinfolk magazine aesthetic"
        ),
        (
            "Moody low-key luxury food photography, dramatic chiaroscuro lighting, "
            "deep chocolate shadows, glints of gold, black marble surface, "
            "high-end patisserie advertising style"
        ),
        (
            "Festive celebration food photography, warm bokeh fairy lights in the "
            "background, rich saturated colors, marigold and diya accents, joyful "
            "abundant table setting"
        ),
        (
            "Minimal pastel studio food photography, soft diffused lightbox "
            "lighting, clean seamless blush-pink backdrop, modern product "
            "photography, floating composition, negative space"
        ),
        (
            "Rustic farmhouse kitchen lifestyle photography, bright natural "
            "daylight, linen textures, weathered wood, fresh flowers, homely "
            "cottagecore warmth"
        ),
    ]
    COMMON_SUFFIX = "photorealistic, highly detailed, appetizing, no text, no watermark, no logos, no people"

    def _style_suffix(self) -> str:
        """Pick this run's art direction from the run_id hash. In real-business
        mode the business's OWN extracted brand colors join the prompt so the
        posts visually match their identity."""
        import hashlib

        from tools.brand_context import get_brand, is_real_business

        idx = int(hashlib.md5(self.run_id.encode()).hexdigest()[:8], 16) % len(self.STYLE_PACKS)
        suffix = f"{self.STYLE_PACKS[idx]}, {self.COMMON_SUFFIX}"
        if is_real_business():
            names = get_brand().get("palette_names") or []
            if names:
                suffix = f"{suffix}, brand accent colors of {' and '.join(names[:2])}"
        return suffix

    # Per-run composition DNA — even when two runs draw the same style pack
    # and topic, the shot itself is framed completely differently, so every
    # trigger produces VISIBLY new imagery, never a near-identical re-roll.
    SHOT_VARIATIONS = [
        "overhead flat-lay composition",
        "45-degree angle close-up, shallow focus falloff",
        "side profile with dramatic layered depth",
        "extreme macro detail shot, textures filling the frame",
        "wide tablescape scene with props and negative space",
        "centered symmetrical hero composition",
        "off-center rule-of-thirds framing with airy copy space",
        "low angle looking up, monumental and majestic",
    ]

    def _shot_variation(self, topic: str) -> str:
        import hashlib
        idx = int(hashlib.md5(f"{self.run_id}|{topic}".encode()).hexdigest()[:8], 16) % len(self.SHOT_VARIATIONS)
        return self.SHOT_VARIATIONS[idx]

    def _build_prompt(self, topic: str, hook: str, content_idea: str) -> str:
        """Build a cinematic, editorial-grade image prompt from plan row details."""
        scene = self._scene_for_topic(topic, content_idea)
        return f"{scene} {self._shot_variation(topic)}. {self._style_suffix()}"

    def _scene_for_topic(self, topic: str, content_idea: str) -> str:
        """Pick a vivid, art-directed scene description for the plan topic."""
        topic_lower = topic.lower()

        if "cookie" in topic_lower:
            return (
                "Overhead flat lay of an open glass cookie jar tipped toward the camera, "
                "assorted butter cookies, double chocolate chip and oatmeal raisin cookies "
                "spilling out across the table, crumbs and chocolate shards scattered, "
                "a linen napkin in the corner."
            )
        if "diwali" in topic_lower or "gift" in topic_lower or "festive" in topic_lower:
            return (
                "An opened luxury dessert gifting box with fudgy brownies, golden cookies "
                "and mini dessert jars nestled in paper shreds, satin ribbon undone, "
                "glowing diyas and marigold petals softly blurred in the background, "
                "festive Diwali evening warmth."
            )
        if "eggless" in topic_lower or "trust" in topic_lower or "why" in topic_lower:
            return (
                "Still-life of honest baking ingredients — a bowl of flour, dark cocoa powder, "
                "vanilla pods, butter and a whisk — arranged like a painter's palette on marble, "
                "flour dust suspended in a beam of morning light."
            )
        if "weekend" in topic_lower or "treat" in topic_lower:
            return (
                "Cozy lifestyle scene of a dessert box on a coffee table beside a steaming "
                "cup of filter coffee, a soft knit blanket and an open book at the edge of frame, "
                "lazy weekend morning glow."
            )
        if "introduction" in topic_lower or "brand" in topic_lower:
            return (
                "Hero shot of a glossy eggless chocolate truffle cake on a ceramic cake stand, "
                "one slice cut revealing moist layers and molten ganache, cookies and mini "
                "dessert jars arranged around the base like a product family portrait."
            )
        if "cake" in topic_lower or "birthday" in topic_lower or "celebration" in topic_lower:
            return (
                "A custom celebration cake with silky cream frosting and chocolate drip, "
                "lit birthday candles casting a warm glow, confetti and ribbon curls on the "
                "table, a moment of anticipation before the first cut."
            )
        # Universal product mapper — real-business plans can feature ANY item
        product_scenes = {
            "croissant": "Golden laminated croissants stacked on a wire rack, flaky layers catching the light, one torn open showing the honeycomb interior.",
            "bread": "Rustic sourdough loaves with scored crusts on a floured wooden board, one sliced showing an open crumb.",
            "brownie": "A stack of fudgy brownies with crackly tops, one broken to reveal the gooey center, chocolate shards around.",
            "macaron": "A pastel tower of macarons on a marble stand, one split showing the filling.",
            "donut": "Glazed donuts arranged in a ring, glossy frosting and sprinkles, one bitten.",
            "coffee": "A latte with intricate leaf art beside a fresh pastry, steam rising in the window light.",
            "cheesecake": "A silky cheesecake slice pulled from the whole, berry compote cascading down.",
            "pastry": "An assortment of glossy French pastries on a tiered brass stand.",
            "muffin": "Rustic muffins with domed golden tops in a linen-lined basket.",
            "pie": "A lattice-topped pie with a slice lifted, filling gently spilling.",
            "tart": "A glossy fruit tart with jewel-like berries on crème pâtissière.",
            "pizza": "A wood-fired pizza with blistered crust, cheese pull mid-slice.",
            "ice cream": "Artisan ice-cream scoops in a ceramic bowl, textures glistening.",
            "cupcake": "Frosted cupcakes with towering swirls and delicate toppings.",
        }
        for keyword, scene in product_scenes.items():
            if keyword in topic_lower:
                return scene
        if content_idea:
            return f"{content_idea}."
        return (
            "A beautiful hero arrangement of the bakery's signature items "
            "on a rustic table."
        )

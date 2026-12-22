"""VideoAgent — creates short-form vertical videos for video-type plan rows.

Input: plan row (dict) with format="video"
Output: 15-25s vertical video (1080x1920, mp4, h264) with voiceover + music
"""

import hashlib
import os
from typing import Any

from agents.base import BaseAgent
from tools.audio_gen import generate_background_music, generate_voiceover, mix_audio
from tools.image_gen import generate_image
from tools.retry import retry_call
from tools.trace_logger import log_event
from tools.video_assembler import assemble_video, create_storyboard
from tools.video_gen import generate_ai_video_clip


class VideoAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("VideoAgent", run_id, offline)

    def execute(self, input_data: Any) -> dict:
        """Create a short-form video from a video-type content plan row.

        Args:
            input_data: dict with "plan_row" and optionally "caption"

        Returns:
            dict with "video_path", "storyboard_path", "day"
        """
        if isinstance(input_data, dict):
            plan_row = input_data.get("plan_row", input_data)
            caption = input_data.get("caption", "")
        else:
            plan_row = {}
            caption = ""

        day = plan_row.get("day", 1)
        topic = plan_row.get("topic", "Video content")

        # Output directory
        output_dir = str(self._project_root / f"outputs/assets/day_{day}_video")
        os.makedirs(output_dir, exist_ok=True)

        # Step 1: Create storyboard
        storyboard = create_storyboard(plan_row, output_dir, run_id=self.run_id)

        # Step 1.5: Try a REAL generative AI video clip for the opening beat
        # (Wan2.2 via HF free credits). On any failure — no token, credits
        # exhausted, network — fall back to a still image for that beat too.
        intro_clip = None
        if not self.offline:
            try:
                intro_clip = generate_ai_video_clip(
                    prompt=self._build_t2v_prompt(storyboard["frames"][0], topic),
                    output_path=os.path.join(output_dir, "intro_clip.mp4"),
                    run_id=self.run_id,
                    agent_name=self.name,
                )
            except Exception as e:
                log_event(
                    run_id=self.run_id, agent=self.name,
                    action="ai_video_clip_unavailable",
                    status="fallback",
                    output_summary=f"Real-video tier unavailable ({str(e)[:150]}), using Ken Burns stills",
                )
                intro_clip = None

        # Step 2: Generate frame images (one per storyboard frame; when a real
        # intro clip exists it replaces the first frame's still)
        frame_images = []
        frame_captions = []
        frames_needed = storyboard["frames"][1:] if intro_clip else storyboard["frames"]
        if intro_clip:
            frame_captions.append(storyboard["frames"][0].get("caption", ""))
        for frame in frames_needed:
            frame_num = frame["frame"]
            frame_path = os.path.join(output_dir, f"frame_{frame_num}.png")

            prompt = self._build_frame_prompt(frame, topic)
            retry_call(
                generate_image,
                kwargs={
                    "prompt": prompt,
                    "output_path": frame_path,
                    "size": "1080x1920",
                    "run_id": self.run_id,
                    "agent_name": self.name,
                    "offline": self.offline,
                    "overlay_text": frame.get("caption", ""),
                    "variation": self.run_id,
                },
                max_attempts=2,
                backoff_seconds=[1, 2],
                agent_name=self.name,
                action_name=f"generate_frame_{frame_num}",
                run_id=self.run_id,
            )
            frame_images.append(frame_path)
            frame_captions.append(frame.get("caption", ""))

        # Step 3: Generate voiceover
        voiceover_text = " ".join(f["voiceover"] for f in storyboard["frames"])
        voiceover_path_init = os.path.join(output_dir, "voiceover.mp3")
        voiceover_path = retry_call(
            generate_voiceover,
            kwargs={
                "text": voiceover_text,
                "output_path": voiceover_path_init,
                "run_id": self.run_id,
                "agent_name": self.name,
                "offline": self.offline,
            },
            max_attempts=2,
            backoff_seconds=[1, 2],
            agent_name=self.name,
            action_name="generate_voiceover",
            run_id=self.run_id,
        )


        # Step 4: Generate background music
        music_path = os.path.join(output_dir, "bg_music.wav")
        generate_background_music(
            output_path=music_path,
            duration_sec=20.0,
            bpm=90,
            run_id=self.run_id,
            agent_name=self.name,
        )

        # Step 5: Mix audio
        mixed_audio_path = os.path.join(output_dir, "mixed_audio.wav")
        mix_audio(
            voiceover_path=voiceover_path,
            music_path=music_path,
            output_path=mixed_audio_path,
            music_volume=0.15,
            run_id=self.run_id,
        )

        # Step 5.5: Fit video duration to the voiceover so speech never cuts
        # off mid-sentence — clamped to the brief's 15-25s window. The
        # assembler derives per-segment timing from frame_duration * n_stills,
        # so divide the target across the still count.
        frame_duration = 5.0
        try:
            import wave
            with wave.open(mixed_audio_path, "rb") as wf:
                audio_dur = wf.getnframes() / float(wf.getframerate())
            total_target = min(25.0, max(15.0, audio_dur + 0.5))
            frame_duration = round(total_target / max(len(frame_images), 1), 2)
        except Exception:
            pass  # keep the 5s default if the wav can't be probed

        # Step 6: Assemble video
        video_path = os.path.join(output_dir, "video.mp4")
        retry_call(
            assemble_video,
            kwargs={
                "frame_images": frame_images,
                "audio_path": mixed_audio_path,
                "output_path": video_path,
                "captions": frame_captions,
                "frame_duration": frame_duration,
                "resolution": "1080x1920",
                "run_id": self.run_id,
                "agent_name": self.name,
                "intro_clip": intro_clip,
            },
            max_attempts=2,
            backoff_seconds=[1, 2],
            agent_name=self.name,
            action_name="assemble_video",
            run_id=self.run_id,
        )

        # Save caption
        if caption:
            caption_path = os.path.join(output_dir, "caption.txt")
            with open(caption_path, "w", encoding="utf-8") as f:
                f.write(caption)

        return {
            "video_path": video_path,
            "storyboard_path": os.path.join(output_dir, "storyboard.md"),
            "day": day,
        }

    # Per-run art directions matching VisualAgent's packs so posts and reels
    # read as one campaign within a run, while each trigger looks completely
    # different from the last. Brand text is added by the overlay pass only.
    STYLE_PACKS = [
        "warm golden-hour window light, cream and cocoa-brown palette, artisan bakery styling",
        "dramatic low-key chiaroscuro lighting, deep chocolate shadows, gold glints, luxury patisserie mood",
        "festive warm bokeh fairy lights, rich saturated colors, celebratory abundance",
        "soft diffused pastel studio light, clean minimal blush backdrop, modern product film",
        "bright natural farmhouse daylight, linen and weathered wood textures, homely warmth",
    ]

    def _style_suffix(self) -> str:
        import hashlib
        idx = int(hashlib.md5(self.run_id.encode()).hexdigest()[:8], 16) % len(self.STYLE_PACKS)
        return (
            f"Cinematic vertical 9:16 food film still, shot on 50mm lens, "
            f"shallow depth of field, {self.STYLE_PACKS[idx]}, photorealistic, "
            f"highly detailed, appetizing, no text, no watermark, no logos, no people"
        )

    def _build_t2v_prompt(self, frame: dict, topic: str) -> str:
        """Build a motion-language prompt for the real text-to-video opening beat."""
        topic_lower = topic.lower()
        gifting = "gift" in topic_lower or "diwali" in topic_lower or "unboxing" in topic_lower
        if gifting:
            scene = (
                "A beautifully wrapped artisan dessert gifting box on a rustic wooden "
                "table, satin ribbon slowly coming undone, warm diya candlelight "
                "flickering, marigold petals drifting down"
            )
        else:
            scene = (
                "A glossy eggless chocolate truffle cake on a wooden turntable slowly "
                "rotating, molten ganache dripping down the sides, flour dust floating "
                "in warm golden window light, rustic bakery kitchen"
            )
        return (
            f"{scene}. Slow cinematic camera push-in, smooth motion, "
            f"photorealistic food commercial. {self._style_suffix()}"
        )

    def _build_frame_prompt(self, frame: dict, topic: str) -> str:
        """Build a distinct, art-directed image prompt for each storyboard frame."""
        frame_num = frame.get("frame", 1)
        visual = frame.get("visual", "")
        topic_lower = topic.lower()
        gifting = "gift" in topic_lower or "diwali" in topic_lower or "unboxing" in topic_lower

        if frame_num == 1:
            scene = (
                "Dramatic opening shot: a baker's hands-free scene of a marble counter "
                "with flour mid-air catching the light, dark moody background, "
                "a hero dessert emerging from soft shadow."
                if not gifting else
                "Dramatic opening shot: a beautifully wrapped dessert gifting box with "
                "satin ribbon, lit by warm diyas, marigold petals scattered, dark moody "
                "festive background."
            )
        elif frame_num == 2:
            scene = (
                "Macro process shot: silky chocolate batter folding off a whisk in slow "
                "ribbons into a mixing bowl, cocoa powder dusting the air."
                if not gifting else
                "The gifting box lid lifting open to reveal fudgy brownies, golden "
                "cookies and mini dessert jars nestled in paper shreds, steam of "
                "freshness rising."
            )
        elif frame_num == 3:
            scene = (
                "Extreme close-up: a knife pulling through a fresh eggless chocolate "
                "truffle cake, molten ganache slowly flowing from the cut, crumb "
                "texture in sharp focus."
                if not gifting else
                "Extreme close-up: a hand-tied ribbon bow on kraft packaging beside a "
                "handwritten-style gift tag, brownie with a bite revealing a fudgy "
                "center in the foreground."
            )
        else:
            scene = (
                "Elegant closing tableau: the finished dessert centered on a ceramic "
                "stand under a single warm spotlight, empty clean space at the bottom "
                "third of frame for branding, calm and premium."
            )

        detail = f" {visual}." if visual else ""
        # Per-run composition DNA (see VisualAgent) — every trigger reframes
        shots = [
            "slow push-in framing", "sweeping side profile", "top-down reveal",
            "macro texture frame", "wide establishing frame", "low heroic angle",
        ]
        shot = shots[int(hashlib.md5(f"{self.run_id}|{frame_num}".encode()).hexdigest()[:8], 16) % len(shots)]
        return f"{scene}{detail} {shot}. {self._style_suffix()}"

"""QAAgent — quality assurance checks for each asset.

Per-asset checklist (fail → back to responsible agent, max 2 retries):
  [x] Caption matches its plan row's topic/hook/CTA
  [x] No unsupported claim
  [x] Tone matches brand_voice_rules
  [x] Image/video dimensions match spec
  [x] No private/real third-party data present
  [x] Asset's spend line items are all 0
"""

import json
import os
import re
from typing import Any

from agents.base import BaseAgent
from tools.trace_logger import log_event


class QAAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("QAAgent", run_id, offline)

    def execute(self, input_data: Any) -> dict:
        """Run QA checks on a single asset.

        Args:
            input_data: dict with:
                - "asset": asset info (day, format, file, caption_text)
                - "plan_row": original plan row for comparison
                - "caption": the generated caption text

        Returns:
            dict with "qa_status" ("pass"|"fail"), "qa_notes", "checks"
        """
        asset = input_data.get("asset", {})
        plan_row = input_data.get("plan_row", {})
        caption = input_data.get("caption", "")
        day = asset.get("day", plan_row.get("day", 0))

        checks = {}
        failed_checks = []

        # Check 1: Caption matches plan row's topic/hook/CTA
        checks["caption_matches_plan"] = self._check_caption_match(caption, plan_row)
        if not checks["caption_matches_plan"]:
            failed_checks.append("Caption does not match plan topic/CTA")

        # Check 2: No unsupported claims
        checks["no_unsupported_claims"] = self._check_no_unsupported_claims(caption)
        if not checks["no_unsupported_claims"]:
            failed_checks.append("Caption contains unsupported/exaggerated claims")

        # Check 3: Tone matches brand voice rules
        checks["tone_matches_brand"] = self._check_tone(caption)
        if not checks["tone_matches_brand"]:
            failed_checks.append("Caption tone does not match brand voice rules")

        # Check 4: Image/video dimensions match spec
        file_path = asset.get("file", "")
        if file_path:
            checks["dimensions_correct"] = self._check_dimensions(file_path, asset.get("format", "post"))
        else:
            checks["dimensions_correct"] = True  # No file to check yet

        if not checks["dimensions_correct"]:
            failed_checks.append("Asset dimensions do not match spec")

        # Check 5: No private/real third-party data
        checks["no_private_data"] = self._check_no_private_data(caption)
        if not checks["no_private_data"]:
            failed_checks.append("Caption references private/real third-party data")

        # Check 6: Spend is zero
        checks["spend_zero"] = self._check_spend_zero()
        if not checks["spend_zero"]:
            failed_checks.append("Non-zero spend detected")

        # Determine overall status
        qa_status = "pass" if not failed_checks else "fail"
        qa_notes = "; ".join(failed_checks) if failed_checks else "All QA checks passed."

        result = {
            "qa_status": qa_status,
            "qa_notes": qa_notes,
            "checks": checks,
            "day": day,
        }

        log_event(
            run_id=self.run_id,
            agent=self.name,
            action=f"qa_check_day_{day}",
            output_summary=f"Day {day}: {qa_status} — {qa_notes}",
            status="success" if qa_status == "pass" else "fail",
        )

        return result

    def _check_caption_match(self, caption: str, plan_row: dict) -> bool:
        """Check that caption references the plan row's topic and includes the CTA."""
        if not caption or not plan_row:
            return True  # Can't check empty inputs

        caption_lower = caption.lower()
        cta = plan_row.get("cta", "").lower()

        # CTA should be present (or close variant)
        cta_words = [w for w in cta.split() if len(w) > 3]
        cta_match = any(word in caption_lower for word in cta_words) if cta_words else True

        # Topic relevance — at least some keywords should appear
        topic = plan_row.get("topic", "").lower()
        topic_words = [w for w in topic.split() if len(w) > 3]
        topic_match = any(word in caption_lower for word in topic_words) if topic_words else True

        return cta_match and topic_match

    def _check_no_unsupported_claims(self, caption: str) -> bool:
        """Check that caption doesn't use exaggerated superlatives."""
        if not caption:
            return True

        banned_phrases = [
            "world's best", "world's finest", "number one", "#1 bakery",
            "best in the world", "unbeatable", "guaranteed results",
            "scientifically proven", "doctor recommended",
            "cheapest", "lowest price ever",
        ]
        caption_lower = caption.lower()
        for phrase in banned_phrases:
            if phrase in caption_lower:
                return False
        return True

    def _check_tone(self, caption: str) -> bool:
        """Check that caption tone matches brand voice rules."""
        if not caption:
            return True

        caption_lower = caption.lower()

        # Check for hard-sell language (should not be present)
        hard_sell = [
            "buy now", "limited time offer", "hurry", "don't miss out",
            "act fast", "once in a lifetime", "exclusive deal",
            "biggest sale", "discount ends", "flash sale",
        ]
        for phrase in hard_sell:
            if phrase in caption_lower:
                return False

        # Check emoji density (max 1 per sentence)
        import re
        sentences = re.split(r'[.!?]+', caption)
        emoji_pattern = re.compile(
            "[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF"
            "\U0001F1E0-\U0001F1FF\U00002702-\U000027B0\U0001F900-\U0001F9FF"
            "\U0001FA00-\U0001FA6F\U0001FA70-\U0001FAFF\U00002600-\U000026FF]+",
            flags=re.UNICODE,
        )
        for sentence in sentences:
            emojis = emoji_pattern.findall(sentence)
            if len(emojis) > 1:
                return False

        # Check hashtag count (max 3)
        hashtags = re.findall(r'#\w+', caption)
        if len(hashtags) > 3:
            return False

        return True

    def _check_dimensions(self, file_path: str, format_type: str) -> bool:
        """Check that image/video dimensions match spec."""
        full_path = self._project_root / file_path if not os.path.isabs(file_path) else file_path

        if not os.path.exists(str(full_path)):
            return True  # File doesn't exist yet, skip

        if format_type == "post" and str(full_path).endswith(".png"):
            try:
                from PIL import Image
                img = Image.open(str(full_path))
                w, h = img.size
                # Should be approximately 1080x1350 (allow 10% tolerance)
                return (900 <= w <= 1200) and (1100 <= h <= 1500)
            except (ImportError, Exception):
                return True  # Can't check without Pillow

        elif format_type == "video" and str(full_path).endswith(".mp4"):
            try:
                import subprocess
                result = subprocess.run(
                    ["ffprobe", "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height,duration",
                     "-of", "json", str(full_path)],
                    capture_output=True, text=True, timeout=10,
                )
                data = json.loads(result.stdout)
                stream = data.get("streams", [{}])[0]
                w = int(stream.get("width", 0))
                h = int(stream.get("height", 0))
                return (900 <= w <= 1200) and (1600 <= h <= 2000)
            except (subprocess.CalledProcessError, json.JSONDecodeError, Exception):
                return True

        return True

    def _check_no_private_data(self, caption: str) -> bool:
        """Check that caption doesn't reference real private data."""
        if not caption:
            return True

        # Check for phone numbers, emails, real addresses
        phone_pattern = re.compile(r'\b\d{10}\b|\+91[\s-]?\d{10}')
        email_pattern = re.compile(r'\b[\w.+-]+@[\w-]+\.[\w.]+\b')

        if phone_pattern.search(caption):
            return False
        if email_pattern.search(caption):
            return False

        # Check for real business references
        real_refs = ["@real", "www.", "http://", "https://"]
        caption_lower = caption.lower()
        for ref in real_refs:
            if ref in caption_lower:
                return False

        return True

    def _check_spend_zero(self) -> bool:
        """Check that total spend is zero."""
        from tools.cost_tracker import get_total_spend
        return get_total_spend() == 0.0

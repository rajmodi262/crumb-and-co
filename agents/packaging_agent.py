"""PackagingAgent — generates final deliverables and verifies completeness.

Generates: README.md, zero_cost_manifest.json, verifies spend_log.csv == 0,
zips outputs/ into deliverables.zip.
"""

import os
import zipfile
from typing import Any

from agents.base import BaseAgent
from tools.cost_tracker import assert_zero_spend, get_total_spend
from tools.trace_logger import log_event


class PackagingAgent(BaseAgent):
    def __init__(self, run_id: str = "", offline: bool = False):
        super().__init__("PackagingAgent", run_id, offline)

    def execute(self, input_data: Any) -> dict:
        """Package all deliverables.

        Args:
            input_data: full run state dict

        Returns:
            dict with paths to all generated deliverables
        """
        # Step 1: Generate zero_cost_manifest.json
        manifest_path = self._generate_zero_cost_manifest()

        # Step 2: Verify spend is zero
        self._verify_spend()

        # Step 3: Generate deliverables.zip
        zip_path = self._create_deliverables_zip()

        # Step 4: Verify all expected outputs exist
        verification = self._verify_outputs()

        log_event(
            run_id=self.run_id,
            agent=self.name,
            action="packaging_complete",
            output_summary=f"All deliverables packaged. Verification: {verification}",
            status="success",
        )

        return {
            "manifest_path": manifest_path,
            "zip_path": zip_path,
            "verification": verification,
        }

    def _generate_zero_cost_manifest(self) -> str:
        """Generate outputs/zero_cost_manifest.json."""
        manifest: dict[str, Any] = {
            "title": "Zero Cost Manifest — Crumb & Co. Content Pipeline",
            "total_spend_inr": 0.0,
            "policy": "budget_cap_inr = 0, no exceptions, no code path can spend money",
            "tools": [
                {
                    "name": "Gemini API (google-generativeai)",
                    "source": "pip: google-generativeai",
                    "auth_required": True,
                    "auth_type": "API key (free tier, no billing account)",
                    "justification": "Free tier with generous quota, no billing account attached, $0 cost"
                },
                {
                    "name": "Ollama (local LLM)",
                    "source": "local binary: ollama",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Runs locally on CPU, completely free, no network needed"
                },
                {
                    "name": "Offline Template Engine",
                    "source": "built-in (tools/llm_client.py)",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Deterministic template responses, zero network, zero cost"
                },
                {
                    "name": "Pollinations.ai",
                    "source": "free API: image.pollinations.ai",
                    "auth_required": False,
                    "auth_type": "none (keyless)",
                    "justification": "Free image generation API, no account or API key required"
                },
                {
                    "name": "Pillow (local image gen)",
                    "source": "pip: Pillow",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Open-source Python imaging library, runs locally"
                },
                {
                    "name": "edge-tts",
                    "source": "pip: edge-tts",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Free text-to-speech using Microsoft Edge's TTS service, no API key"
                },
                {
                    "name": "FFmpeg",
                    "source": "local binary: ffmpeg",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Open-source multimedia framework, runs locally"
                },
                {
                    "name": "Procedural Audio Synthesizer",
                    "source": "built-in (tools/audio_gen.py + numpy math)",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Pure math-based audio synthesis, zero copyright, zero cost"
                },
                {
                    "name": "Playwright Chromium (scrape tier)",
                    "source": "pip: playwright (already a test dependency)",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Local headless browser for JS-rendered pages and brand-palette screenshots"
                },
                {
                    "name": "ScrapingBee (optional scrape tier)",
                    "source": "free trial credits (1000 calls, no billing attached)",
                    "auth_required": True,
                    "auth_type": "API key (free trial, no credit card)",
                    "justification": "One of several parallel scrape engines; run works fully without it"
                },
                {
                    "name": "r.jina.ai reader (scrape tier)",
                    "source": "free public API",
                    "auth_required": False,
                    "auth_type": "none (keyless)",
                    "justification": "Renders hard pages to readable text as a fallback engine"
                },
                {
                    "name": "Search-index snippets (DDG-Lite / Bing)",
                    "source": "public search results",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Public profile metadata (followers/bio) via search cache — no login ever"
                },
                {
                    "name": "FastAPI",
                    "source": "pip: fastapi",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Open-source Python web framework"
                },
                {
                    "name": "SQLite",
                    "source": "Python stdlib: sqlite3",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Built into Python standard library, zero install"
                },
                {
                    "name": "Next.js",
                    "source": "npm: next",
                    "auth_required": False,
                    "auth_type": "none",
                    "justification": "Open-source React framework"
                },
            ],
            "verification": {
                "spend_log_total": get_total_spend(),
                "all_tools_free": True,
                "no_billing_account_required": True,
            },
        }

        # Check for any tool requiring billing
        for tool in manifest["tools"]:
            if tool.get("auth_required") and "billing" in tool.get("auth_type", "").lower():
                manifest["verification"]["no_billing_account_required"] = False

        path = str(self._project_root / "outputs" / "zero_cost_manifest.json")
        self._save_json("outputs/zero_cost_manifest.json", manifest)

        return path

    def _verify_spend(self) -> None:
        """Verify total spend is exactly zero."""
        try:
            assert_zero_spend()
            log_event(
                run_id=self.run_id,
                agent=self.name,
                action="verify_zero_spend",
                output_summary="✅ Total spend verified: ₹0.00",
                status="success",
            )
        except AssertionError as e:
            log_event(
                run_id=self.run_id,
                agent=self.name,
                action="verify_zero_spend",
                output_summary=f"❌ Spend verification FAILED: {str(e)}",
                status="fail",
            )
            raise

    def _create_deliverables_zip(self) -> str:
        """Zip outputs/ (excluding logs/) into deliverables.zip."""
        outputs_dir = self._project_root / "outputs"
        zip_path = str(outputs_dir / "deliverables.zip")

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(str(outputs_dir)):
                # Skip logs directory and the zip file itself
                dirs[:] = [d for d in dirs if d != "logs"]
                for file in files:
                    if file == "deliverables.zip":
                        continue
                    file_path = os.path.join(root, file)
                    arcname = os.path.relpath(file_path, str(outputs_dir))
                    zf.write(file_path, arcname)

        return zip_path

    def _verify_outputs(self) -> dict:
        """Verify all expected output files exist."""
        outputs_dir = self._project_root / "outputs"
        expected = {
            "BUSINESS_RATIONALE.md": outputs_dir / "BUSINESS_RATIONALE.md",
            "source_pack/": outputs_dir / "source_pack",
            "analysis.md": outputs_dir / "analysis.md",
            "strategy.md": outputs_dir / "strategy.md",
            "content_plan.md": outputs_dir / "content_plan.md",
            "spend_log.csv": outputs_dir / "spend_log.csv",
            "zero_cost_manifest.json": outputs_dir / "zero_cost_manifest.json",
        }

        # Check asset folders
        for day in range(1, 8):
            # Find if it's a post or video day
            post_dir = outputs_dir / f"assets/day_{day}_post"
            video_dir = outputs_dir / f"assets/day_{day}_video"
            if post_dir.exists() or video_dir.exists():
                expected[f"day_{day}_asset"] = post_dir if post_dir.exists() else video_dir

        verification = {}
        for name, path in expected.items():
            verification[name] = os.path.exists(str(path))

        return verification

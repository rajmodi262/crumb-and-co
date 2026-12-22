"""Shared test configuration.

Redirects the spend log and trace log to a temp directory for the entire
test session, so running the suite never truncates the production
outputs/spend_log.csv or logs/trace.jsonl written by real pipeline runs.
"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

_TEST_ARTIFACT_DIR = Path(tempfile.mkdtemp(prefix="crumb_test_"))
os.environ.setdefault("CRUMB_OUTPUTS_DIR", str(_TEST_ARTIFACT_DIR / "outputs"))
os.environ.setdefault("CRUMB_LOG_DIR", str(_TEST_ARTIFACT_DIR / "logs"))

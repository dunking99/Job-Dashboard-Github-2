"""Tests never send anything to the AI service: every unknown wording comes back as "none"."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["AI_DB"] = str(Path(tempfile.mkdtemp()) / "ai_test.sqlite")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai"))
import ai_client  # noqa: E402

ai_client.set_fake(lambda prompt, system: '{"type": "none"}')

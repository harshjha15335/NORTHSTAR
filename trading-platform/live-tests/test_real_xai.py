"""Outside backend/tests so default tests never consume quota or override live config."""

import importlib.util
import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_PROVIDER_TESTS") != "1",
    reason="Opt-in external API request: RUN_LIVE_PROVIDER_TESTS=1 required",
)


def test_real_xai_minimal_structured_output():
    path = Path(__file__).resolve().parents[1] / "scripts" / "verify_real_xai.py"
    spec = importlib.util.spec_from_file_location("verify_real_xai", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = module.verify()
    assert report["status"] == "passed", report

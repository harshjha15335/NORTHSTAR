"""Explicit, offline Phase 3 contract regression; outside default collection."""
import os
import sys
import tempfile
from pathlib import Path

import schemathesis
from hypothesis import settings
from schemathesis.checks import not_a_server_error
from schemathesis.specs.openapi.checks import (
    content_type_conformance,
    response_headers_conformance,
    response_schema_conformance,
    status_code_conformance,
)

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tempfile.mkdtemp(prefix="northstar-contract-")) / "test.db")
os.environ["DATA_MODE"] = "mock"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["ENABLE_LIVE_TRADING"] = "false"

from app.main import app
from app import database

database.initialize()
schema = schemathesis.openapi.from_asgi("/openapi.json", app).include(
    path_regex=r"^/api/(backtests/run|research/\{symbol\}/analyze|proposals/\{proposal_id\}/approve)$"
)


@schema.parametrize()
@settings(max_examples=30, deadline=None, derandomize=True)
def test_phase3_contract(case):
    # Dynamic allowlists and cross-field date/price rules intentionally return
    # documented 400s. This probe checks response contracts and server failures;
    # dedicated API tests check semantic acceptance and rejection behavior.
    case.call_and_validate(checks=(
        not_a_server_error, status_code_conformance, content_type_conformance,
        response_headers_conformance, response_schema_conformance,
    ))

"""Start the real API against a disposable database for browser integration tests."""
import os
from pathlib import Path
import sys
import tempfile

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tempfile.mkdtemp(prefix="paper-terminal-e2e-")) / "test.db")
os.environ["DATA_MODE"] = "mock"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["ENABLE_LIVE_TRADING"] = "false"

import uvicorn

uvicorn.run("app.main:app", host="127.0.0.1", port=8010)

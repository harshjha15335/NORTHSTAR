import os
import pytest

os.environ["DATA_MODE"] = "mock"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["XAI_BASE_URL"] = "https://api.x.ai/v1"
os.environ["XAI_MODEL"] = "grok-4.7"
os.environ["BROKER_PROVIDER"] = "paper"
os.environ["ENABLE_LIVE_TRADING"] = "false"

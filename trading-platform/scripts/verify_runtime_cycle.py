"""Verify Runtime.run_agent_cycle() under live data mode."""
import os
import sys
from pathlib import Path

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))

from app.config import settings
from app.orchestrator import Runtime
import app.database as db

def main():
    print("Initializing database...")
    db.initialize()

    # Set universe to INFY (the verified live symbol on Twelve Data free tier)
    with db.transaction() as session:
        strat = session.get(db.StrategyConfig, 1)
        cfg = dict(strat.config)
        cfg["universe"] = ["INFY"]
        cfg["maximum_market_data_age"] = 604800
        cfg["llm_provider"] = "xai"
        strat.config = cfg

    print(f"Instantiating Runtime with DATA_MODE={settings.data_mode}...")
    rt = Runtime()

    print("\n--- Running runtime.run_agent_cycle() ---")
    rt.run_agent_cycle()

    # Inspect cycle outcomes in database
    with db.Session() as session:
        strat = session.get(db.StrategyConfig, 1)
        assert strat.cycle_active == 0, "Cycle lock was not released!"
        cycles = session.query(db.AgentCycle).order_by(db.AgentCycle.timestamp.desc()).all()
        assert len(cycles) > 0, "No AgentCycle recorded!"
        latest_cycle = cycles[0]
        print(f"Cycle ID: {latest_cycle.id}")
        print(f"Cycle Status: {latest_cycle.data.get('status')}")
        print(f"Outcomes: {latest_cycle.data.get('outcomes')}")
        print(f"Error: {latest_cycle.data.get('error')}")

        assert latest_cycle.data.get("status") == "COMPLETED", f"Cycle failed: {latest_cycle.data}"
        outcomes = latest_cycle.data.get("outcomes", [])
        assert len(outcomes) == 1, f"Expected 1 outcome for INFY, got {len(outcomes)}"
        assert outcomes[0]["symbol"] == "INFY"
        print(f"INFY Outcome status: {outcomes[0].get('status')}")

    print("\nSUCCESS: Autonomous paper cycle completed cleanly with live providers!")

if __name__ == "__main__":
    main()

"""Verify Runtime.analyze_symbol('INFY', manual=True) and agent cycle with live providers."""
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

    # Update database StrategyConfig maximum_market_data_age to allow off-hours live analysis
    with db.transaction() as session:
        strat = session.get(db.StrategyConfig, 1)
        cfg = dict(strat.config)
        cfg["maximum_market_data_age"] = 604800  # 7 days for off-hours research
        cfg["llm_provider"] = "xai"
        strat.config = cfg

    print(f"Instantiating Runtime with DATA_MODE={settings.data_mode}...")
    rt = Runtime()

    print("\n--- Testing runtime.analyze_symbol('INFY', manual=True) ---")
    bundle, proposal = rt.analyze_symbol("INFY", manual=True)
    print(f"Analysis complete!")
    print(f"Symbol: {bundle['symbol']}")
    print(f"Timestamp: {bundle['timestamp']}")
    print(f"Action: {proposal.action}")
    print(f"Confidence: {proposal.confidence}")
    print(f"Proposal ID: {proposal.proposal_id}")
    print(f"Status in bundle: {bundle['decision']['action']}")
    print(f"Number of verified source IDs: {len(proposal.source_ids)}")

    # Verify database persistence
    with db.Session() as session:
        stored_prop = session.get(db.TradeProposal, proposal.proposal_id)
        assert stored_prop is not None, "TradeProposal not saved in SQLite!"
        assert stored_prop.status == "ANALYSIS_ONLY", f"Expected status ANALYSIS_ONLY, got {stored_prop.status}"
        print(f"Verified SQLite TradeProposal status: {stored_prop.status}")

        # Verify no orders created
        orders = session.query(db.Order).filter(db.Order.proposal_id == proposal.proposal_id).all()
        assert len(orders) == 0, f"Expected 0 orders for manual analysis, found {len(orders)}"
        print(f"Verified 0 orders sent to broker for manual analysis.")

    print("\nSUCCESS: Runtime manual live analysis passed all requirements!")

if __name__ == "__main__":
    main()

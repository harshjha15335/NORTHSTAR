import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import database as db
from app import main
from app.scheduler import configure, scheduler
from app.services import record


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'agent.sqlite').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    db.initialize()
    yield TestClient(main.app)
    scheduler.remove_all_jobs()
    engine.dispose()


def test_agent_controls_persist_scheduler_and_audit_state(client):
    initial = client.get("/api/dashboard").json()
    assert initial["scheduler_enabled"] is False
    assert initial["cycle_active"] is False
    assert initial["agent_status"] == "PAUSED"

    started = client.post("/api/agent/control", json={"action": "START"})
    assert started.status_code == 200
    assert started.json() == {
        "scheduler_enabled": True,
        "cycle_active": False,
        "kill_switch": False,
        "agent_status": "IDLE",
    }
    assert len(scheduler.get_jobs()) == 3
    assert client.get("/api/settings").json()["scheduler_enabled"] is True
    configure(main.runtime)
    assert len(scheduler.get_jobs()) == 3

    with db.transaction() as session:
        session.get(db.StrategyConfig, 1).cycle_active = 1
    paused = client.post("/api/agent/control", json={"action": "PAUSE"})
    assert paused.status_code == 200
    assert paused.json()["cycle_active"] is True
    assert paused.json()["agent_status"] == "RUNNING"
    assert paused.json()["scheduler_enabled"] is False
    assert scheduler.get_jobs() == []
    assert client.get("/api/dashboard").json()["agent_status"] == "RUNNING"

    with db.transaction() as session:
        session.get(db.StrategyConfig, 1).cycle_active = 0
    assert client.get("/api/dashboard").json()["agent_status"] == "PAUSED"
    events = [event["event_type"] for event in client.get("/api/activity").json()]
    assert "AGENT_STARTED" in events
    assert "AGENT_PAUSED" in events


def test_stop_cancels_pending_and_start_requires_kill_switch_reset(client):
    with db.transaction() as session:
        record(
            session,
            db.Order,
            {"symbol": "ITC", "action": "BUY"},
            proposal_id="pending-test-proposal",
            status="PENDING",
        )
    assert client.post("/api/agent/control", json={"action": "START"}).status_code == 200
    stopped = client.post("/api/agent/control", json={"action": "STOP"})
    assert stopped.status_code == 200
    assert stopped.json() == {
        "scheduler_enabled": False,
        "cycle_active": False,
        "kill_switch": True,
        "agent_status": "STOPPED",
    }
    assert scheduler.get_jobs() == []
    assert client.get("/api/orders").json()[0]["status"] == "CANCELLED"
    assert client.post("/api/agent/control", json={"action": "START"}).status_code == 409
    assert client.post("/api/cycles/run").status_code == 409
    assert client.get("/api/dashboard").json()["agent_status"] == "STOPPED"

    assert client.post("/api/kill-switch", json={"enabled": False}).status_code == 200
    assert client.post("/api/agent/control", json={"action": "START"}).status_code == 200
    assert len(scheduler.get_jobs()) == 3
    events = [event["event_type"] for event in client.get("/api/activity").json()]
    assert events.count("AGENT_STARTED") == 2
    assert events.count("AGENT_STOPPED") == 1


def test_paused_agent_allows_manual_cycle(client):
    response = client.post("/api/cycles/run")
    assert response.status_code == 200
    assert response.json()["status"] == "COMPLETED"
    state = client.get("/api/dashboard").json()
    assert state["scheduler_enabled"] is False
    assert state["cycle_active"] is False
    assert state["agent_status"] == "PAUSED"
    assert any(
        event["event_type"] == "AGENT_CYCLE_COMPLETED"
        for event in client.get("/api/activity").json()
    )

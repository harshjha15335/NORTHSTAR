from threading import RLock

from apscheduler.schedulers.background import BackgroundScheduler

from . import database as db
from .config import settings
from .market_hours import nse_session_open
from .schemas import StrategyConfig, now

scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
_configure_lock = RLock()


def should_skip(config, data_mode, at=None):
    """Skip live-data cycles outside NSE hours: orders would fail the session check anyway."""
    return config.trading_hours_only and data_mode == "live" and not nse_session_open(at or now())


def configure(runtime):
    with _configure_lock:
        scheduler.remove_all_jobs()
        with db.Session() as session:
            config = StrategyConfig.model_validate(session.get(db.StrategyConfig, 1).config)
        if not config.scheduler_enabled:
            return

        def monitor():
            with db.Session() as session:
                current = StrategyConfig.model_validate(session.get(db.StrategyConfig, 1).config)
            if should_skip(current, settings.data_mode):
                return
            try:
                runtime.run_agent_cycle()
            except ValueError:
                return  # Active cycle/kill switch already represented in server state.

        scheduler.add_job(
            monitor,
            "interval",
            minutes=config.scheduler_interval_minutes,
            id="portfolio_monitor",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=30,
        )
        scheduler.add_job(
            monitor,
            "cron",
            day_of_week="mon-fri",
            hour=9,
            minute=20,
            id="pre_market",
            max_instances=1,
        )
        scheduler.add_job(
            monitor,
            "cron",
            day_of_week="mon-fri",
            hour=15,
            minute=25,
            id="end_of_day",
            max_instances=1,
        )

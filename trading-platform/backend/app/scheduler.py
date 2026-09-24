from threading import RLock

from apscheduler.schedulers.background import BackgroundScheduler

from . import database as db
from .schemas import StrategyConfig

scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
_configure_lock = RLock()


def configure(runtime):
    with _configure_lock:
        scheduler.remove_all_jobs()
        with db.Session() as session:
            config = StrategyConfig.model_validate(session.get(db.StrategyConfig, 1).config)
        if not config.scheduler_enabled:
            return

        def monitor():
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
            minute=0,
            id="pre_market",
            max_instances=1,
        )
        scheduler.add_job(
            monitor,
            "cron",
            day_of_week="mon-fri",
            hour=15,
            minute=35,
            id="end_of_day",
            max_instances=1,
        )

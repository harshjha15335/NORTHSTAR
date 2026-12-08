"""NSE cash-market session hours and trading holidays (Asia/Kolkata).

Holidays come from app/data/nse_holidays.json, which must be kept current from NSE
circulars. Live quotes report the actual session state, and the risk engine's
market_session check blocks orders whenever the provider says the market is closed,
so this calendar only decides when scheduled cycles are worth running.
"""

import json
from datetime import date, datetime, time
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)
SESSION_CLOSE = time(15, 30)
HOLIDAY_FILE = Path(__file__).with_name("data") / "nse_holidays.json"


@cache
def nse_holidays() -> dict[date, str]:
    try:
        raw = json.loads(HOLIDAY_FILE.read_text(encoding="utf-8"))["holidays"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return {date.fromisoformat(day): name for day, name in raw.items()}


def nse_session_open(at: datetime) -> bool:
    local = at.astimezone(IST)
    return (
        local.weekday() < 5
        and local.date() not in nse_holidays()
        and SESSION_OPEN <= local.time() <= SESSION_CLOSE
    )

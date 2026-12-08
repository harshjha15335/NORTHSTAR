"""NSE cash-market session hours (Asia/Kolkata).

Exchange holidays are not modelled here; on a holiday the provider's quote reports
the session closed and the risk engine's market_session check blocks any order.
"""

from datetime import datetime, time
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)
SESSION_CLOSE = time(15, 30)


def nse_session_open(at: datetime) -> bool:
    local = at.astimezone(IST)
    return local.weekday() < 5 and SESSION_OPEN <= local.time() <= SESSION_CLOSE

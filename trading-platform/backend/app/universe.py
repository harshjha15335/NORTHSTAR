"""Supported NSE cash-equity symbols: the one place to add a stock.

The price is a MOCK synthetic level used only in mock data mode; it is not a market
observation. `news_names` are lower-case phrases that mark a news story as directly
about the company.
"""

from typing import NamedTuple


class Company(NamedTuple):
    name: str
    sector: str
    mock_price: str
    news_names: tuple[str, ...]


SUPPORTED = {
    "ITC": Company("ITC Limited", "Consumer staples", "420", ("itc",)),
    "TATAMOTORS": Company("Tata Motors", "Automotive", "450", ("tata motors",)),
    "HDFCLIFE": Company("HDFC Life Insurance", "Insurance", "680", ("hdfc life",)),
    "INFY": Company("Infosys", "Technology", "1550", ("infosys",)),
    "RELIANCE": Company("Reliance Industries", "Diversified", "1400", ("reliance industries",)),
    "TCS": Company("Tata Consultancy Services", "Technology", "3300", ("tata consultancy", "tcs")),
    "WIPRO": Company("Wipro", "Technology", "250", ("wipro",)),
    "HDFCBANK": Company("HDFC Bank", "Banking", "1000", ("hdfc bank",)),
    "ICICIBANK": Company("ICICI Bank", "Banking", "1400", ("icici bank",)),
    "SBIN": Company("State Bank of India", "Banking", "850", ("state bank of india", "sbi")),
    "AXISBANK": Company("Axis Bank", "Banking", "1150", ("axis bank",)),
    "BHARTIARTL": Company("Bharti Airtel", "Telecom", "1950", ("bharti airtel", "airtel")),
    "HINDUNILVR": Company("Hindustan Unilever", "Consumer staples", "2400", ("hindustan unilever", "hul")),
    "LT": Company("Larsen & Toubro", "Infrastructure", "3800", ("larsen & toubro", "larsen and toubro")),
    "SUNPHARMA": Company("Sun Pharmaceutical Industries", "Healthcare", "1700", ("sun pharma",)),
    "NTPC": Company("NTPC", "Utilities", "340", ("ntpc",)),
    "COALINDIA": Company("Coal India", "Energy", "390", ("coal india",)),
    "ONGC": Company("Oil and Natural Gas Corporation", "Energy", "240", ("ongc", "oil and natural gas")),
}

DEFAULT_UNIVERSE = ["ITC", "TATAMOTORS", "HDFCLIFE", "INFY", "RELIANCE"]

# (name, sector, mock price) tuples, the shape older modules index into.
COMPANIES = {symbol: (c.name, c.sector, c.mock_price) for symbol, c in SUPPORTED.items()}

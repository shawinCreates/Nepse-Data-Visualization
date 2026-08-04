from datetime import date
from pydantic import BaseModel


class Candle(BaseModel):
    time: date
    open: float
    high: float
    low: float
    close: float
    volume: int | None = None


class LatestQuote(BaseModel):
    symbol: str
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int | None = None
    turnover: float | None = None

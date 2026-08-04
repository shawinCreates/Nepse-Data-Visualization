from sqlalchemy import Column, Date, Float, String, BigInteger

from .database import Base


class DailyPrice(Base):
    __tablename__ = "ohlcv"

    symbol = Column(String, primary_key=True)
    date = Column(Date, primary_key=True)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    volume = Column(BigInteger)
    turnover = Column(Float)
    vwap = Column(Float)
    prev_close = Column(Float)
    transactions = Column(Float)
    avg_120_days = Column(Float)
    avg_180_days = Column(Float)
    week52_high = Column(Float)
    week52_low = Column(Float)

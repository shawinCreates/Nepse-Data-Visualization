import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import init_sqlite
from .poller import run_poller
from .routers import analysis
from .routers import candles
from .routers import live
from .routers import market
from .routers import orders
from .routers import patterns
from .routers import portfolio
from .routers import screener
from .routers import securities
from .routers import structure
from .routers import stocks


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_sqlite()
    poller_task = asyncio.create_task(run_poller())
    yield
    poller_task.cancel()
    try:
        await poller_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="NEPSE Market Data API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stocks.router)
app.include_router(candles.router)
app.include_router(market.router)
app.include_router(live.router)
app.include_router(portfolio.router)
app.include_router(orders.router)
app.include_router(analysis.router)
app.include_router(screener.router)
app.include_router(structure.router)
app.include_router(patterns.router)
app.include_router(securities.router)

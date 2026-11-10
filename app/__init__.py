import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.routes import ai, portfolio
from app.util import scheduler


@asynccontextmanager
async def lifespan(app):
    worker = asyncio.create_task(scheduler.run())  # de wachtrij voor de GPU-nodes, pakt na een herstart alles weer op
    yield
    worker.cancel()


app = FastAPI(title="Art Opdracht AI Backend", lifespan=lifespan)
app.include_router(portfolio.router)
app.include_router(ai.router)

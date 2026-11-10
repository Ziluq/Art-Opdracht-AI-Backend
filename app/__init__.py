import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.routes import ai, portfolio
from app.util import trainer


@asynccontextmanager
async def lifespan(app):
    poller = asyncio.create_task(trainer.run())  # houdt lopende trainingen bij, ook na een herstart
    yield
    poller.cancel()


app = FastAPI(title="Art Opdracht AI Backend", lifespan=lifespan)
app.include_router(portfolio.router)
app.include_router(ai.router)

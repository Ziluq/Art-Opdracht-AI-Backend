import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg import OperationalError

from app.routes import ai, auth, portfolio
from app.util import scheduler, store
from app.util.Database import Database


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bereid authenticatie voor en start de bestaande GPU-wachtrij."""
    database = Database()
    database.initialize()
    database.initialize_mfa()
    store.initialize()  # na de users-tabel: de andere tabellen verwijzen ernaar
    app.state.database = database

    worker = asyncio.create_task(scheduler.run())
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker


app = FastAPI(title="Art Opdracht AI Backend", lifespan=lifespan)
app.include_router(portfolio.router)
app.include_router(ai.router)
app.include_router(auth.router)


@app.exception_handler(OperationalError)
async def database_unavailable(request: Request, exc: OperationalError):
    """Meld een onbereikbare PostgreSQL-database zonder verbindingsdetails te lekken."""
    return JSONResponse(status_code=503, content={"detail": "Database niet bereikbaar"})

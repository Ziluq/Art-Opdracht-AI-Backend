from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg import OperationalError

from app.routes.auth import router
from app.util.Database import Database


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bereid bij het starten de database voor en maak de databasehelper beschikbaar voor routes."""
    db = Database()
    db.initialize()
    db.initialize_mfa()
    app.state.database = db
    yield


app = FastAPI(title="Art Opdracht AI Backend", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(OperationalError)
async def database_unavailable(request: Request, exc: OperationalError):
    """Geef bij een databaseverbindingsfout HTTP 503 terug zonder interne details te delen."""
    return JSONResponse(status_code=503, content={"detail": "Database niet bereikbaar"})

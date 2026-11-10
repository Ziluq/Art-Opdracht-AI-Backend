from fastapi import FastAPI

from app.routes import portfolio

app = FastAPI(title="Art Opdracht AI Backend")
app.include_router(portfolio.router)

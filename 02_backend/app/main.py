from fastapi import FastAPI

from app.routers import health

app = FastAPI(title="Jurix API")

app.include_router(health.router)

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routers import api, pages

APP_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Epic Collection Guide", version="0.1.0")
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
app.include_router(api.router, prefix="/api/v1", tags=["api"])
app.include_router(pages.router)  # HTML pages, no prefix


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}

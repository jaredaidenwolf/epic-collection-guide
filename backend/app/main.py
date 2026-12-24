from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app.routers import api, pages
from app.templating import templates

APP_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Epic Collection Guide", version="0.1.0")
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
app.include_router(api.router, prefix="/api/v1", tags=["api"])
app.include_router(pages.router)  # HTML pages, no prefix


@app.exception_handler(HTTPException)
async def page_not_found(request: Request, exc: HTTPException) -> Response:
    """An HTML 404 for people; the API and static files keep FastAPI's JSON one."""
    if exc.status_code == 404 and not request.url.path.startswith(("/api/", "/static/")):
        return templates.TemplateResponse(request, "404.html", status_code=404)
    return await http_exception_handler(request, exc)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}

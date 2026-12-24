"""HTML pages rendered with Jinja2. Filled in by guide §7.1."""
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(default_response_class=HTMLResponse)

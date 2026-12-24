"""HTML pages rendered with Jinja2 (guide §7.1)."""
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BeforeValidator
from sqlalchemy.orm import Session

from app import services
from app.database import get_db
from app.templating import templates

router = APIRouter(default_response_class=HTMLResponse)

PER_PAGE = 48


def _clean(value: str | None) -> str | None:
    """A form sends its untouched fields as "", which should mean "no filter".

    NUL bytes go too, because Postgres refuses them in text.
    """
    return (value or "").replace("\0", "").strip() or None


Filter = Annotated[str | None, BeforeValidator(_clean)]
Decade = Annotated[int | None, BeforeValidator(_clean)]


@router.get("/")
def index(request: Request, db: Annotated[Session, Depends(get_db)],
          line: Filter = None, series: Filter = None, q: Filter = None, decade: Decade = None,
          upcoming: bool = False, sort: str = "number", page: Annotated[int, Query(ge=1)] = 1):
    filters = {"line": line, "series": series, "q": q, "decade": decade, "upcoming": upcoming}
    if sort not in services.SORTS:
        sort = "number"
    total = services.count_volumes(db, **filters)
    pages = max(1, -(-total // PER_PAGE))  # rounds up
    page = min(page, pages)
    volumes = services.list_volumes(db, **filters, sort=sort, limit=PER_PAGE,
                                    offset=(page - 1) * PER_PAGE)

    def page_url(number: int) -> str:
        params = {**filters, "sort": sort if sort != "number" else None,
                  "page": number if number > 1 else None}
        return "?" + urlencode({k: str(v).lower() if v is True else v for k, v in params.items() if v})

    return templates.TemplateResponse(request, "index.html", {
        **filters, "sort": sort, "volumes": volumes, "total": total,
        "page": page, "pages": pages, "page_url": page_url, "filtered": any(filters.values()),
        "lines": services.list_lines(db), "decades": services.list_decades(db),
    })


@router.get("/volumes/{slug}")
def volume_page(request: Request, slug: str, db: Annotated[Session, Depends(get_db)]):
    volume = services.get_volume(db, slug)
    if volume is None:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "volume.html", {"volume": volume})

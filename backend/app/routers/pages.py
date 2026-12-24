"""HTML pages rendered with Jinja2 (guide §7.1)."""
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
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


def _number(value: str) -> int | None:
    try:
        return int(value)
    except ValueError:
        return None


# A value that makes no sense falls back to the default: the alternative is FastAPI's
# JSON error, which is no use to someone who mistyped a URL.
Filter = Annotated[str | None, BeforeValidator(_clean)]
Number = Annotated[int | None, BeforeValidator(_number)]
Flag = Annotated[bool, BeforeValidator(lambda value: value == "true")]


@router.get("/")
def index(request: Request, db: Annotated[Session, Depends(get_db)],
          line: Filter = None, series: Filter = None, q: Filter = None, decade: Number = None,
          upcoming: Flag = False, sort: str = "number", page: Number = None):
    decades = services.list_decades(db)
    if decade not in decades:  # also keeps numbers too big for Postgres out of the query
        decade = None
    filters = {"line": line, "series": series, "q": q, "decade": decade, "upcoming": upcoming}
    if sort not in services.SORTS:
        sort = "number"
    total = services.count_volumes(db, **filters)
    pages = max(1, -(-total // PER_PAGE))  # rounds up
    page = min(max(page or 1, 1), pages)
    volumes = services.list_volumes(db, **filters, sort=sort, limit=PER_PAGE,
                                    offset=(page - 1) * PER_PAGE)

    def page_url(number: int) -> str:
        params = {**filters, "sort": sort if sort != "number" else None,
                  "page": number if number > 1 else None}
        return "?" + urlencode({k: str(v).lower() if v is True else v for k, v in params.items() if v})

    return templates.TemplateResponse(request, "index.html", {
        **filters, "sort": sort, "volumes": volumes, "total": total,
        "page": page, "pages": pages, "page_url": page_url, "filtered": any(filters.values()),
        "lines": services.list_lines(db), "decades": decades,
    })


@router.get("/volumes/{slug}")
def volume_page(request: Request, slug: str, db: Annotated[Session, Depends(get_db)]):
    # Postgres refuses NUL bytes in text, and no slug has one
    volume = services.get_volume(db, slug) if "\0" not in slug else None
    if volume is None:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "volume.html", {"volume": volume})

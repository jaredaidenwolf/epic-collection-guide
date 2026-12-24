"""JSON endpoints under /api/v1 (guide §9), for later phases (chatbot, MCP tools) and Swagger.

The HTML pages forgive bad query values; the API answers 422 instead, so that a caller's
mistake isn't mistaken for a real result.
"""
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import (
    AfterValidator,
    AliasPath,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
)
from sqlalchemy.orm import Session

from app import services
from app.database import get_db

router = APIRouter()


def _no_nul(value: str) -> str:
    if "\0" in value:  # Postgres refuses NUL bytes in text
        raise ValueError("must not contain null characters")
    return value


Db = Annotated[Session, Depends(get_db)]
Slug = Annotated[str, AfterValidator(_no_nul)]
SearchText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=100),
    AfterValidator(_no_nul),
    Query(description="Text to find in the subtitle, series name or collected issues, ignoring case"),
]
Sort = Literal["number", "title"]  # the keys of services.SORTS
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0, le=100_000)]  # an unbounded number can overflow Postgres's bigint


class LineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    name: str


class SeriesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    name: str
    line: LineOut  # some names, like "Venom", exist in two lines


class VolumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    series: SeriesOut
    number_label: str
    subtitle: str | None
    years_covered: str | None
    page_count: int | None
    cover_card: str | None = Field(description="Path under /static/")


class EditionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    isbn: str
    printing: int
    release_date: date | None


class CreditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str = Field(validation_alias=AliasPath("creator", "name"))
    role: str = Field(description="writer or artist")


def _by_role_and_name(credits: list[CreditOut]) -> list[CreditOut]:
    return sorted(credits, key=lambda credit: (credit.role, credit.name))


class VolumeDetailOut(VolumeOut):
    """One volume in full. Lists and search stay with the shorter VolumeOut."""

    cover_detail: str | None = Field(description="Path under /static/")
    issues_collected: str | None
    synopsis: str | None
    editions: list[EditionOut]  # by printing; empty for an announced volume
    # the database keeps no order for credits, so without sorting it could vary per request
    credits: Annotated[list[CreditOut], AfterValidator(_by_role_and_name)]


# The functions return SQLAlchemy objects, which response_model converts, hence `-> Any`.
@router.get("/series", response_model=list[SeriesOut])
def list_series(db: Db) -> Any:
    return services.list_series(db)


@router.get("/series/{slug}/volumes", response_model=list[VolumeOut],
            responses={404: {"description": "Series not found"}})
def series_volumes(slug: Slug, db: Db, sort: Sort = "number", limit: Limit = 48, offset: Offset = 0) -> Any:
    if services.get_series(db, slug) is None:
        raise HTTPException(404, "Series not found")
    return services.list_volumes(db, series=slug, sort=sort, limit=limit, offset=offset)


# Before /volumes/{slug}, which would otherwise match "search" as a slug.
@router.get("/volumes/search", response_model=list[VolumeOut])
def search_volumes(q: SearchText, db: Db, limit: Limit = 50, offset: Offset = 0) -> Any:
    return services.list_volumes(db, q=q, limit=limit, offset=offset)


@router.get("/volumes/{slug}", response_model=VolumeDetailOut,
            responses={404: {"description": "Volume not found"}})
def volume_detail(slug: Slug, db: Db) -> Any:
    volume = services.get_volume(db, slug)
    if volume is None:
        raise HTTPException(404, "Volume not found")
    return volume

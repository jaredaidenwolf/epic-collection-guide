from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Series, SeriesLine, Volume, VolumeCreator

SORTS = {
    "number": (Volume.volume_number, Volume.number_label),
    "title": (Volume.subtitle,),
}


def list_volumes(db: Session, *, line: str | None = None, series: str | None = None,
                 q: str | None = None, sort: str = "number",
                 limit: int = 48, offset: int = 0) -> list[Volume]:
    stmt = (
        select(Volume)
        .join(Volume.series)
        .join(Series.line)
        .options(selectinload(Volume.series).selectinload(Series.line))
    )
    if line:
        stmt = stmt.where(SeriesLine.slug == line)
    if series:
        stmt = stmt.where(Series.slug == series)
    if q:  # Phase 0 keyword search; Track B Phase 1 upgrades this to semantic search
        # icontains -> ILIKE '%q%'; autoescape keeps % and _ in the query literal
        stmt = stmt.where(or_(Volume.subtitle.icontains(q, autoescape=True),
                              Series.name.icontains(q, autoescape=True),
                              Volume.issues_collected.icontains(q, autoescape=True)))
    stmt = stmt.order_by(Series.name, *SORTS.get(sort, SORTS["number"]))
    return list(db.scalars(stmt.limit(limit).offset(offset)))


def get_volume(db: Session, slug: str) -> Volume | None:
    stmt = (
        select(Volume)
        .where(Volume.slug == slug)
        .options(selectinload(Volume.editions),
                 # the detail page lists writers and artists by name
                 selectinload(Volume.credits).selectinload(VolumeCreator.creator),
                 selectinload(Volume.series).selectinload(Series.line),
                 selectinload(Volume.series).selectinload(Series.volumes))
    )
    return db.scalars(stmt).one_or_none()

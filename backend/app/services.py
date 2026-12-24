from datetime import date

from sqlalchemy import Integer, Select, cast, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Edition, Series, SeriesLine, Volume, VolumeCreator

# Both end in the primary key. Without a unique last column, tied rows (two lines each have a
# "Venom" #1) can come back in a different order per query, so paging would repeat or skip some.
SORTS = {
    "number": (Series.name, SeriesLine.name, Volume.volume_number, Volume.number_label, Volume.id),
    "title": (Volume.subtitle, Series.name, SeriesLine.name, Volume.volume_number, Volume.id),
}

# years_covered is free text ("1966, 1973–1976"): its first and last four-digit numbers.
FIRST_YEAR = cast(func.substring(Volume.years_covered, r"\d{4}"), Integer)
LAST_YEAR = cast(func.substring(Volume.years_covered, r".*(\d{4})"), Integer)


def _filtered(stmt: Select, *, line: str | None, series: str | None, q: str | None,
              decade: int | None, upcoming: bool) -> Select:
    stmt = stmt.join(Volume.series).join(Series.line)
    if line:
        stmt = stmt.where(SeriesLine.slug == line)
    if series:
        stmt = stmt.where(Series.slug == series)
    if q:  # Phase 0 keyword search; Track B Phase 1 upgrades this to semantic search
        # icontains -> ILIKE '%q%'; autoescape keeps % and _ in the query literal
        stmt = stmt.where(or_(Volume.subtitle.icontains(q, autoescape=True),
                              Series.name.icontains(q, autoescape=True),
                              Volume.issues_collected.icontains(q, autoescape=True)))
    if decade is not None:  # any overlap: "1999-2005" is in both the 1990s and the 2000s
        stmt = stmt.where(FIRST_YEAR <= decade + 9, LAST_YEAR >= decade)
    if upcoming:  # announced volumes have no printings yet, so no release date to compare
        stmt = stmt.where(or_(~Volume.editions.any(),
                              Volume.editions.any(Edition.release_date > date.today())))
    return stmt


def list_volumes(db: Session, *, line: str | None = None, series: str | None = None,
                 q: str | None = None, decade: int | None = None, upcoming: bool = False,
                 sort: str = "number", limit: int = 48, offset: int = 0) -> list[Volume]:
    stmt = _filtered(select(Volume), line=line, series=series, q=q, decade=decade, upcoming=upcoming)
    stmt = stmt.options(selectinload(Volume.series).selectinload(Series.line),
                        selectinload(Volume.editions))
    stmt = stmt.order_by(*SORTS.get(sort, SORTS["number"]))
    return list(db.scalars(stmt.limit(limit).offset(offset)))


def count_volumes(db: Session, *, line: str | None = None, series: str | None = None,
                  q: str | None = None, decade: int | None = None, upcoming: bool = False) -> int:
    stmt = select(func.count()).select_from(Volume)
    return db.scalar(_filtered(stmt, line=line, series=series, q=q, decade=decade, upcoming=upcoming)) or 0


def list_lines(db: Session) -> list[SeriesLine]:
    """Every line with its series, for the filter menus."""
    stmt = select(SeriesLine).order_by(SeriesLine.name).options(selectinload(SeriesLine.series))
    return list(db.scalars(stmt))


def list_series(db: Session) -> list[Series]:
    stmt = select(Series).join(Series.line).options(selectinload(Series.line))
    return list(db.scalars(stmt.order_by(Series.name, SeriesLine.name, Series.id)))


def get_series(db: Session, slug: str) -> Series | None:
    return db.scalars(select(Series).where(Series.slug == slug)).one_or_none()


def list_decades(db: Session) -> list[int]:
    first, last = db.execute(select(func.min(FIRST_YEAR), func.max(LAST_YEAR))).one()
    return [] if first is None else list(range(first // 10 * 10, last + 1, 10))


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

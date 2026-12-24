"""Load data/processed/volumes_clean.json into Postgres. Safe to re-run."""
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    Creator,
    Edition,
    Publisher,
    Series,
    SeriesLine,
    Volume,
    VolumeCreator,
)
from scripts.clean_volumes import slugify
from scripts.names import creator_slug, has_accents, split_names

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA = REPO_ROOT / "data" / "processed" / "volumes_clean.json"
ROLES = (("writer", "writers"), ("artist", "artists"))


def get_or_create(db: Session, model, lookup: dict, **values):
    obj = db.scalars(select(model).filter_by(**lookup)).one_or_none()
    if obj is None:
        obj = model(**lookup, **values)
        db.add(obj)
        db.flush()  # assigns obj.id
    return obj


def display_names(items: list[dict]) -> dict[str, str]:
    """For each creator slug, the spelling to show.

    An accented spelling wins first: accents get dropped in typing far more often
    than added, so "George Pérez" (1 cell) beats "George Perez" (13). Otherwise the
    most common wins ("John Romita Jr." 24 cells, "John Romita Jr" 3); ties go to
    the first seen. Either way the result doesn't depend on seeding order.
    """
    spellings: dict[str, Counter] = defaultdict(Counter)
    for item in items:
        for _, field in ROLES:
            for name in split_names(item[field]):
                spellings[creator_slug(name)][name] += 1
    return {slug: max(counts, key=lambda n: (has_accents(n), counts[n]))
            for slug, counts in spellings.items()}


def sync_creators(db: Session, names: dict[str, str]) -> dict[str, Creator]:
    """Make the creators table match the JSON exactly, before any volume is seeded.

    Creators whose slug has gone (a fixed typo, a change to creator_slug) are
    deleted with their credits; every volume's credits are rebuilt below anyway.
    Deleting first means a remaining row can't block a new one on the unique name.
    """
    gone = select(Creator.id).where(Creator.slug.not_in(list(names)))
    db.execute(delete(VolumeCreator).where(VolumeCreator.creator_id.in_(gone)))
    db.execute(delete(Creator).where(Creator.slug.not_in(list(names))))
    existing = {c.slug: c for c in db.scalars(select(Creator))}
    for slug, name in names.items():
        if slug in existing:
            existing[slug].name = name  # a re-run picks up a changed most-common spelling
        else:
            existing[slug] = Creator(slug=slug, name=name)
            db.add(existing[slug])
    db.flush()  # assigns ids
    return existing


def seed() -> None:
    items = json.loads(DATA.read_text())
    # clean_volumes rewrites the JSON without "cover" keys; seeding that would
    # quietly set every volume's cover to NULL.
    if items and not any("cover" in item for item in items):
        sys.exit(f"{DATA.name} has no cover paths: run scripts.fetch_covers before seeding.")
    names = display_names(items)
    with SessionLocal() as db:
        marvel = get_or_create(db, Publisher, {"slug": "marvel"}, name="Marvel")
        creators = sync_creators(db, names)

        for item in items:
            line = get_or_create(
                db, SeriesLine, {"slug": slugify(item["series_line"])},
                name=item["series_line"], publisher_id=marvel.id,
            )
            line.name, line.publisher_id = item["series_line"], marvel.id
            series = get_or_create(
                db, Series, {"slug": f"{slugify(item['series'])}-{line.slug}"},
                name=item["series"], group_name=item.get("series_group") or item["series"],
                series_line_id=line.id,
            )
            # Update in place on re-runs, like volumes below
            series.name = item["series"]
            series.group_name = item.get("series_group") or item["series"]
            series.series_line_id = line.id
            volume = db.scalars(select(Volume).filter_by(slug=item["slug"])).one_or_none()
            if volume is None:
                volume = Volume(slug=item["slug"], series_id=series.id)
                db.add(volume)
            # Update in place on re-runs, so fixes in the JSON reach the DB
            volume.series_id = series.id
            for field in ("volume_number", "number_label", "subtitle", "legacy_number",
                          "years_covered", "issues_collected", "page_count", "spine_lettering"):
                setattr(volume, field, item[field])
            cover = item.get("cover") or {}
            volume.cover_card, volume.cover_detail = cover.get("card"), cover.get("detail")
            db.flush()

            isbns = [e["isbn"] for e in item["editions"]]
            for e in item["editions"]:
                edition = get_or_create(db, Edition, {"isbn": e["isbn"]},
                                        volume_id=volume.id, printing=e["printing"])
                edition.volume_id = volume.id
                edition.printing = e["printing"]
                edition.release_date = date.fromisoformat(e["release_date"]) if e["release_date"] else None
                edition.isbn_note = e["isbn_note"]
            # A printing that left the JSON (cancelled, or a corrected ISBN) leaves the DB too
            db.execute(delete(Edition).where(Edition.volume_id == volume.id, Edition.isbn.not_in(isbns)))

            volume.credits.clear()
            db.flush()
            for role, field in ROLES:
                # Key on slug: "John Romita Jr." and "John Romita Jr" are one person
                for slug in dict.fromkeys(creator_slug(n) for n in split_names(item[field])):
                    volume.credits.append(VolumeCreator(creator_id=creators[slug].id, role=role))
        db.flush()

        # Volumes that left the JSON are reported, not deleted: later phases add
        # hand-entered data to volumes (synopses, affiliate links) worth a look first.
        stale = db.scalars(select(Volume.slug).where(Volume.slug.not_in([i["slug"] for i in items]))).all()
        # Likewise series and lines left with nothing in them (a renamed heading)
        empty_series = db.scalars(select(Series.slug).where(~Series.volumes.any())).all()
        empty_lines = db.scalars(select(SeriesLine.slug).where(~SeriesLine.series.any())).all()
        db.commit()

        counts = {model.__tablename__: db.scalar(select(func.count()).select_from(model))
                  for model in (SeriesLine, Series, Volume, Edition, Creator, VolumeCreator)}
    print(f"Seeded {len(items)} volumes. Rows now: {counts}")
    if stale:
        print(f"warning: {len(stale)} volumes in the DB are no longer in the JSON: {stale}")
    if empty_series or empty_lines:
        print(f"warning: series with no volumes: {empty_series}; lines with no series: {empty_lines}")


if __name__ == "__main__":
    seed()

"""Fixtures for the tests that need the Compose database (`docker compose up -d --wait`).

Tables are created in a throwaway schema inside a transaction that is always rolled back,
so the seeded catalog is neither read nor changed.
"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.main import app
from app.models import (
    Creator,
    Edition,
    Publisher,
    Series,
    SeriesLine,
    Volume,
    VolumeCreator,
)

TODAY = date.today()


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        connection.execute(text("CREATE SCHEMA test_catalog"))
        connection.execute(text("SET LOCAL search_path TO test_catalog"))
        Base.metadata.create_all(connection, checkfirst=False)
        with Session(connection, expire_on_commit=False) as session:
            _seed(session)
            yield session
        transaction.rollback()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _seed(db: Session) -> None:
    marvel = Publisher(name="Marvel", slug="marvel")
    epic = SeriesLine(name="Epic Collection", slug="epic", publisher=marvel)
    modern = SeriesLine(name="Modern Era Epic Collection", slug="modern", publisher=marvel)
    venom = Series(name="Venom", group_name="Venom", slug="venom-epic", line=epic)
    venom_modern = Series(name="Venom", group_name="Venom", slug="venom-modern", line=modern)
    symbiosis = Volume(slug="venom-1", series=venom, volume_number=1, number_label="1",
                       subtitle="Symbiosis", years_covered="1984-1991", issues_collected="ASM #258",
                       page_count=500, cover_card="covers/x-card.webp", cover_detail="covers/x-detail.webp")
    symbiosis.editions = [
        Edition(isbn="9781302900001", printing=1, release_date=date(2020, 3, 4),
                isbn_note="Venom #1 cover: 978-1302900001")]
    symbiosis.credits = [VolumeCreator(creator=Creator(name="Tom <b>", slug="tom"), role="writer")]
    due = Volume(slug="venom-m1", series=venom_modern, volume_number=1, number_label="1",
                 subtitle="Agent Venom", years_covered="1999–2005")
    due.editions = [Edition(isbn="9781302900002", printing=1, release_date=TODAY + timedelta(days=30))]
    # no number, printings, cover, credits, page count or years
    announced = Volume(slug="kanan", series=venom_modern, number_label="", subtitle="The Last Padawan")
    label_only = Volume(slug="droids", series=venom, number_label="Droids & Ewoks",
                        years_covered="1966, 1973–1976")
    label_only.editions = [Edition(isbn="9781302900003", printing=1, release_date=date(2016, 1, 1))]
    # the modern series first, so that only sorting by line puts it second
    db.add_all([venom_modern, venom])
    db.flush()
    db.add_all([symbiosis, due, announced, label_only])
    db.flush()
    db.expunge_all()  # the app should load everything themselves

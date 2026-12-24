import re
from datetime import date, datetime

from sqlalchemy import ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Publisher(Base):
    __tablename__ = "publishers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)

    lines: Mapped[list[SeriesLine]] = relationship(back_populates="publisher")


class SeriesLine(Base):
    __tablename__ = "series_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    publisher_id: Mapped[int] = mapped_column(ForeignKey("publishers.id"), index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)  # "Modern Era Epic Collection"
    slug: Mapped[str] = mapped_column(String(100), unique=True)

    publisher: Mapped[Publisher] = relationship(back_populates="lines")
    series: Mapped[list[Series]] = relationship(back_populates="line")


class Series(Base):
    __tablename__ = "series"

    id: Mapped[int] = mapped_column(primary_key=True)
    series_line_id: Mapped[int] = mapped_column(ForeignKey("series_lines.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))          # "Star Wars (Legends): The Old Republic"
    group_name: Mapped[str] = mapped_column(String(255))    # "Star Wars (Legends)"
    slug: Mapped[str] = mapped_column(String(255), unique=True)

    line: Mapped[SeriesLine] = relationship(back_populates="series")
    volumes: Mapped[list[Volume]] = relationship(
        back_populates="series", order_by="[Volume.volume_number, Volume.number_label, Volume.id]"
    )


class Volume(TimestampMixin, Base):
    __tablename__ = "volumes"

    id: Mapped[int] = mapped_column(primary_key=True)
    series_id: Mapped[int] = mapped_column(ForeignKey("series.id"), index=True)
    slug: Mapped[str] = mapped_column(String(255), unique=True)  # natural key for upserts and URLs

    # Identity
    volume_number: Mapped[int | None]                 # None when the "#" isn't a number
    number_label: Mapped[str] = mapped_column(String(50))  # the "#" as printed
    subtitle: Mapped[str | None] = mapped_column(String(255))
    legacy_number: Mapped[str | None] = mapped_column(String(20))

    # Content
    years_covered: Mapped[str | None] = mapped_column(String(50))
    issues_collected: Mapped[str | None] = mapped_column(Text)  # free text in v1, on purpose
    page_count: Mapped[int | None]
    synopsis: Mapped[str | None] = mapped_column(Text)  # Track B Phase 3: AI-drafted, human-reviewed

    # Presentation
    spine_lettering: Mapped[str | None] = mapped_column(String(100))
    cover_card: Mapped[str | None] = mapped_column(String(255))    # path under /static
    cover_detail: Mapped[str | None] = mapped_column(String(255))

    # Affiliate links (filled in by hand later)
    amazon_url: Mapped[str | None] = mapped_column(String(500))
    bookshop_url: Mapped[str | None] = mapped_column(String(500))

    series: Mapped[Series] = relationship(back_populates="volumes")
    editions: Mapped[list[Edition]] = relationship(
        back_populates="volume", order_by="Edition.printing", cascade="all, delete-orphan"
    )
    credits: Mapped[list[VolumeCreator]] = relationship(
        back_populates="volume", cascade="all, delete-orphan"
    )

    @property
    def number_text(self) -> str:
        """ "Vol. 5", or the label itself when it isn't a number ("Droids & Ewoks"), or ""."""
        return f"Vol. {self.number_label}" if self.volume_number is not None else self.number_label

    @property
    def title(self) -> str:
        """The subtitle, or the best stand-in for the volumes that don't have one."""
        return self.subtitle or self.years_covered or self.number_text or self.series.name

    @property
    def upcoming_text(self) -> str | None:
        """What to show for a volume that has something still to come out, or None."""
        if not self.editions:
            return "Announced"
        future = [e.release_date for e in self.editions if e.is_upcoming]
        if not future:
            return None
        prefix = "Out" if len(future) == len(self.editions) else "New printing"
        return f"{prefix} {min(future):%b %-d, %Y}"


class Edition(Base):
    """One printing of a volume. Reprints get a new ISBN and release date."""

    __tablename__ = "editions"

    id: Mapped[int] = mapped_column(primary_key=True)
    volume_id: Mapped[int] = mapped_column(ForeignKey("volumes.id"), index=True)
    isbn: Mapped[str] = mapped_column(String(13), unique=True)
    printing: Mapped[int]
    release_date: Mapped[date | None]
    isbn_note: Mapped[str | None] = mapped_column(Text)  # e.g. which cover the printing uses

    volume: Mapped[Volume] = relationship(back_populates="editions")

    @property
    def is_upcoming(self) -> bool:
        return self.release_date is not None and self.release_date > date.today()

    @property
    def cover_note(self) -> str:
        """isbn_note without the ISBN it ends with: "Incredible Hulk #5 cover"."""
        return re.sub(r":?\s*978-?\d{10}\s*$", "", self.isbn_note or "")


class Creator(Base):
    __tablename__ = "creators"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    slug: Mapped[str] = mapped_column(String(255), unique=True)


class VolumeCreator(Base):
    __tablename__ = "volume_creators"

    # volume_id leads the composite primary key, so it's already indexed; creator_id isn't.
    volume_id: Mapped[int] = mapped_column(ForeignKey("volumes.id"), primary_key=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("creators.id"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(20), primary_key=True)  # "writer" | "artist"

    volume: Mapped[Volume] = relationship(back_populates="credits")
    creator: Mapped[Creator] = relationship()

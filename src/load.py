from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import CHAR, DateTime, ForeignKey, Numeric, SmallInteger, String, Text, create_engine, func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

LOGGER = logging.getLogger(__name__)
DEFAULT_BATCH_SIZE = 2000


class Base(DeclarativeBase):
    pass


class Country(Base):
    __tablename__ = "countries"

    iso2_code: Mapped[str] = mapped_column(CHAR(2), primary_key=True)
    iso3_code: Mapped[str | None] = mapped_column(CHAR(3))
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    region: Mapped[str | None] = mapped_column(String(80))
    income_group: Mapped[str | None] = mapped_column(String(60))
    capital: Mapped[str | None] = mapped_column(String(80))
    longitude: Mapped[float | None] = mapped_column(Numeric(9, 4))
    latitude: Mapped[float | None] = mapped_column(Numeric(9, 4))
    loaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Indicator(Base):
    __tablename__ = "indicators"

    indicator_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    indicator_name: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(String(30))


class WdiFact(Base):
    __tablename__ = "wdi_facts"

    iso2_code: Mapped[str] = mapped_column(CHAR(2), ForeignKey("countries.iso2_code"), primary_key=True)
    indicator_code: Mapped[str] = mapped_column(
        String(40),
        ForeignKey("indicators.indicator_code"),
        primary_key=True,
    )
    year: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    value: Mapped[float | None] = mapped_column(Numeric(18, 4))
    loaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


def build_engine(database_url: str):
    return create_engine(database_url, future=True)


def _chunk_records(records: list[dict], batch_size: int = DEFAULT_BATCH_SIZE):
    for start in range(0, len(records), batch_size):
        yield records[start : start + batch_size]


def _execute_upsert(
    session: Session,
    model: type[Base],
    records: list[dict],
    conflict_columns: list[str],
    update_columns: list[str],
    touch_loaded_at: bool = False,
) -> None:
    if not records:
        return

    statement = pg_insert(model).values(records)
    update_mapping = {column: getattr(statement.excluded, column) for column in update_columns}
    if touch_loaded_at:
        update_mapping["loaded_at"] = func.now()

    statement = statement.on_conflict_do_update(
        index_elements=conflict_columns,
        set_=update_mapping,
    )
    session.execute(statement)


def _execute_upsert_in_batches(
    session: Session,
    model: type[Base],
    records: list[dict],
    conflict_columns: list[str],
    update_columns: list[str],
    touch_loaded_at: bool = False,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> None:
    for batch in _chunk_records(records, batch_size=batch_size):
        _execute_upsert(
            session=session,
            model=model,
            records=batch,
            conflict_columns=conflict_columns,
            update_columns=update_columns,
            touch_loaded_at=touch_loaded_at,
        )


def load_countries(engine, countries: list[dict]) -> None:
    with Session(engine) as session:
        with session.begin():
            _execute_upsert_in_batches(
                session=session,
                model=Country,
                records=countries,
                conflict_columns=["iso2_code"],
                update_columns=[
                    "iso3_code",
                    "name",
                    "region",
                    "income_group",
                    "capital",
                    "longitude",
                    "latitude",
                ],
                touch_loaded_at=True,
                batch_size=1000,
            )

    LOGGER.info("Countries loaded with upsert: %s row(s).", len(countries))


def load_indicators(engine, indicators: list[dict]) -> None:
    with Session(engine) as session:
        with session.begin():
            _execute_upsert_in_batches(
                session=session,
                model=Indicator,
                records=indicators,
                conflict_columns=["indicator_code"],
                update_columns=["indicator_name", "unit"],
                batch_size=500,
            )

    LOGGER.info("Indicators loaded with upsert: %s row(s).", len(indicators))


def load_wdi_facts(engine, facts: list[dict]) -> None:
    with Session(engine) as session:
        with session.begin():
            _execute_upsert_in_batches(
                session=session,
                model=WdiFact,
                records=facts,
                conflict_columns=["iso2_code", "indicator_code", "year"],
                update_columns=["value"],
                touch_loaded_at=True,
                batch_size=2000,
            )

    LOGGER.info("Facts loaded with upsert: %s row(s).", len(facts))

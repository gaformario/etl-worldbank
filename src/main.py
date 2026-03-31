from __future__ import annotations

import logging

from src.config import get_settings
from src.extract import fetch_countries, fetch_indicator_observations
from src.load import build_engine, load_countries, load_indicators, load_wdi_facts
from src.transform import transform_countries, transform_indicator_observations


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    logger.info(
        "Starting World Bank ETL for indicators: %s.",
        ", ".join(settings.indicator_codes),
    )

    raw_countries = fetch_countries(settings)
    raw_observations = {
        indicator_code: fetch_indicator_observations(settings, indicator_code)
        for indicator_code in settings.indicator_codes
    }

    countries, valid_iso2_codes = transform_countries(raw_countries)
    indicators, facts = transform_indicator_observations(
        raw_observations=raw_observations,
        valid_iso2_codes=valid_iso2_codes,
        indicator_lookup=settings.indicator_lookup,
        start_year=settings.start_year,
        current_year=settings.current_year,
    )

    engine = build_engine(settings.database_url)
    load_countries(engine, countries)
    load_indicators(engine, indicators)
    load_wdi_facts(engine, facts)

    logger.info(
        "ETL completed successfully. countries=%s | indicators=%s | facts=%s.",
        len(countries),
        len(indicators),
        len(facts),
    )


if __name__ == "__main__":
    main()


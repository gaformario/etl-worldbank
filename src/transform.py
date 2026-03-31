from __future__ import annotations

import logging
from typing import Any

from src.config import IndicatorDefinition

LOGGER = logging.getLogger(__name__)

ALLOWED_INCOME_GROUPS = {"LIC", "MIC", "HIC"}


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None

    if not isinstance(value, str):
        value = str(value)

    cleaned = value.strip()
    return cleaned or None


def _safe_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _safe_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalize_income_group(income_data: Any) -> str | None:
    raw_id = None
    raw_value = None

    if isinstance(income_data, dict):
        raw_id = _clean_text(income_data.get("id"))
        raw_value = _clean_text(income_data.get("value"))
    else:
        raw_id = _clean_text(income_data)

    if raw_id in {"LIC", "HIC", "MIC"}:
        return raw_id
    if raw_id in {"LMC", "UMC"}:
        return "MIC"

    if raw_value:
        lowered = raw_value.lower()
        if "high income" in lowered:
            return "HIC"
        if "low income" in lowered:
            return "LIC"
        if "middle income" in lowered:
            return "MIC"

    return None


def transform_countries(
    raw_countries: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], set[str]]:
    countries: list[dict[str, Any]] = []
    valid_iso2_codes: set[str] = set()
    dropped_non_country = 0
    dropped_income_scope = 0

    for row in raw_countries:
        iso2_code = _clean_text(row.get("iso2Code"))
        iso3_code = _clean_text(row.get("id"))

        if iso2_code is None or len(iso2_code) != 2:
            dropped_non_country += 1
            continue

        income_group = _normalize_income_group(row.get("incomeLevel"))
        if income_group not in ALLOWED_INCOME_GROUPS:
            dropped_income_scope += 1
            continue

        region_data = row.get("region") or {}
        country = {
            "iso2_code": iso2_code,
            "iso3_code": iso3_code,
            "name": _clean_text(row.get("name")),
            "region": (_clean_text(region_data.get("value")) or "").title() or None,
            "income_group": income_group,
            "capital": _clean_text(row.get("capitalCity")),
            "longitude": _safe_float(row.get("longitude")),
            "latitude": _safe_float(row.get("latitude")),
        }

        if not country["name"]:
            continue

        countries.append(country)
        valid_iso2_codes.add(iso2_code)

    countries.sort(key=lambda item: item["iso2_code"])

    LOGGER.info(
        "Country transformation finished: kept=%s, dropped_non_country=%s, dropped_income_scope=%s.",
        len(countries),
        dropped_non_country,
        dropped_income_scope,
    )
    return countries, valid_iso2_codes


def transform_indicator_observations(
    raw_observations: dict[str, list[dict[str, Any]]],
    valid_iso2_codes: set[str],
    indicator_lookup: dict[str, IndicatorDefinition],
    start_year: int,
    current_year: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    indicator_dim: dict[str, dict[str, Any]] = {}
    deduped_facts: dict[tuple[str, str, int], dict[str, Any]] = {}
    duplicate_count = 0

    for requested_code, rows in raw_observations.items():
        definition = indicator_lookup[requested_code]
        indicator_dim[requested_code] = {
            "indicator_code": definition.code,
            "indicator_name": definition.name,
            "unit": definition.unit,
        }

        for row in rows:
            country_data = row.get("country") or {}
            indicator_data = row.get("indicator") or {}

            iso2_code = _clean_text(country_data.get("id"))
            if iso2_code is None or len(iso2_code) != 2:
                continue
            if iso2_code not in valid_iso2_codes:
                continue

            year = _safe_int(row.get("date"))
            if year is None or year < start_year or year > current_year:
                continue

            indicator_code = _clean_text(indicator_data.get("id")) or requested_code
            indicator_name = _clean_text(indicator_data.get("value")) or definition.name

            indicator_dim[indicator_code] = {
                "indicator_code": indicator_code,
                "indicator_name": indicator_name,
                "unit": definition.unit,
            }

            fact_key = (iso2_code, indicator_code, year)
            fact_record = {
                "iso2_code": iso2_code,
                "indicator_code": indicator_code,
                "year": year,
                "value": _safe_float(row.get("value")),
            }

            if fact_key in deduped_facts:
                duplicate_count += 1

            # In case of duplicates, the last record received replaces the previous one.
            deduped_facts[fact_key] = fact_record

    indicators = sorted(indicator_dim.values(), key=lambda item: item["indicator_code"])
    facts = sorted(
        deduped_facts.values(),
        key=lambda item: (item["iso2_code"], item["indicator_code"], item["year"]),
    )

    LOGGER.info(
        "Indicator transformation finished: indicators=%s, facts=%s, duplicates_removed=%s.",
        len(indicators),
        len(facts),
        duplicate_count,
    )
    return indicators, facts


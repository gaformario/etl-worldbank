from __future__ import annotations

import logging
import time
from typing import Any

import requests

from src.config import Settings

LOGGER = logging.getLogger(__name__)


def _request_json(
    session: requests.Session,
    url: str,
    params: dict[str, Any],
    settings: Settings,
) -> list[Any]:
    for attempt in range(1, settings.max_retries + 1):
        try:
            response = session.get(url, params=params, timeout=settings.request_timeout)
            response.raise_for_status()
            payload = response.json()

            if not isinstance(payload, list) or len(payload) < 2:
                raise ValueError(f"Unexpected payload received from {url}")

            return payload
        except (requests.RequestException, ValueError) as exc:
            if attempt == settings.max_retries:
                raise RuntimeError(
                    f"Request to {url} failed after {settings.max_retries} attempts."
                ) from exc

            wait_seconds = settings.backoff_seconds * (2 ** (attempt - 1))
            LOGGER.warning(
                "Request failed for %s (attempt %s/%s): %s. Retrying in %.1fs.",
                url,
                attempt,
                settings.max_retries,
                exc,
                wait_seconds,
            )
            time.sleep(wait_seconds)

    raise RuntimeError(f"Unexpected retry flow while calling {url}")


def _fetch_paginated(
    session: requests.Session,
    settings: Settings,
    path: str,
    per_page: int,
) -> tuple[list[dict[str, Any]], int]:
    url = f"{settings.api_base_url}{path}"
    params = {"format": "json", "page": 1, "per_page": per_page}

    first_page = _request_json(session, url, params, settings)
    meta = first_page[0]
    records = list(first_page[1] or [])
    total_pages = int(meta.get("pages", 1))

    for page in range(2, total_pages + 1):
        params["page"] = page
        payload = _request_json(session, url, params, settings)
        records.extend(payload[1] or [])

    return records, total_pages


def fetch_countries(settings: Settings) -> list[dict[str, Any]]:
    with requests.Session() as session:
        records, total_pages = _fetch_paginated(
            session=session,
            settings=settings,
            path="/country",
            per_page=settings.countries_per_page,
        )

    LOGGER.info(
        "Countries endpoint extracted successfully: %s page(s), %s record(s).",
        total_pages,
        len(records),
    )
    return records


def fetch_indicator_observations(
    settings: Settings,
    indicator_code: str,
) -> list[dict[str, Any]]:
    with requests.Session() as session:
        records, total_pages = _fetch_paginated(
            session=session,
            settings=settings,
            path=f"/country/all/indicator/{indicator_code}",
            per_page=settings.indicators_per_page,
        )

    LOGGER.info(
        "Indicator %s extracted successfully: %s page(s), %s record(s).",
        indicator_code,
        total_pages,
        len(records),
    )
    return records


from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import os

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class IndicatorDefinition:
    code: str
    name: str
    unit: str


@dataclass(frozen=True)
class Settings:
    api_base_url: str
    request_timeout: int
    max_retries: int
    backoff_seconds: float
    countries_per_page: int
    indicators_per_page: int
    start_year: int
    current_year: int
    log_level: str
    postgres_user: str
    postgres_password: str
    postgres_db: str
    db_host: str
    db_port: int
    indicator_definitions: tuple[IndicatorDefinition, ...] = field(default_factory=tuple)

    @property
    def database_url(self) -> str:
        explicit_url = os.getenv("DATABASE_URL")
        if explicit_url:
            return explicit_url

        return (
            "postgresql+psycopg://"
            f"{self.postgres_user}:{self.postgres_password}"
            f"@{self.db_host}:{self.db_port}/{self.postgres_db}"
        )

    @property
    def indicator_codes(self) -> tuple[str, ...]:
        return tuple(item.code for item in self.indicator_definitions)

    @property
    def indicator_lookup(self) -> dict[str, IndicatorDefinition]:
        return {item.code: item for item in self.indicator_definitions}


def get_settings() -> Settings:
    return Settings(
        api_base_url=os.getenv("WB_API_BASE_URL", "https://api.worldbank.org/v2").rstrip("/"),
        request_timeout=int(os.getenv("REQUEST_TIMEOUT", "30")),
        max_retries=int(os.getenv("MAX_RETRIES", "3")),
        backoff_seconds=float(os.getenv("BACKOFF_SECONDS", "1.5")),
        countries_per_page=int(os.getenv("COUNTRIES_PER_PAGE", "400")),
        indicators_per_page=int(os.getenv("INDICATORS_PER_PAGE", "20000")),
        start_year=int(os.getenv("START_YEAR", "2010")),
        current_year=datetime.now().year,
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        postgres_user=os.getenv("POSTGRES_USER", "wb_user"),
        postgres_password=os.getenv("POSTGRES_PASSWORD", "wb_password"),
        postgres_db=os.getenv("POSTGRES_DB", "worldbank"),
        db_host=os.getenv("DB_HOST", "db"),
        db_port=int(os.getenv("DB_PORT", "5432")),
        indicator_definitions=(
            IndicatorDefinition(
                code="NY.GDP.PCAP.KD",
                name="GDP per capita (constant 2015 US$)",
                unit="USD",
            ),
            IndicatorDefinition(
                code="SP.POP.TOTL",
                name="Population, total",
                unit="Pessoas",
            ),
            IndicatorDefinition(
                code="SH.XPD.CHEX.GD.ZS",
                name="Current health expenditure (% of GDP)",
                unit="% PIB",
            ),
            IndicatorDefinition(
                code="SE.XPD.TOTL.GD.ZS",
                name="Government expenditure on education, total (% of GDP)",
                unit="% PIB",
            ),
            IndicatorDefinition(
                code="EG.ELC.ACCS.ZS",
                name="Access to electricity (% of population)",
                unit="%",
            ),
        ),
    )

"""Local Sprint 2 configuration. Environment variables override .env."""

import logging
from datetime import date
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings

from .data import DEFAULT_DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
RunId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class Settings(BaseSettings):
    simulation_run_id: RunId = "demo-01"
    simulation_start_date: date = date(2017, 7, 2)
    simulation_end_date: date = date(2017, 8, 15)
    simulation_seconds_per_day: float = Field(10, ge=0, allow_inf_nan=False)
    kafka_bootstrap_servers: str = "127.0.0.1:19092"
    kafka_sales_topic: str = "sales.events"
    kafka_consumer_group: str = "salesforecast-v1"
    model_path: Path = ROOT / "outputs/final_sprint1/model"
    data_dir: Path = DEFAULT_DATA_DIR
    api_base_url: str = "http://127.0.0.1:8000"
    log_level: str = "INFO"

    @model_validator(mode="after")
    def check_dates(self) -> "Settings":
        if (
            not date(2017, 7, 1)
            < self.simulation_start_date
            <= self.simulation_end_date
            <= date(2017, 8, 15)
        ):
            raise ValueError("Replay attendu entre le 02/07 et le 15/08/2017 inclus")
        return self

    def configure_logging(self) -> None:
        logging.basicConfig(
            level=self.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
        )

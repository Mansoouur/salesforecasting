from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from ..config import RunId


class Health(BaseModel):
    status: str
    model_version: str | None = None


class Store(BaseModel):
    store_nbr: int
    city: str
    state: str
    type: str
    cluster: int


class Observation(BaseModel):
    date: date
    sales: float
    onpromotion: int


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    simulation_id: RunId = Field(examples=["demo-01"])
    forecast_origin: date = Field(examples=["2017-07-01"])


class Generation(GenerationRequest):
    model_version: str
    rows: int
    created: bool


class Forecast(GenerationRequest):
    store_nbr: int
    family: str
    horizon: int = Field(ge=1, le=15)
    target_date: date
    predicted_sales: float = Field(ge=0)
    model_version: str
    generated_at: datetime


class Status(BaseModel):
    simulation_id: RunId
    start_date: date
    end_date: date
    history_start: date
    available_date: date
    last_complete_date: date
    model_version: str
    expected: int
    received: int
    inserted: int
    duplicates: int
    rejected: int
    state: str

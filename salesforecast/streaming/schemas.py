from datetime import date
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ..config import RunId


def identity(run: str, day: date, store: int, family: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"SalesForecastAI/{run}/{day}/{store}/{family}"))


class Sale(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    simulation_id: RunId
    event_id: str
    event_type: Literal["sale_observed"]
    event_date: date
    store_nbr: int = Field(gt=0, le=2147483647)
    family: str = Field(min_length=1, max_length=100)
    sales: float = Field(ge=0)
    onpromotion: int = Field(ge=0, le=2147483647)
    produced_at: AwareDatetime
    schema_version: Literal[1]

    @model_validator(mode="after")
    def valid_identity(self) -> "Sale":
        if self.event_id != identity(self.simulation_id, self.event_date, self.store_nbr, self.family):
            raise ValueError("Identifiant incohérent")
        return self

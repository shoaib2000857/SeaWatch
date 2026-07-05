from pydantic import BaseModel, Field


class SimulationRequest(BaseModel):
    seed: int | None = None
    vessel_count: int = Field(40, ge=5, le=250)
    hours: int = Field(8, ge=2, le=72)
    ping_interval_minutes: int = Field(5, ge=1, le=60)
    dark_fraction: float = Field(0.15, ge=0.01, le=0.8)
    false_positive_sar_count: int = Field(4, ge=0, le=50)

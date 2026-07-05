import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("SEAWATCH_DATABASE_URL", "sqlite:///./seawatch.db")
    ais_gap_minutes: int = int(os.getenv("AIS_GAP_MINUTES", "45"))
    max_plausible_speed_knots: float = float(os.getenv("MAX_PLAUSIBLE_SPEED_KNOTS", "45"))
    sar_match_window_minutes: int = int(os.getenv("SAR_MATCH_WINDOW_MINUTES", "30"))
    sar_match_distance_km: float = float(os.getenv("SAR_MATCH_DISTANCE_KM", "8"))
    dark_confidence_floor: float = float(os.getenv("DARK_CONFIDENCE_FLOOR", "0.65"))
    default_seed: int = int(os.getenv("SEAWATCH_DEFAULT_SEED", "42"))


settings = Settings()

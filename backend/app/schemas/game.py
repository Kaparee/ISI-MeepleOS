import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class GameSearchItem(BaseModel):
    id: uuid.UUID
    bgg_id: int
    title: str
    polish_title: str | None = None
    year_published: int | None = None
    min_player: int | None = None
    max_player: int | None = None
    optimal_playtime: int | None = None
    weight: float | None = None
    thumbnail_url: str | None = None
    available_copies: int = 0
    model_config = ConfigDict(from_attributes=True)

class DurationPredictionRequest(BaseModel):
    players_count: int = Field(ge=1, le=20)
    new_players_count: int = Field(default=0, ge=0, le=20)

class DurationFactor(BaseModel):
    label: str
    impact_minutes: float

class DurationPredictionResponse(BaseModel):
    game_id: uuid.UUID
    title: str
    players_count: int
    new_players_count: int
    new_players_ratio : float
    predicted_duration_minutes: int
    base_time: int
    delta_minutes: int
    predicted_ratio: float | None = None
    will_extend: bool
    interval_low_minutes: int | None = None
    interval_high_minutes: int | None = None
    conformal_coverage: float | None = None
    was_clamped: bool = False
    baseline_minutes: float | None = None
    factors: list[DurationFactor] = Field(default_factory=list)

class GameSearchResponse(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    items: list[GameSearchItem]
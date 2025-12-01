from __future__ import annotations

import os
from typing import Optional
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )
    
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    google_cloud_project: Optional[str] = Field(default=None, alias="GOOGLE_CLOUD_PROJECT")
    google_cloud_location: str = Field(default="us-central1", alias="GOOGLE_CLOUD_LOCATION")
    
    gemini_model: str = Field(default="gemini-2.0-flash", alias="GEMINI_MODEL")
    gemini_temperature: float = Field(default=0.7, alias="GEMINI_TEMPERATURE")
    gemini_max_tokens: int = Field(default=4096, alias="GEMINI_MAX_TOKENS")
    
    max_negotiation_iterations: int = Field(default=5, alias="MAX_NEGOTIATION_ITERATIONS")
    quality_threshold: float = Field(default=70.0, alias="QUALITY_THRESHOLD")
    
    enable_memory_bank: bool = Field(default=False, alias="ENABLE_MEMORY_BANK")
    memory_bank_collection: str = Field(default="future_self_council", alias="MEMORY_BANK_COLLECTION")
    
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_format: str = Field(default="json", alias="LOG_FORMAT")
    enable_tracing: bool = Field(default=True, alias="ENABLE_TRACING")
    
    default_break_duration_minutes: int = Field(default=15, alias="DEFAULT_BREAK_DURATION")
    min_task_gap_minutes: int = Field(default=5, alias="MIN_TASK_GAP")
    work_block_max_minutes: int = Field(default=90, alias="WORK_BLOCK_MAX_MINUTES")
    
    carbon_factor_car_per_km: float = Field(default=0.21, alias="CARBON_FACTOR_CAR")
    carbon_factor_transit_per_km: float = Field(default=0.089, alias="CARBON_FACTOR_TRANSIT")
    carbon_factor_delivery_meal: float = Field(default=2.5, alias="CARBON_FACTOR_DELIVERY")
    carbon_factor_home_meal: float = Field(default=0.5, alias="CARBON_FACTOR_HOME_MEAL")
    
    @property
    def is_cloud_deployment(self) -> bool:
        return self.google_cloud_project is not None


@lru_cache()
def get_settings() -> Settings:
    return Settings()


AGENT_ROLES = {
    "orchestrator": {
        "name": "Orchestrator",
        "description": "Coordinates the council of future selves and manages the negotiation loop",
        "weight": 1.0
    },
    "present_self": {
        "name": "Present Self",
        "description": "Advocates for immediate comfort, lower effort, and enjoyable activities",
        "weight": 0.15
    },
    "career_future": {
        "name": "Career Future Self",
        "description": "Prioritizes learning, deep work, career growth, and portfolio building",
        "weight": 0.30
    },
    "health_future": {
        "name": "Health Future Self",
        "description": "Enforces sleep, breaks, exercise, and realistic workloads",
        "weight": 0.30
    },
    "planet_budget_future": {
        "name": "Planet & Budget Future Self",
        "description": "Minimizes carbon footprint and unnecessary expenses",
        "weight": 0.25
    }
}


SCORING_WEIGHTS = {
    "comfort": 0.15,
    "career": 0.25,
    "health": 0.25,
    "sustainability": 0.15,
    "feasibility": 0.20
}


CATEGORY_ENERGY_MAP = {
    "work": 7,
    "learning": 8,
    "health": 5,
    "personal": 4,
    "social": 5,
    "errands": 4,
    "rest": 2
}


TIME_OF_DAY_ENERGY = {
    "early_morning": (5, 8, 6),
    "morning": (8, 12, 9),
    "early_afternoon": (12, 14, 6),
    "afternoon": (14, 17, 7),
    "evening": (17, 21, 5),
    "night": (21, 24, 3)
}

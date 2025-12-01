from __future__ import annotations

import uuid
from datetime import datetime, date, time, timedelta
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class TaskCategory(str, Enum):
    WORK = "work"
    LEARNING = "learning"
    HEALTH = "health"
    PERSONAL = "personal"
    SOCIAL = "social"
    ERRANDS = "errands"
    REST = "rest"


class TaskPriority(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class TransportMode(str, Enum):
    WALK = "walk"
    BIKE = "bike"
    PUBLIC_TRANSIT = "public_transit"
    CAR = "car"
    REMOTE = "remote"


class MealType(str, Enum):
    HOME_COOKED = "home_cooked"
    DELIVERY = "delivery"
    RESTAURANT = "restaurant"
    MEAL_PREP = "meal_prep"


class Task(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    title: str
    category: TaskCategory
    duration_minutes: int = Field(ge=5, le=480)
    deadline: Optional[datetime] = None
    priority: TaskPriority = TaskPriority.MEDIUM
    location: Optional[str] = None
    transport_mode: TransportMode = TransportMode.REMOTE
    is_flexible: bool = True
    preferred_time: Optional[str] = None
    energy_level_required: int = Field(default=5, ge=1, le=10)
    
    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v % 5 != 0:
            return (v // 5 + 1) * 5
        return v


class TimeWindow(BaseModel):
    start: time
    end: time
    date: date
    
    @property
    def duration_minutes(self) -> int:
        start_dt = datetime.combine(self.date, self.start)
        end_dt = datetime.combine(self.date, self.end)
        return int((end_dt - start_dt).total_seconds() / 60)


class TimeBlock(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    task_id: Optional[str] = None
    task_title: str
    category: TaskCategory
    start_time: datetime
    end_time: datetime
    is_break: bool = False
    justification: dict[str, str] = Field(default_factory=dict)
    
    @property
    def duration_minutes(self) -> int:
        return int((self.end_time - self.start_time).total_seconds() / 60)


class HardConstraint(BaseModel):
    name: str
    description: str
    constraint_type: str
    value: str | int | float


class SoftPreference(BaseModel):
    name: str
    description: str
    preference_type: str
    value: str | int | float
    weight: float = Field(default=1.0, ge=0, le=1)


class UserConstraints(BaseModel):
    available_windows: list[TimeWindow] = Field(default_factory=list)
    hard_constraints: list[HardConstraint] = Field(default_factory=list)
    soft_preferences: list[SoftPreference] = Field(default_factory=list)
    min_sleep_hours: float = Field(default=7.0, ge=4, le=12)
    max_work_hours_per_day: float = Field(default=8.0, ge=1, le=16)
    min_break_minutes_per_work_hour: int = Field(default=10, ge=0, le=30)
    exercise_minutes_per_day: int = Field(default=30, ge=0, le=180)


class ScoreVector(BaseModel):
    comfort: float = Field(ge=0, le=100)
    career: float = Field(ge=0, le=100)
    health: float = Field(ge=0, le=100)
    sustainability: float = Field(ge=0, le=100)
    feasibility: float = Field(ge=0, le=100)
    
    @property
    def composite_score(self) -> float:
        weights = {
            "comfort": 0.15,
            "career": 0.25,
            "health": 0.25,
            "sustainability": 0.15,
            "feasibility": 0.20
        }
        return sum(
            getattr(self, dim) * weight 
            for dim, weight in weights.items()
        )


class AgentFeedback(BaseModel):
    agent_name: str
    proposed_changes: list[dict] = Field(default_factory=list)
    vetoed_blocks: list[str] = Field(default_factory=list)
    annotations: dict[str, str] = Field(default_factory=dict)
    satisfaction_score: float = Field(ge=0, le=100)
    reasoning: str


class Schedule(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    date_range_start: date
    date_range_end: date
    time_blocks: list[TimeBlock] = Field(default_factory=list)
    unscheduled_tasks: list[str] = Field(default_factory=list)
    scores: Optional[ScoreVector] = None
    agent_feedback: list[AgentFeedback] = Field(default_factory=list)
    iteration_count: int = 0
    created_at: datetime = Field(default_factory=datetime.now)
    
    def get_blocks_for_date(self, target_date: date) -> list[TimeBlock]:
        return [
            block for block in self.time_blocks 
            if block.start_time.date() == target_date
        ]
    
    def has_conflicts(self) -> bool:
        sorted_blocks = sorted(self.time_blocks, key=lambda b: b.start_time)
        for i in range(len(sorted_blocks) - 1):
            if sorted_blocks[i].end_time > sorted_blocks[i + 1].start_time:
                return True
        return False


class CarbonEstimate(BaseModel):
    transport_kg_co2: float
    food_kg_co2: float
    total_kg_co2: float
    estimated_cost_usd: float
    recommendations: list[str] = Field(default_factory=list)


class PlanningRequest(BaseModel):
    tasks: list[Task]
    constraints: UserConstraints
    planning_horizon_days: int = Field(default=1, ge=1, le=7)
    max_iterations: int = Field(default=5, ge=1, le=10)
    quality_threshold: float = Field(default=70.0, ge=0, le=100)


class PlanningResult(BaseModel):
    schedule: Schedule
    carbon_estimate: CarbonEstimate
    iterations_used: int
    final_score: float
    agent_consensus: dict[str, float]
    execution_time_seconds: float


class MetricEntry(BaseModel):
    timestamp: datetime = Field(default_factory=datetime.now)
    metric_name: str
    metric_value: float | int | str
    metadata: dict = Field(default_factory=dict)


class SessionContext(BaseModel):
    session_id: str
    user_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    last_activity: datetime = Field(default_factory=datetime.now)
    planning_history: list[str] = Field(default_factory=list)
    user_preferences_learned: dict = Field(default_factory=dict)
    task_completion_stats: dict = Field(default_factory=dict)


class UserProfile(BaseModel):
    user_id: str
    name: Optional[str] = None
    default_constraints: Optional[UserConstraints] = None
    historical_completion_rate: float = Field(default=0.0, ge=0, le=1)
    preferred_work_style: Optional[str] = None
    carbon_budget_monthly_kg: float = Field(default=100.0, ge=0)
    financial_budget_monthly_usd: float = Field(default=500.0, ge=0)

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional
from datetime import datetime

from future_self_council.models import (
    Schedule,
    AgentFeedback,
    ScoreVector,
    UserConstraints,
    TimeBlock,
)
from future_self_council.config import AGENT_ROLES
from future_self_council.logging_config import get_logger, LogContext


class BaseSubAgent(ABC):
    def __init__(
        self,
        agent_id: str,
        name: str,
        description: str,
        weight: float = 1.0
    ):
        self.agent_id = agent_id
        self.name = name
        self.description = description
        self.weight = weight
        self.logger = get_logger(f"agents.{agent_id}")
    
    @abstractmethod
    def evaluate_schedule(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> AgentFeedback:
        pass
    
    @abstractmethod
    def propose_changes(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> list[dict]:
        pass
    
    @abstractmethod
    def get_satisfaction_score(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> float:
        pass
    
    def get_system_prompt(self) -> str:
        return f"""You are {self.name}, a specialized agent in the Future Self Council.

Your role: {self.description}

You evaluate schedules and provide feedback from your unique perspective.
You may propose changes to improve the schedule according to your priorities.
You collaborate with other agents to find a balanced plan.

When providing feedback:
1. Be specific about which time blocks concern you
2. Explain your reasoning clearly
3. Suggest concrete alternatives when proposing changes
4. Assign a satisfaction score from 0-100 based on how well the schedule aligns with your priorities
"""
    
    def format_schedule_for_review(self, schedule: Schedule) -> str:
        lines = [
            f"Schedule ID: {schedule.id}",
            f"Date Range: {schedule.date_range_start} to {schedule.date_range_end}",
            "",
            "Time Blocks:",
        ]
        
        for block in sorted(schedule.time_blocks, key=lambda b: b.start_time):
            status = "[BREAK]" if block.is_break else ""
            lines.append(
                f"  - {block.start_time.strftime('%Y-%m-%d %H:%M')} - "
                f"{block.end_time.strftime('%H:%M')}: {block.task_title} "
                f"({block.category.value}) {status}"
            )
        
        if schedule.unscheduled_tasks:
            lines.extend([
                "",
                f"Unscheduled Tasks: {len(schedule.unscheduled_tasks)} items"
            ])
        
        if schedule.scores:
            lines.extend([
                "",
                "Current Scores:",
                f"  Comfort: {schedule.scores.comfort:.1f}",
                f"  Career: {schedule.scores.career:.1f}",
                f"  Health: {schedule.scores.health:.1f}",
                f"  Sustainability: {schedule.scores.sustainability:.1f}",
                f"  Feasibility: {schedule.scores.feasibility:.1f}",
                f"  Composite: {schedule.scores.composite_score:.1f}"
            ])
        
        return "\n".join(lines)
    
    def _create_feedback(
        self,
        satisfaction: float,
        reasoning: str,
        proposed_changes: list[dict] = None,
        vetoed_blocks: list[str] = None,
        annotations: dict[str, str] = None
    ) -> AgentFeedback:
        return AgentFeedback(
            agent_name=self.name,
            proposed_changes=proposed_changes or [],
            vetoed_blocks=vetoed_blocks or [],
            annotations=annotations or {},
            satisfaction_score=satisfaction,
            reasoning=reasoning
        )
    
    def _calculate_work_minutes(self, schedule: Schedule) -> int:
        from future_self_council.models import TaskCategory
        return sum(
            b.duration_minutes for b in schedule.time_blocks
            if b.category in [TaskCategory.WORK, TaskCategory.LEARNING] and not b.is_break
        )
    
    def _calculate_break_minutes(self, schedule: Schedule) -> int:
        return sum(b.duration_minutes for b in schedule.time_blocks if b.is_break)
    
    def _get_blocks_by_category(
        self, 
        schedule: Schedule, 
        categories: list
    ) -> list[TimeBlock]:
        return [
            b for b in schedule.time_blocks 
            if b.category in categories and not b.is_break
        ]

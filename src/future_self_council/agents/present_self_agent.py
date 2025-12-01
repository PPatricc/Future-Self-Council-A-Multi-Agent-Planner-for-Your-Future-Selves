from __future__ import annotations

from typing import Optional

from future_self_council.models import (
    Schedule,
    AgentFeedback,
    UserConstraints,
    TaskCategory,
)
from future_self_council.agents.base_agent import BaseSubAgent
from future_self_council.config import AGENT_ROLES, CATEGORY_ENERGY_MAP, TIME_OF_DAY_ENERGY
from future_self_council.logging_config import LogContext


class PresentSelfAgent(BaseSubAgent):
    def __init__(self):
        config = AGENT_ROLES["present_self"]
        super().__init__(
            agent_id="present_self",
            name=config["name"],
            description=config["description"],
            weight=config["weight"]
        )
    
    def evaluate_schedule(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> AgentFeedback:
        with LogContext(agent_name=self.name):
            satisfaction = self.get_satisfaction_score(schedule, constraints)
            proposed_changes = self.propose_changes(schedule, constraints)
            
            vetoed_blocks = []
            annotations = {}
            
            for block in schedule.time_blocks:
                if block.is_break:
                    continue
                
                if block.start_time.hour < 8:
                    vetoed_blocks.append(block.id)
                    annotations[block.id] = "Too early - consider moving to a later time"
                
                if block.end_time.hour >= 21:
                    annotations[block.id] = "Late evening task - may affect wind-down time"
                
                energy_required = CATEGORY_ENERGY_MAP.get(block.category.value, 5)
                if energy_required >= 8:
                    hour = block.start_time.hour
                    time_energy = self._get_time_energy(hour)
                    if time_energy < 5:
                        annotations[block.id] = "High-energy task scheduled during low-energy period"
            
            reasoning = self._generate_reasoning(schedule, satisfaction)
            
            self.logger.info(f"Evaluated schedule: satisfaction={satisfaction:.1f}")
            
            return self._create_feedback(
                satisfaction=satisfaction,
                reasoning=reasoning,
                proposed_changes=proposed_changes,
                vetoed_blocks=vetoed_blocks,
                annotations=annotations
            )
    
    def propose_changes(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> list[dict]:
        changes = []
        
        work_minutes = self._calculate_work_minutes(schedule)
        if work_minutes > 6 * 60:
            excess = work_minutes - 6 * 60
            changes.append({
                "type": "reduce_workload",
                "description": f"Consider reducing work time by {excess} minutes for better balance",
                "priority": "medium"
            })
        
        break_minutes = self._calculate_break_minutes(schedule)
        if work_minutes > 0 and break_minutes / work_minutes < 0.1:
            changes.append({
                "type": "add_breaks",
                "description": "Add more breaks - current break ratio is below 10%",
                "priority": "high"
            })
        
        high_effort_tasks = [
            b for b in schedule.time_blocks
            if CATEGORY_ENERGY_MAP.get(b.category.value, 5) >= 7 and not b.is_break
        ]
        
        if len(high_effort_tasks) >= 3:
            changes.append({
                "type": "spread_effort",
                "description": "Consider spreading high-effort tasks across multiple days",
                "priority": "medium"
            })
        
        early_tasks = [
            b for b in schedule.time_blocks
            if b.start_time.hour < 9 and not b.is_break
        ]
        if early_tasks:
            for task in early_tasks:
                changes.append({
                    "type": "reschedule",
                    "block_id": task.id,
                    "description": f"Move '{task.task_title}' to 9 AM or later",
                    "priority": "low"
                })
        
        return changes
    
    def get_satisfaction_score(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> float:
        if not schedule.time_blocks:
            return 50.0
        
        score = 70.0
        
        work_minutes = self._calculate_work_minutes(schedule)
        if work_minutes <= 4 * 60:
            score += 15
        elif work_minutes <= 6 * 60:
            score += 5
        elif work_minutes > 8 * 60:
            score -= min(25, (work_minutes - 8 * 60) / 12)
        
        break_minutes = self._calculate_break_minutes(schedule)
        if break_minutes >= 60:
            score += 10
        elif break_minutes >= 30:
            score += 5
        
        rest_blocks = self._get_blocks_by_category(schedule, [TaskCategory.REST, TaskCategory.PERSONAL])
        if rest_blocks:
            score += 5
        
        personal_blocks = self._get_blocks_by_category(schedule, [TaskCategory.PERSONAL, TaskCategory.SOCIAL])
        if personal_blocks:
            score += 5
        
        early_starts = sum(
            1 for b in schedule.time_blocks 
            if b.start_time.hour < 8 and not b.is_break
        )
        score -= early_starts * 5
        
        late_ends = sum(
            1 for b in schedule.time_blocks 
            if b.end_time.hour >= 21 and not b.is_break
        )
        score -= late_ends * 3
        
        return max(0, min(100, score))
    
    def _get_time_energy(self, hour: int) -> int:
        for period, (start_h, end_h, energy) in TIME_OF_DAY_ENERGY.items():
            if start_h <= hour < end_h:
                return energy
        return 5
    
    def _generate_reasoning(self, schedule: Schedule, satisfaction: float) -> str:
        work_minutes = self._calculate_work_minutes(schedule)
        break_minutes = self._calculate_break_minutes(schedule)
        
        parts = []
        
        if satisfaction >= 80:
            parts.append("This schedule respects work-life balance well.")
        elif satisfaction >= 60:
            parts.append("This schedule is acceptable but could be more balanced.")
        else:
            parts.append("This schedule feels overwhelming and needs adjustment.")
        
        if work_minutes > 6 * 60:
            parts.append(f"Work time ({work_minutes // 60}h {work_minutes % 60}m) is quite high.")
        
        if break_minutes < 30:
            parts.append("More breaks would help maintain energy throughout the day.")
        
        early_tasks = [b for b in schedule.time_blocks if b.start_time.hour < 8 and not b.is_break]
        if early_tasks:
            parts.append(f"{len(early_tasks)} tasks start before 8 AM - consider later starts.")
        
        return " ".join(parts)
    
    def get_system_prompt(self) -> str:
        base = super().get_system_prompt()
        return base + """

Your specific priorities as Present Self:
1. Minimize excessive effort and overwork
2. Ensure adequate breaks and rest periods
3. Avoid very early morning or late night tasks
4. Balance work with personal and social activities
5. Match high-energy tasks with high-energy times of day

You advocate for the user's immediate wellbeing and comfort, while acknowledging
that some effort is necessary for long-term goals.
"""

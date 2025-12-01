from __future__ import annotations

from typing import Optional

from future_self_council.models import (
    Schedule,
    AgentFeedback,
    UserConstraints,
    TaskCategory,
)
from future_self_council.agents.base_agent import BaseSubAgent
from future_self_council.config import AGENT_ROLES
from future_self_council.logging_config import LogContext


class CareerFutureAgent(BaseSubAgent):
    def __init__(self):
        config = AGENT_ROLES["career_future"]
        super().__init__(
            agent_id="career_future",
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
            
            career_blocks = self._get_blocks_by_category(
                schedule, 
                [TaskCategory.WORK, TaskCategory.LEARNING]
            )
            
            morning_slots = [
                b for b in career_blocks 
                if 8 <= b.start_time.hour < 12
            ]
            
            for block in morning_slots:
                annotations[block.id] = "Good placement - morning is optimal for deep work"
            
            afternoon_career = [
                b for b in career_blocks 
                if 14 <= b.start_time.hour < 17
            ]
            for block in afternoon_career:
                annotations[block.id] = "Afternoon deep work - ensure you had lunch break"
            
            learning_blocks = self._get_blocks_by_category(schedule, [TaskCategory.LEARNING])
            if not learning_blocks:
                annotations["global"] = "No learning time scheduled - consider adding skill development"
            
            if schedule.unscheduled_tasks:
                annotations["unscheduled"] = f"Warning: {len(schedule.unscheduled_tasks)} tasks not scheduled"
            
            reasoning = self._generate_reasoning(schedule, satisfaction, career_blocks, learning_blocks)
            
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
        
        career_blocks = self._get_blocks_by_category(
            schedule, 
            [TaskCategory.WORK, TaskCategory.LEARNING]
        )
        career_minutes = sum(b.duration_minutes for b in career_blocks)
        
        if career_minutes < 2 * 60:
            changes.append({
                "type": "add_career_time",
                "description": "Schedule at least 2 hours for career/learning activities",
                "priority": "high"
            })
        
        learning_blocks = self._get_blocks_by_category(schedule, [TaskCategory.LEARNING])
        learning_minutes = sum(b.duration_minutes for b in learning_blocks)
        
        if learning_minutes < 30:
            changes.append({
                "type": "add_learning",
                "description": "Add at least 30 minutes of dedicated learning time",
                "priority": "high"
            })
        
        morning_career = [
            b for b in career_blocks 
            if 8 <= b.start_time.hour < 12
        ]
        
        if career_blocks and not morning_career:
            changes.append({
                "type": "reschedule_to_morning",
                "description": "Move some career tasks to morning hours (8-12) for peak productivity",
                "priority": "medium"
            })
        
        afternoon_work = [
            b for b in career_blocks 
            if 13 <= b.start_time.hour < 17
        ]
        
        consecutive_afternoon = 0
        for block in sorted(afternoon_work, key=lambda b: b.start_time):
            consecutive_afternoon += block.duration_minutes
        
        if consecutive_afternoon > 180:
            changes.append({
                "type": "split_afternoon_work",
                "description": "Break up afternoon work blocks - add a short break or switch tasks",
                "priority": "low"
            })
        
        if schedule.unscheduled_tasks:
            changes.append({
                "type": "schedule_remaining",
                "description": f"Find time for {len(schedule.unscheduled_tasks)} unscheduled tasks",
                "priority": "high"
            })
        
        return changes
    
    def get_satisfaction_score(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> float:
        if not schedule.time_blocks:
            return 30.0
        
        score = 50.0
        
        career_blocks = self._get_blocks_by_category(
            schedule, 
            [TaskCategory.WORK, TaskCategory.LEARNING]
        )
        career_minutes = sum(b.duration_minutes for b in career_blocks)
        
        if career_minutes >= 4 * 60:
            score += 25
        elif career_minutes >= 3 * 60:
            score += 15
        elif career_minutes >= 2 * 60:
            score += 5
        else:
            score -= 15
        
        learning_blocks = self._get_blocks_by_category(schedule, [TaskCategory.LEARNING])
        learning_minutes = sum(b.duration_minutes for b in learning_blocks)
        
        if learning_minutes >= 60:
            score += 15
        elif learning_minutes >= 30:
            score += 10
        elif learning_minutes >= 15:
            score += 5
        else:
            score -= 5
        
        morning_career = [
            b for b in career_blocks 
            if 8 <= b.start_time.hour < 12
        ]
        if morning_career:
            score += 10
        
        if not schedule.unscheduled_tasks:
            score += 10
        else:
            score -= len(schedule.unscheduled_tasks) * 5
        
        deep_work_blocks = [
            b for b in career_blocks 
            if b.duration_minutes >= 60
        ]
        score += min(10, len(deep_work_blocks) * 5)
        
        return max(0, min(100, score))
    
    def _generate_reasoning(
        self,
        schedule: Schedule,
        satisfaction: float,
        career_blocks: list,
        learning_blocks: list
    ) -> str:
        career_minutes = sum(b.duration_minutes for b in career_blocks)
        learning_minutes = sum(b.duration_minutes for b in learning_blocks)
        
        parts = []
        
        if satisfaction >= 80:
            parts.append("Excellent schedule for career growth.")
        elif satisfaction >= 60:
            parts.append("Decent allocation for career activities.")
        else:
            parts.append("This schedule underinvests in career development.")
        
        parts.append(f"Career time: {career_minutes // 60}h {career_minutes % 60}m.")
        parts.append(f"Learning time: {learning_minutes // 60}h {learning_minutes % 60}m.")
        
        morning_blocks = [b for b in career_blocks if 8 <= b.start_time.hour < 12]
        if morning_blocks:
            parts.append("Good use of morning hours for focused work.")
        else:
            parts.append("Consider scheduling deep work in the morning.")
        
        if schedule.unscheduled_tasks:
            parts.append(f"Warning: {len(schedule.unscheduled_tasks)} tasks couldn't be scheduled.")
        
        return " ".join(parts)
    
    def get_system_prompt(self) -> str:
        base = super().get_system_prompt()
        return base + """

Your specific priorities as Career Future Self:
1. Ensure dedicated time for deep work and focused tasks
2. Prioritize learning and skill development
3. Schedule career tasks during peak cognitive hours (morning preferred)
4. Ensure all important career tasks get scheduled
5. Allow for blocks of uninterrupted focus time (60+ minutes)

You advocate for the user's professional growth and long-term career success,
understanding that consistent effort compounds over time.
"""

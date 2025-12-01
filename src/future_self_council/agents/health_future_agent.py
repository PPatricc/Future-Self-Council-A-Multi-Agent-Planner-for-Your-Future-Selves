from __future__ import annotations

from typing import Optional
from datetime import time

from future_self_council.models import (
    Schedule,
    AgentFeedback,
    UserConstraints,
    TaskCategory,
)
from future_self_council.agents.base_agent import BaseSubAgent
from future_self_council.config import AGENT_ROLES
from future_self_council.logging_config import LogContext


class HealthFutureAgent(BaseSubAgent):
    def __init__(self):
        config = AGENT_ROLES["health_future"]
        super().__init__(
            agent_id="health_future",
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
            
            sorted_work = sorted(
                [b for b in schedule.time_blocks if not b.is_break],
                key=lambda b: b.start_time
            )
            
            consecutive_work = 0
            last_end = None
            
            for block in sorted_work:
                if last_end is None:
                    consecutive_work = block.duration_minutes
                else:
                    gap = (block.start_time - last_end).total_seconds() / 60
                    if gap < 15:
                        consecutive_work += block.duration_minutes
                    else:
                        consecutive_work = block.duration_minutes
                
                if consecutive_work > 120:
                    annotations[block.id] = f"Extended work stretch ({consecutive_work}min) - needs break"
                    if consecutive_work > 180:
                        vetoed_blocks.append(block.id)
                
                last_end = block.end_time
            
            for block in schedule.time_blocks:
                if block.is_break:
                    continue
                
                if block.end_time.hour >= 22:
                    vetoed_blocks.append(block.id)
                    annotations[block.id] = "Task extends past 10 PM - will affect sleep"
                elif block.end_time.hour >= 21:
                    annotations[block.id] = "Late task - ensure time for wind-down before bed"
            
            health_blocks = self._get_blocks_by_category(schedule, [TaskCategory.HEALTH])
            if not health_blocks:
                annotations["health"] = "No exercise or health activities scheduled"
            else:
                for block in health_blocks:
                    annotations[block.id] = "Good - health activity scheduled"
            
            reasoning = self._generate_reasoning(schedule, satisfaction, constraints)
            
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
        
        target_exercise = 30
        if constraints:
            target_exercise = constraints.exercise_minutes_per_day
        
        health_blocks = self._get_blocks_by_category(schedule, [TaskCategory.HEALTH])
        health_minutes = sum(b.duration_minutes for b in health_blocks)
        
        if health_minutes < target_exercise:
            deficit = target_exercise - health_minutes
            changes.append({
                "type": "add_exercise",
                "description": f"Add {deficit} minutes of exercise/health activity",
                "priority": "high"
            })
        
        work_minutes = self._calculate_work_minutes(schedule)
        break_minutes = self._calculate_break_minutes(schedule)
        
        if work_minutes > 0:
            target_breaks = (work_minutes / 60) * 10
            if break_minutes < target_breaks:
                changes.append({
                    "type": "add_breaks",
                    "description": f"Add {int(target_breaks - break_minutes)} minutes of breaks",
                    "priority": "high"
                })
        
        late_blocks = [
            b for b in schedule.time_blocks 
            if b.end_time.hour >= 21 and not b.is_break
        ]
        
        for block in late_blocks:
            changes.append({
                "type": "reschedule_earlier",
                "block_id": block.id,
                "description": f"Move '{block.task_title}' earlier - ends at {block.end_time.strftime('%H:%M')}",
                "priority": "high" if block.end_time.hour >= 22 else "medium"
            })
        
        sorted_work = sorted(
            [b for b in schedule.time_blocks if not b.is_break],
            key=lambda b: b.start_time
        )
        
        consecutive = 0
        stretch_start = None
        
        for i, block in enumerate(sorted_work):
            if i == 0:
                consecutive = block.duration_minutes
                stretch_start = block
                continue
            
            prev_end = sorted_work[i-1].end_time
            gap = (block.start_time - prev_end).total_seconds() / 60
            
            if gap < 15:
                consecutive += block.duration_minutes
            else:
                consecutive = block.duration_minutes
                stretch_start = block
            
            if consecutive > 120:
                changes.append({
                    "type": "insert_break",
                    "description": f"Insert 15-min break before '{block.task_title}' - {consecutive}min continuous work",
                    "after_block_id": sorted_work[i-1].id,
                    "priority": "high"
                })
                consecutive = block.duration_minutes
        
        if work_minutes > 8 * 60:
            excess = work_minutes - 8 * 60
            changes.append({
                "type": "reduce_work",
                "description": f"Reduce work by {excess // 60}h {excess % 60}m - exceeds 8 hour limit",
                "priority": "high"
            })
        
        return changes
    
    def get_satisfaction_score(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> float:
        if not schedule.time_blocks:
            return 50.0
        
        score = 60.0
        
        health_blocks = self._get_blocks_by_category(schedule, [TaskCategory.HEALTH])
        health_minutes = sum(b.duration_minutes for b in health_blocks)
        
        target_exercise = 30
        if constraints:
            target_exercise = constraints.exercise_minutes_per_day
        
        if health_minutes >= target_exercise:
            score += 20
        elif health_minutes >= target_exercise * 0.5:
            score += 10
        else:
            score -= 10
        
        work_minutes = self._calculate_work_minutes(schedule)
        break_minutes = self._calculate_break_minutes(schedule)
        
        if work_minutes > 0:
            break_ratio = break_minutes / work_minutes
            if break_ratio >= 0.15:
                score += 15
            elif break_ratio >= 0.10:
                score += 10
            elif break_ratio >= 0.05:
                score += 5
            else:
                score -= 15
        
        if work_minutes > 8 * 60:
            excess = work_minutes - 8 * 60
            score -= min(25, excess / 12)
        elif work_minutes <= 6 * 60:
            score += 5
        
        late_blocks = [
            b for b in schedule.time_blocks 
            if b.end_time.hour >= 21 and not b.is_break
        ]
        for block in late_blocks:
            if block.end_time.hour >= 22:
                score -= 15
            else:
                score -= 5
        
        sorted_work = sorted(
            [b for b in schedule.time_blocks if not b.is_break],
            key=lambda b: b.start_time
        )
        
        max_consecutive = 0
        consecutive = 0
        
        for i, block in enumerate(sorted_work):
            if i == 0:
                consecutive = block.duration_minutes
                continue
            
            prev_end = sorted_work[i-1].end_time
            gap = (block.start_time - prev_end).total_seconds() / 60
            
            if gap < 15:
                consecutive += block.duration_minutes
            else:
                max_consecutive = max(max_consecutive, consecutive)
                consecutive = block.duration_minutes
        
        max_consecutive = max(max_consecutive, consecutive)
        
        if max_consecutive > 180:
            score -= 15
        elif max_consecutive > 120:
            score -= 10
        
        return max(0, min(100, score))
    
    def _generate_reasoning(
        self,
        schedule: Schedule,
        satisfaction: float,
        constraints: Optional[UserConstraints] = None
    ) -> str:
        work_minutes = self._calculate_work_minutes(schedule)
        break_minutes = self._calculate_break_minutes(schedule)
        health_blocks = self._get_blocks_by_category(schedule, [TaskCategory.HEALTH])
        health_minutes = sum(b.duration_minutes for b in health_blocks)
        
        parts = []
        
        if satisfaction >= 80:
            parts.append("This schedule supports good health habits.")
        elif satisfaction >= 60:
            parts.append("This schedule is acceptable but has health concerns.")
        else:
            parts.append("This schedule poses significant health risks.")
        
        if work_minutes > 8 * 60:
            parts.append(f"Work time ({work_minutes // 60}h) exceeds healthy limit of 8 hours.")
        
        if work_minutes > 0:
            break_ratio = break_minutes / work_minutes * 100
            if break_ratio < 10:
                parts.append(f"Break ratio is only {break_ratio:.0f}% - aim for at least 10%.")
        
        target = constraints.exercise_minutes_per_day if constraints else 30
        if health_minutes < target:
            parts.append(f"Only {health_minutes}min exercise scheduled (target: {target}min).")
        else:
            parts.append(f"Good: {health_minutes}min exercise meets target.")
        
        late_blocks = [b for b in schedule.time_blocks if b.end_time.hour >= 21 and not b.is_break]
        if late_blocks:
            parts.append(f"{len(late_blocks)} tasks end after 9 PM - protect sleep time.")
        
        return " ".join(parts)
    
    def get_system_prompt(self) -> str:
        base = super().get_system_prompt()
        return base + """

Your specific priorities as Health Future Self:
1. Ensure adequate sleep protection (no work after 10 PM)
2. Enforce regular breaks during work (10-15 min per hour of work)
3. Require daily exercise or movement time
4. Prevent excessive continuous work stretches (max 90-120 min without break)
5. Keep total work under 8 hours per day

You advocate for sustainable productivity that doesn't sacrifice health.
Short-term gains from overwork always lead to long-term losses.
"""

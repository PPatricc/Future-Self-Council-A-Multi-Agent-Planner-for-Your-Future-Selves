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
from future_self_council.tools.carbon_budget_tools import (
    estimate_carbon_footprint,
    estimate_daily_cost,
    suggest_sustainable_alternatives,
)
from future_self_council.logging_config import LogContext


class PlanetBudgetFutureAgent(BaseSubAgent):
    def __init__(self):
        config = AGENT_ROLES["planet_budget_future"]
        super().__init__(
            agent_id="planet_budget_future",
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
            
            carbon_estimate = estimate_carbon_footprint(schedule)
            cost_estimate = estimate_daily_cost(schedule)
            
            annotations["carbon_total"] = f"Total CO2: {carbon_estimate.total_kg_co2:.2f} kg"
            annotations["cost_total"] = f"Estimated cost: ${cost_estimate['total']:.2f}"
            
            errands = self._get_blocks_by_category(schedule, [TaskCategory.ERRANDS])
            if len(errands) > 3:
                for i, block in enumerate(errands[3:]):
                    annotations[block.id] = "Consider combining with other errands"
            
            for rec in carbon_estimate.recommendations:
                annotations[f"rec_{len(annotations)}"] = rec
            
            reasoning = self._generate_reasoning(
                schedule, 
                satisfaction, 
                carbon_estimate, 
                cost_estimate
            )
            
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
        
        sustainable_alternatives = suggest_sustainable_alternatives(schedule)
        
        for alt in sustainable_alternatives:
            changes.append({
                "type": alt["type"],
                "description": alt["description"],
                "potential_carbon_savings_kg": alt.get("potential_carbon_savings_kg", 0),
                "potential_cost_savings_usd": alt.get("potential_cost_savings_usd", 0),
                "priority": "medium"
            })
        
        errands = self._get_blocks_by_category(schedule, [TaskCategory.ERRANDS])
        if len(errands) >= 2:
            changes.append({
                "type": "batch_errands",
                "description": f"Combine {len(errands)} errands into fewer trips to reduce emissions",
                "priority": "high"
            })
        
        social_blocks = self._get_blocks_by_category(schedule, [TaskCategory.SOCIAL])
        virtual_candidates = [
            b for b in social_blocks 
            if "meeting" in b.task_title.lower() or "call" in b.task_title.lower()
        ]
        
        for block in virtual_candidates:
            if "virtual" not in block.task_title.lower() and "remote" not in block.task_title.lower():
                changes.append({
                    "type": "virtual_alternative",
                    "block_id": block.id,
                    "description": f"Consider making '{block.task_title}' virtual if possible",
                    "priority": "low"
                })
        
        remote_work = self._get_blocks_by_category(schedule, [TaskCategory.WORK])
        if remote_work:
            changes.append({
                "type": "remote_work_reminder",
                "description": "Working from home saves ~3kg CO2 per day compared to commuting",
                "priority": "info"
            })
        
        return changes
    
    def get_satisfaction_score(
        self,
        schedule: Schedule,
        constraints: Optional[UserConstraints] = None
    ) -> float:
        if not schedule.time_blocks:
            return 70.0
        
        score = 70.0
        
        carbon_estimate = estimate_carbon_footprint(schedule)
        days = (schedule.date_range_end - schedule.date_range_start).days + 1
        daily_carbon = carbon_estimate.total_kg_co2 / max(1, days)
        
        if daily_carbon <= 2:
            score += 20
        elif daily_carbon <= 4:
            score += 10
        elif daily_carbon <= 6:
            pass
        else:
            score -= min(20, (daily_carbon - 6) * 5)
        
        cost_estimate = estimate_daily_cost(schedule)
        daily_cost = cost_estimate["total"] / max(1, days)
        
        if daily_cost <= 20:
            score += 10
        elif daily_cost <= 40:
            score += 5
        elif daily_cost > 60:
            score -= 10
        
        errands = self._get_blocks_by_category(schedule, [TaskCategory.ERRANDS])
        if len(errands) <= 1:
            score += 5
        elif len(errands) > 3:
            score -= (len(errands) - 3) * 3
        
        home_activities = self._get_blocks_by_category(
            schedule, 
            [TaskCategory.PERSONAL, TaskCategory.REST, TaskCategory.WORK, TaskCategory.LEARNING]
        )
        total_blocks = len([b for b in schedule.time_blocks if not b.is_break])
        
        if total_blocks > 0:
            home_ratio = len(home_activities) / total_blocks
            if home_ratio >= 0.7:
                score += 10
            elif home_ratio >= 0.5:
                score += 5
        
        return max(0, min(100, score))
    
    def _generate_reasoning(
        self,
        schedule: Schedule,
        satisfaction: float,
        carbon_estimate,
        cost_estimate
    ) -> str:
        parts = []
        
        if satisfaction >= 80:
            parts.append("This schedule is environmentally conscious and budget-friendly.")
        elif satisfaction >= 60:
            parts.append("This schedule is acceptable but has room for sustainability improvements.")
        else:
            parts.append("This schedule has significant environmental and cost concerns.")
        
        days = (schedule.date_range_end - schedule.date_range_start).days + 1
        daily_carbon = carbon_estimate.total_kg_co2 / max(1, days)
        daily_cost = cost_estimate["total"] / max(1, days)
        
        parts.append(f"Daily carbon footprint: {daily_carbon:.2f} kg CO2.")
        parts.append(f"Daily estimated cost: ${daily_cost:.2f}.")
        
        if daily_carbon > 5:
            parts.append("Consider reducing travel or batching errands.")
        
        errands = self._get_blocks_by_category(schedule, [TaskCategory.ERRANDS])
        if len(errands) > 2:
            parts.append(f"{len(errands)} separate errands could be combined.")
        
        return " ".join(parts)
    
    def get_system_prompt(self) -> str:
        base = super().get_system_prompt()
        return base + """

Your specific priorities as Planet & Budget Future Self:
1. Minimize carbon footprint from transport (prefer walking, biking, public transit)
2. Encourage batching errands to reduce trips
3. Promote home cooking over delivery/restaurant meals
4. Suggest virtual alternatives when appropriate
5. Track and optimize spending to stay within budget

You advocate for sustainable choices that protect both the planet and the user's
financial wellbeing. Small daily choices compound into significant impact.

Carbon reference points:
- Walking/biking: 0 kg CO2
- Public transit: ~0.089 kg CO2/km
- Car: ~0.21 kg CO2/km
- Food delivery: ~2.5 kg CO2/meal
- Home cooking: ~0.5 kg CO2/meal
"""

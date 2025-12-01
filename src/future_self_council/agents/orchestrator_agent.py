from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional
import json

from google import genai
from google.genai import types

from future_self_council.models import (
    Schedule,
    PlanningRequest,
    PlanningResult,
    UserConstraints,
    Task,
    AgentFeedback,
    CarbonEstimate,
)
from future_self_council.agents.base_agent import BaseSubAgent
from future_self_council.agents.present_self_agent import PresentSelfAgent
from future_self_council.agents.career_future_agent import CareerFutureAgent
from future_self_council.agents.health_future_agent import HealthFutureAgent
from future_self_council.agents.planet_budget_future_agent import PlanetBudgetFutureAgent
from future_self_council.tools.scheduling_tools import (
    build_candidate_schedule,
    detect_conflicts,
    optimize_task_order,
    reschedule_block,
    get_schedule_summary,
)
from future_self_council.tools.score_tools import score_schedule, get_score_breakdown
from future_self_council.tools.carbon_budget_tools import estimate_carbon_footprint
from future_self_council.config import get_settings, AGENT_ROLES
from future_self_council.logging_config import (
    get_logger,
    LogContext,
    get_metrics_collector,
    set_context,
)

logger = get_logger("agents.orchestrator")


class OrchestratorAgent:
    def __init__(self, use_llm: bool = True):
        self.agent_id = "orchestrator"
        self.name = AGENT_ROLES["orchestrator"]["name"]
        self.description = AGENT_ROLES["orchestrator"]["description"]
        self.settings = get_settings()
        self.use_llm = use_llm
        self.metrics = get_metrics_collector()
        
        self.sub_agents: list[BaseSubAgent] = [
            PresentSelfAgent(),
            CareerFutureAgent(),
            HealthFutureAgent(),
            PlanetBudgetFutureAgent(),
        ]
        
        self._client = None
        if use_llm and self.settings.google_api_key:
            self._client = genai.Client(api_key=self.settings.google_api_key)
    
    async def plan(self, request: PlanningRequest) -> PlanningResult:
        with LogContext(agent_name=self.name):
            start_time = datetime.now()
            
            logger.info(
                f"Starting planning session: {len(request.tasks)} tasks, "
                f"{request.planning_horizon_days} day(s)"
            )
            
            end_date = request.tasks[0].deadline.date() if request.tasks and request.tasks[0].deadline else datetime.now().date()
            start_date = end_date
            
            for task in request.tasks:
                if task.deadline:
                    end_date = max(end_date, task.deadline.date())
            
            schedule = build_candidate_schedule(
                tasks=request.tasks,
                constraints=request.constraints,
                start_date=start_date,
                end_date=end_date,
                strategy="priority_first"
            )
            
            schedule = await self._run_negotiation_loop(
                schedule=schedule,
                constraints=request.constraints,
                max_iterations=request.max_iterations,
                quality_threshold=request.quality_threshold
            )
            
            carbon_estimate = estimate_carbon_footprint(schedule)
            
            scores = score_schedule(schedule, request.constraints)
            
            agent_consensus = {
                agent.name: agent.get_satisfaction_score(schedule, request.constraints)
                for agent in self.sub_agents
            }
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            result = PlanningResult(
                schedule=schedule,
                carbon_estimate=carbon_estimate,
                iterations_used=schedule.iteration_count,
                final_score=scores.composite_score,
                agent_consensus=agent_consensus,
                execution_time_seconds=execution_time
            )
            
            logger.info(
                f"Planning complete: score={scores.composite_score:.1f}, "
                f"iterations={schedule.iteration_count}, "
                f"time={execution_time:.2f}s"
            )
            
            return result
    
    async def _run_negotiation_loop(
        self,
        schedule: Schedule,
        constraints: UserConstraints,
        max_iterations: int,
        quality_threshold: float
    ) -> Schedule:
        logger.info("Starting negotiation loop")
        
        for iteration in range(max_iterations):
            schedule.iteration_count = iteration + 1
            
            scores = score_schedule(schedule, constraints)
            
            self.metrics.record_iteration(iteration + 1, {
                "comfort": scores.comfort,
                "career": scores.career,
                "health": scores.health,
                "sustainability": scores.sustainability,
                "feasibility": scores.feasibility,
                "composite": scores.composite_score
            })
            
            logger.info(
                f"Iteration {iteration + 1}: composite_score={scores.composite_score:.1f}"
            )
            
            if scores.composite_score >= quality_threshold:
                logger.info(f"Quality threshold reached at iteration {iteration + 1}")
                break
            
            all_feedback: list[AgentFeedback] = []
            
            for agent in self.sub_agents:
                feedback = agent.evaluate_schedule(schedule, constraints)
                all_feedback.append(feedback)
                schedule.agent_feedback.append(feedback)
            
            if self.use_llm and self._client:
                schedule = await self._apply_llm_mediated_changes(
                    schedule, 
                    all_feedback, 
                    constraints
                )
            else:
                schedule = self._apply_rule_based_changes(
                    schedule, 
                    all_feedback, 
                    constraints
                )
            
            conflicts = detect_conflicts(schedule)
            if conflicts:
                schedule = self._resolve_conflicts(schedule, conflicts)
        
        return schedule
    
    async def _apply_llm_mediated_changes(
        self,
        schedule: Schedule,
        feedback: list[AgentFeedback],
        constraints: UserConstraints
    ) -> Schedule:
        feedback_summary = self._summarize_feedback(feedback)
        schedule_text = self._format_schedule_for_llm(schedule)
        
        prompt = f"""You are the Orchestrator of the Future Self Council, mediating between different aspects of a person's future selves.

Current Schedule:
{schedule_text}

Feedback from Council Members:
{feedback_summary}

Based on this feedback, suggest ONE specific, actionable change to improve the schedule.
Focus on the most impactful change that addresses the strongest concerns.

Respond in JSON format:
{{
    "change_type": "reschedule|add_break|remove_block|optimize_order|no_change",
    "target_block_id": "block_id or null",
    "new_time": "HH:MM or null",
    "reasoning": "brief explanation"
}}"""

        try:
            response = self._client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                    max_output_tokens=500,
                )
            )
            
            response_text = response.text.strip()
            if response_text.startswith("```"):
                response_text = response_text.split("```")[1]
                if response_text.startswith("json"):
                    response_text = response_text[4:]
            
            change = json.loads(response_text)
            schedule = self._apply_change(schedule, change)
            
        except Exception as e:
            logger.warning(f"LLM mediation failed: {e}, falling back to rules")
            schedule = self._apply_rule_based_changes(schedule, feedback, constraints)
        
        return schedule
    
    def _apply_rule_based_changes(
        self,
        schedule: Schedule,
        feedback: list[AgentFeedback],
        constraints: UserConstraints
    ) -> Schedule:
        all_vetoes = []
        priority_changes = []
        
        for fb in feedback:
            all_vetoes.extend(fb.vetoed_blocks)
            
            for change in fb.proposed_changes:
                priority_changes.append({
                    "agent": fb.agent_name,
                    "satisfaction": fb.satisfaction_score,
                    **change
                })
        
        priority_changes.sort(
            key=lambda c: (
                0 if c.get("priority") == "high" else 
                1 if c.get("priority") == "medium" else 2,
                -c["satisfaction"]
            )
        )
        
        if priority_changes:
            top_change = priority_changes[0]
            
            if top_change.get("type") == "add_breaks":
                from future_self_council.tools.scheduling_tools import insert_breaks
                schedule = insert_breaks(schedule, constraints)
                logger.debug("Applied: add_breaks")
            
            elif top_change.get("type") == "optimize_order":
                schedule = optimize_task_order(schedule, "energy_alignment")
                logger.debug("Applied: optimize_order")
        
        if all_vetoes:
            veto_counts = {}
            for v in all_vetoes:
                veto_counts[v] = veto_counts.get(v, 0) + 1
            
            strong_vetoes = [bid for bid, count in veto_counts.items() if count >= 2]
            for block_id in strong_vetoes:
                for block in schedule.time_blocks:
                    if block.id == block_id:
                        block.justification["veto_warning"] = f"Vetoed by {veto_counts[block_id]} agents"
        
        return schedule
    
    def _apply_change(self, schedule: Schedule, change: dict) -> Schedule:
        change_type = change.get("change_type", "no_change")
        
        if change_type == "no_change":
            return schedule
        
        if change_type == "reschedule" and change.get("target_block_id") and change.get("new_time"):
            from datetime import datetime, timedelta
            
            for block in schedule.time_blocks:
                if block.id == change["target_block_id"]:
                    new_time_parts = change["new_time"].split(":")
                    new_hour = int(new_time_parts[0])
                    new_minute = int(new_time_parts[1]) if len(new_time_parts) > 1 else 0
                    
                    new_start = block.start_time.replace(hour=new_hour, minute=new_minute)
                    schedule = reschedule_block(schedule, block.id, new_start)
                    logger.debug(f"Rescheduled {block.id} to {new_start}")
                    break
        
        elif change_type == "add_break":
            from future_self_council.tools.scheduling_tools import insert_breaks
            from future_self_council.models import UserConstraints
            schedule = insert_breaks(schedule, UserConstraints())
        
        elif change_type == "optimize_order":
            schedule = optimize_task_order(schedule, "energy_alignment")
        
        return schedule
    
    def _resolve_conflicts(self, schedule: Schedule, conflicts: list[dict]) -> Schedule:
        for conflict in conflicts:
            if conflict["type"] == "overlap":
                block_2_id = conflict["block_2_id"]
                for block in schedule.time_blocks:
                    if block.id == block_2_id:
                        from datetime import timedelta
                        overlap = int(conflict["overlap_minutes"])
                        new_start = block.start_time + timedelta(minutes=overlap + 5)
                        schedule = reschedule_block(schedule, block_2_id, new_start)
                        break
        
        return schedule
    
    def _summarize_feedback(self, feedback: list[AgentFeedback]) -> str:
        lines = []
        for fb in feedback:
            lines.append(f"\n{fb.agent_name} (satisfaction: {fb.satisfaction_score:.0f}/100):")
            lines.append(f"  {fb.reasoning}")
            if fb.vetoed_blocks:
                lines.append(f"  Vetoes: {', '.join(fb.vetoed_blocks)}")
            if fb.proposed_changes:
                lines.append(f"  Proposed changes: {len(fb.proposed_changes)}")
                for change in fb.proposed_changes[:2]:
                    lines.append(f"    - {change.get('description', 'N/A')}")
        return "\n".join(lines)
    
    def _format_schedule_for_llm(self, schedule: Schedule) -> str:
        lines = []
        for block in sorted(schedule.time_blocks, key=lambda b: b.start_time):
            status = "[BREAK]" if block.is_break else ""
            lines.append(
                f"[{block.id}] {block.start_time.strftime('%H:%M')}-{block.end_time.strftime('%H:%M')}: "
                f"{block.task_title} ({block.category.value}) {status}"
            )
        return "\n".join(lines)
    
    def get_system_prompt(self) -> str:
        return f"""You are the {self.name} of the Future Self Council.

{self.description}

Your role is to:
1. Receive planning requests from users
2. Generate candidate schedules
3. Facilitate negotiation between the four sub-agents (Present Self, Career Future, Health Future, Planet & Budget Future)
4. Iterate until a balanced schedule is achieved
5. Present the final plan with justifications from each perspective

You manage the following agents:
- Present Self: Advocates for comfort, lower effort, and immediate wellbeing
- Career Future Self: Prioritizes learning, deep work, and career growth
- Health Future Self: Enforces sleep, breaks, exercise, and realistic workloads
- Planet & Budget Future Self: Minimizes carbon footprint and unnecessary expenses

The negotiation process:
1. Build an initial schedule based on task priorities
2. Each agent evaluates and provides feedback
3. Aggregate feedback and make adjustments
4. Repeat until quality threshold is met or max iterations reached
5. Return the final balanced schedule

Always aim for a schedule that no single agent would veto, balancing competing priorities.
"""

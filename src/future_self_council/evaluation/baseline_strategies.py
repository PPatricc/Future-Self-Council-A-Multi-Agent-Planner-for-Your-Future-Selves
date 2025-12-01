from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Optional
import random

from future_self_council.models import (
    Task,
    Schedule,
    TimeBlock,
    UserConstraints,
    TaskPriority,
    TaskCategory,
)
from future_self_council.tools.score_tools import score_schedule


class BasePlanner(ABC):
    def __init__(self, name: str):
        self.name = name
    
    @abstractmethod
    def plan(
        self,
        tasks: list[Task],
        constraints: UserConstraints,
        start_date,
        end_date
    ) -> Schedule:
        pass
    
    def _create_schedule(self, start_date, end_date) -> Schedule:
        return Schedule(
            date_range_start=start_date,
            date_range_end=end_date,
            time_blocks=[],
            unscheduled_tasks=[]
        )


class FIFOPlanner(BasePlanner):
    """
    First-In-First-Out planner.
    
    Schedules tasks in the order they are provided without any optimization.
    This serves as a naive baseline for comparison.
    """
    
    def __init__(self):
        super().__init__("FIFO Baseline")
    
    def plan(
        self,
        tasks: list[Task],
        constraints: UserConstraints,
        start_date,
        end_date
    ) -> Schedule:
        schedule = self._create_schedule(start_date, end_date)
        
        current_time = datetime.combine(start_date, datetime.min.time().replace(hour=8))
        day_end = datetime.combine(start_date, datetime.min.time().replace(hour=22))
        
        for task in tasks:
            if current_time.hour >= 22:
                if current_time.date() < end_date:
                    current_time = datetime.combine(
                        current_time.date() + timedelta(days=1),
                        datetime.min.time().replace(hour=8)
                    )
                    day_end = datetime.combine(current_time.date(), datetime.min.time().replace(hour=22))
                else:
                    schedule.unscheduled_tasks.append(task.id)
                    continue
            
            block_end = current_time + timedelta(minutes=task.duration_minutes)
            
            if block_end > day_end:
                schedule.unscheduled_tasks.append(task.id)
                continue
            
            block = TimeBlock(
                task_id=task.id,
                task_title=task.title,
                category=task.category,
                start_time=current_time,
                end_time=block_end,
                is_break=False,
                justification={"strategy": "FIFO - ordered as received"}
            )
            schedule.time_blocks.append(block)
            
            current_time = block_end + timedelta(minutes=5)
        
        score_schedule(schedule, constraints)
        
        return schedule


class PriorityOnlyPlanner(BasePlanner):
    """
    Priority-based planner without multi-agent negotiation.
    
    Schedules tasks by priority (critical > high > medium > low) but
    doesn't consider health, sustainability, or comfort trade-offs.
    """
    
    def __init__(self):
        super().__init__("Priority-Only Baseline")
    
    def plan(
        self,
        tasks: list[Task],
        constraints: UserConstraints,
        start_date,
        end_date
    ) -> Schedule:
        schedule = self._create_schedule(start_date, end_date)
        
        priority_order = {
            TaskPriority.CRITICAL: 0,
            TaskPriority.HIGH: 1,
            TaskPriority.MEDIUM: 2,
            TaskPriority.LOW: 3
        }
        
        sorted_tasks = sorted(
            tasks,
            key=lambda t: (priority_order.get(t.priority, 2), t.deadline or datetime.max)
        )
        
        current_time = datetime.combine(start_date, datetime.min.time().replace(hour=8))
        day_end = datetime.combine(start_date, datetime.min.time().replace(hour=22))
        
        for task in sorted_tasks:
            if current_time.hour >= 22:
                if current_time.date() < end_date:
                    current_time = datetime.combine(
                        current_time.date() + timedelta(days=1),
                        datetime.min.time().replace(hour=8)
                    )
                    day_end = datetime.combine(current_time.date(), datetime.min.time().replace(hour=22))
                else:
                    schedule.unscheduled_tasks.append(task.id)
                    continue
            
            block_end = current_time + timedelta(minutes=task.duration_minutes)
            
            if block_end > day_end:
                schedule.unscheduled_tasks.append(task.id)
                continue
            
            block = TimeBlock(
                task_id=task.id,
                task_title=task.title,
                category=task.category,
                start_time=current_time,
                end_time=block_end,
                is_break=False,
                justification={"strategy": f"Priority-based: {task.priority.value}"}
            )
            schedule.time_blocks.append(block)
            
            current_time = block_end + timedelta(minutes=5)
        
        score_schedule(schedule, constraints)
        
        return schedule


class RandomPlanner(BasePlanner):
    """
    Random planner for comparison.
    
    Schedules tasks in random order. Useful for showing that
    intelligent planning outperforms random assignment.
    """
    
    def __init__(self, seed: Optional[int] = None):
        super().__init__("Random Baseline")
        self.seed = seed
    
    def plan(
        self,
        tasks: list[Task],
        constraints: UserConstraints,
        start_date,
        end_date
    ) -> Schedule:
        schedule = self._create_schedule(start_date, end_date)
        
        if self.seed is not None:
            random.seed(self.seed)
        
        shuffled_tasks = tasks.copy()
        random.shuffle(shuffled_tasks)
        
        current_time = datetime.combine(start_date, datetime.min.time().replace(hour=8))
        day_end = datetime.combine(start_date, datetime.min.time().replace(hour=22))
        
        for task in shuffled_tasks:
            if current_time.hour >= 22:
                if current_time.date() < end_date:
                    current_time = datetime.combine(
                        current_time.date() + timedelta(days=1),
                        datetime.min.time().replace(hour=8)
                    )
                    day_end = datetime.combine(current_time.date(), datetime.min.time().replace(hour=22))
                else:
                    schedule.unscheduled_tasks.append(task.id)
                    continue
            
            block_end = current_time + timedelta(minutes=task.duration_minutes)
            
            if block_end > day_end:
                schedule.unscheduled_tasks.append(task.id)
                continue
            
            block = TimeBlock(
                task_id=task.id,
                task_title=task.title,
                category=task.category,
                start_time=current_time,
                end_time=block_end,
                is_break=False,
                justification={"strategy": "Random assignment"}
            )
            schedule.time_blocks.append(block)
            
            current_time = block_end + timedelta(minutes=5)
        
        score_schedule(schedule, constraints)
        
        return schedule


class GreedyComfortPlanner(BasePlanner):
    """
    Comfort-maximizing planner.
    
    Schedules easiest tasks first and minimizes work time.
    Represents one extreme of the trade-off spectrum.
    """
    
    def __init__(self):
        super().__init__("Greedy Comfort Baseline")
    
    def plan(
        self,
        tasks: list[Task],
        constraints: UserConstraints,
        start_date,
        end_date
    ) -> Schedule:
        schedule = self._create_schedule(start_date, end_date)
        
        sorted_tasks = sorted(
            tasks,
            key=lambda t: (t.energy_level_required, t.duration_minutes)
        )
        
        current_time = datetime.combine(start_date, datetime.min.time().replace(hour=10))
        day_end = datetime.combine(start_date, datetime.min.time().replace(hour=18))
        
        for task in sorted_tasks:
            if current_time.hour >= 18:
                if current_time.date() < end_date:
                    current_time = datetime.combine(
                        current_time.date() + timedelta(days=1),
                        datetime.min.time().replace(hour=10)
                    )
                    day_end = datetime.combine(current_time.date(), datetime.min.time().replace(hour=18))
                else:
                    schedule.unscheduled_tasks.append(task.id)
                    continue
            
            block_end = current_time + timedelta(minutes=task.duration_minutes)
            
            if block_end > day_end:
                schedule.unscheduled_tasks.append(task.id)
                continue
            
            block = TimeBlock(
                task_id=task.id,
                task_title=task.title,
                category=task.category,
                start_time=current_time,
                end_time=block_end,
                is_break=False,
                justification={"strategy": "Comfort-first: easiest tasks first"}
            )
            schedule.time_blocks.append(block)
            
            current_time = block_end + timedelta(minutes=15)
        
        score_schedule(schedule, constraints)
        
        return schedule

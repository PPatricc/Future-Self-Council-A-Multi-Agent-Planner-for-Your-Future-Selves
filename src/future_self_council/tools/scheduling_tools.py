from __future__ import annotations

from datetime import datetime, date, time, timedelta
from typing import Optional
import uuid

from future_self_council.models import (
    Task,
    TimeBlock,
    Schedule,
    TimeWindow,
    UserConstraints,
    TaskCategory,
    TaskPriority,
)
from future_self_council.config import get_settings, CATEGORY_ENERGY_MAP, TIME_OF_DAY_ENERGY
from future_self_council.logging_config import get_logger, LogContext, get_metrics_collector

logger = get_logger("tools.scheduling")


def build_candidate_schedule(
    tasks: list[Task],
    constraints: UserConstraints,
    start_date: date,
    end_date: date,
    strategy: str = "priority_first"
) -> Schedule:
    with LogContext(tool_name="build_candidate_schedule"):
        metrics = get_metrics_collector()
        start_time = datetime.now()
        
        schedule = Schedule(
            date_range_start=start_date,
            date_range_end=end_date,
            time_blocks=[],
            unscheduled_tasks=[]
        )
        
        sorted_tasks = _sort_tasks_by_strategy(tasks, strategy)
        available_slots = _compute_available_slots(constraints, start_date, end_date)
        
        for task in sorted_tasks:
            best_slot = _find_best_slot(task, available_slots, constraints)
            
            if best_slot:
                block = TimeBlock(
                    task_id=task.id,
                    task_title=task.title,
                    category=task.category,
                    start_time=best_slot["start"],
                    end_time=best_slot["start"] + timedelta(minutes=task.duration_minutes),
                    is_break=False,
                    justification={"initial": f"Scheduled via {strategy} strategy"}
                )
                schedule.time_blocks.append(block)
                _consume_slot(available_slots, best_slot, task.duration_minutes)
            else:
                schedule.unscheduled_tasks.append(task.id)
        
        schedule = insert_breaks(schedule, constraints)
        
        duration_ms = (datetime.now() - start_time).total_seconds() * 1000
        metrics.record_tool_call("build_candidate_schedule", duration_ms)
        
        logger.info(
            f"Built schedule with {len(schedule.time_blocks)} blocks, "
            f"{len(schedule.unscheduled_tasks)} unscheduled"
        )
        
        return schedule


def _sort_tasks_by_strategy(tasks: list[Task], strategy: str) -> list[Task]:
    if strategy == "priority_first":
        priority_order = {
            TaskPriority.CRITICAL: 0,
            TaskPriority.HIGH: 1,
            TaskPriority.MEDIUM: 2,
            TaskPriority.LOW: 3
        }
        return sorted(tasks, key=lambda t: (
            priority_order.get(t.priority, 2),
            t.deadline or datetime.max
        ))
    
    elif strategy == "deadline_first":
        return sorted(tasks, key=lambda t: (
            t.deadline or datetime.max,
            t.duration_minutes
        ))
    
    elif strategy == "shortest_first":
        return sorted(tasks, key=lambda t: t.duration_minutes)
    
    elif strategy == "energy_match":
        return sorted(tasks, key=lambda t: (
            -t.energy_level_required,
            t.deadline or datetime.max
        ))
    
    return tasks


def _compute_available_slots(
    constraints: UserConstraints,
    start_date: date,
    end_date: date
) -> list[dict]:
    slots = []
    
    if constraints.available_windows:
        for window in constraints.available_windows:
            if start_date <= window.date <= end_date:
                slots.append({
                    "date": window.date,
                    "start": datetime.combine(window.date, window.start),
                    "end": datetime.combine(window.date, window.end),
                    "available_minutes": window.duration_minutes
                })
    else:
        current_date = start_date
        while current_date <= end_date:
            day_start = datetime.combine(current_date, time(8, 0))
            day_end = datetime.combine(current_date, time(22, 0))
            slots.append({
                "date": current_date,
                "start": day_start,
                "end": day_end,
                "available_minutes": 14 * 60
            })
            current_date += timedelta(days=1)
    
    return slots


def _find_best_slot(
    task: Task,
    available_slots: list[dict],
    constraints: UserConstraints
) -> Optional[dict]:
    settings = get_settings()
    
    for slot in available_slots:
        if slot["available_minutes"] < task.duration_minutes:
            continue
        
        if task.deadline and slot["start"].date() > task.deadline.date():
            continue
        
        energy_score = _get_time_energy_score(slot["start"].hour)
        if task.energy_level_required > 7 and energy_score < 5:
            continue
        
        return slot
    
    for slot in available_slots:
        if slot["available_minutes"] >= task.duration_minutes:
            return slot
    
    return None


def _get_time_energy_score(hour: int) -> int:
    for period, (start_h, end_h, energy) in TIME_OF_DAY_ENERGY.items():
        if start_h <= hour < end_h:
            return energy
    return 5


def _consume_slot(
    slots: list[dict],
    used_slot: dict,
    duration_minutes: int
) -> None:
    settings = get_settings()
    
    for slot in slots:
        if slot["start"] == used_slot["start"] and slot["date"] == used_slot["date"]:
            slot["start"] = slot["start"] + timedelta(
                minutes=duration_minutes + settings.min_task_gap_minutes
            )
            slot["available_minutes"] -= (duration_minutes + settings.min_task_gap_minutes)
            break


def detect_conflicts(schedule: Schedule) -> list[dict]:
    with LogContext(tool_name="detect_conflicts"):
        conflicts = []
        sorted_blocks = sorted(schedule.time_blocks, key=lambda b: b.start_time)
        
        for i in range(len(sorted_blocks) - 1):
            current = sorted_blocks[i]
            next_block = sorted_blocks[i + 1]
            
            if current.end_time > next_block.start_time:
                overlap_minutes = (current.end_time - next_block.start_time).total_seconds() / 60
                conflicts.append({
                    "type": "overlap",
                    "block_1_id": current.id,
                    "block_2_id": next_block.id,
                    "overlap_minutes": overlap_minutes,
                    "description": f"'{current.task_title}' overlaps with '{next_block.task_title}' by {overlap_minutes:.0f} minutes"
                })
        
        blocks_by_date: dict[date, list[TimeBlock]] = {}
        for block in schedule.time_blocks:
            d = block.start_time.date()
            if d not in blocks_by_date:
                blocks_by_date[d] = []
            blocks_by_date[d].append(block)
        
        for d, blocks in blocks_by_date.items():
            work_minutes = sum(
                b.duration_minutes for b in blocks 
                if b.category in [TaskCategory.WORK, TaskCategory.LEARNING] and not b.is_break
            )
            if work_minutes > 8 * 60:
                conflicts.append({
                    "type": "overwork",
                    "date": d.isoformat(),
                    "work_minutes": work_minutes,
                    "description": f"Excessive work on {d}: {work_minutes / 60:.1f} hours"
                })
        
        logger.info(f"Detected {len(conflicts)} conflicts")
        return conflicts


def insert_breaks(
    schedule: Schedule,
    constraints: UserConstraints
) -> Schedule:
    with LogContext(tool_name="insert_breaks"):
        settings = get_settings()
        sorted_blocks = sorted(schedule.time_blocks, key=lambda b: b.start_time)
        new_blocks = []
        
        consecutive_work_minutes = 0
        last_end_time = None
        
        for block in sorted_blocks:
            if block.is_break:
                new_blocks.append(block)
                consecutive_work_minutes = 0
                last_end_time = block.end_time
                continue
            
            is_work = block.category in [TaskCategory.WORK, TaskCategory.LEARNING]
            
            if is_work:
                consecutive_work_minutes += block.duration_minutes
            
            if (consecutive_work_minutes >= settings.work_block_max_minutes and 
                last_end_time is not None):
                break_duration = settings.default_break_duration_minutes
                break_block = TimeBlock(
                    task_title="Break",
                    category=TaskCategory.REST,
                    start_time=last_end_time,
                    end_time=last_end_time + timedelta(minutes=break_duration),
                    is_break=True,
                    justification={"health": "Auto-inserted break after focused work"}
                )
                new_blocks.append(break_block)
                consecutive_work_minutes = 0
            
            new_blocks.append(block)
            last_end_time = block.end_time
            
            if not is_work:
                consecutive_work_minutes = 0
        
        schedule.time_blocks = sorted(new_blocks, key=lambda b: b.start_time)
        return schedule


def optimize_task_order(
    schedule: Schedule,
    optimization_goal: str = "energy_alignment"
) -> Schedule:
    with LogContext(tool_name="optimize_task_order"):
        blocks_by_date: dict[date, list[TimeBlock]] = {}
        
        for block in schedule.time_blocks:
            d = block.start_time.date()
            if d not in blocks_by_date:
                blocks_by_date[d] = []
            blocks_by_date[d].append(block)
        
        optimized_blocks = []
        
        for d, blocks in blocks_by_date.items():
            breaks = [b for b in blocks if b.is_break]
            tasks = [b for b in blocks if not b.is_break]
            
            if optimization_goal == "energy_alignment":
                tasks = sorted(tasks, key=lambda b: (
                    -CATEGORY_ENERGY_MAP.get(b.category.value, 5),
                ))
            elif optimization_goal == "category_grouping":
                tasks = sorted(tasks, key=lambda b: b.category.value)
            
            day_start = datetime.combine(d, time(8, 0))
            current_time = day_start
            
            for task in tasks:
                duration = task.duration_minutes
                new_block = TimeBlock(
                    id=task.id,
                    task_id=task.task_id,
                    task_title=task.task_title,
                    category=task.category,
                    start_time=current_time,
                    end_time=current_time + timedelta(minutes=duration),
                    is_break=False,
                    justification=task.justification.copy()
                )
                new_block.justification["optimization"] = f"Reordered for {optimization_goal}"
                optimized_blocks.append(new_block)
                current_time += timedelta(minutes=duration + 5)
            
            optimized_blocks.extend(breaks)
        
        schedule.time_blocks = sorted(optimized_blocks, key=lambda b: b.start_time)
        logger.info(f"Optimized schedule for {optimization_goal}")
        return schedule


def reschedule_block(
    schedule: Schedule,
    block_id: str,
    new_start_time: datetime
) -> Schedule:
    with LogContext(tool_name="reschedule_block"):
        for block in schedule.time_blocks:
            if block.id == block_id:
                duration = block.end_time - block.start_time
                block.start_time = new_start_time
                block.end_time = new_start_time + duration
                block.justification["rescheduled"] = f"Moved to {new_start_time.strftime('%H:%M')}"
                break
        
        schedule.time_blocks = sorted(schedule.time_blocks, key=lambda b: b.start_time)
        return schedule


def remove_block(schedule: Schedule, block_id: str) -> Schedule:
    with LogContext(tool_name="remove_block"):
        schedule.time_blocks = [b for b in schedule.time_blocks if b.id != block_id]
        return schedule


def get_schedule_summary(schedule: Schedule) -> dict:
    summary = {
        "total_blocks": len(schedule.time_blocks),
        "unscheduled_count": len(schedule.unscheduled_tasks),
        "has_conflicts": schedule.has_conflicts(),
        "by_category": {},
        "by_date": {},
        "total_scheduled_minutes": 0,
        "break_minutes": 0
    }
    
    for block in schedule.time_blocks:
        cat = block.category.value
        if cat not in summary["by_category"]:
            summary["by_category"][cat] = {"count": 0, "minutes": 0}
        summary["by_category"][cat]["count"] += 1
        summary["by_category"][cat]["minutes"] += block.duration_minutes
        
        d = block.start_time.date().isoformat()
        if d not in summary["by_date"]:
            summary["by_date"][d] = {"count": 0, "minutes": 0}
        summary["by_date"][d]["count"] += 1
        summary["by_date"][d]["minutes"] += block.duration_minutes
        
        summary["total_scheduled_minutes"] += block.duration_minutes
        if block.is_break:
            summary["break_minutes"] += block.duration_minutes
    
    return summary

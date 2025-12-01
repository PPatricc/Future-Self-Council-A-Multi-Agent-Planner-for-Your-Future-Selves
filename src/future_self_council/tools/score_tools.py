from __future__ import annotations

from datetime import datetime, time
from typing import Optional

from future_self_council.models import (
    Schedule,
    TimeBlock,
    ScoreVector,
    TaskCategory,
    UserConstraints,
)
from future_self_council.config import (
    get_settings,
    SCORING_WEIGHTS,
    CATEGORY_ENERGY_MAP,
    TIME_OF_DAY_ENERGY,
)
from future_self_council.logging_config import get_logger, LogContext, get_metrics_collector

logger = get_logger("tools.scoring")


def score_schedule(
    schedule: Schedule,
    constraints: Optional[UserConstraints] = None
) -> ScoreVector:
    with LogContext(tool_name="score_schedule"):
        metrics = get_metrics_collector()
        start_time = datetime.now()
        
        comfort_score = _calculate_comfort_score(schedule)
        career_score = _calculate_career_score(schedule)
        health_score = _calculate_health_score(schedule, constraints)
        sustainability_score = _calculate_sustainability_score(schedule)
        feasibility_score = _calculate_feasibility_score(schedule, constraints)
        
        scores = ScoreVector(
            comfort=comfort_score,
            career=career_score,
            health=health_score,
            sustainability=sustainability_score,
            feasibility=feasibility_score
        )
        
        schedule.scores = scores
        
        duration_ms = (datetime.now() - start_time).total_seconds() * 1000
        metrics.record_tool_call("score_schedule", duration_ms)
        metrics.record_schedule_quality(schedule.id, scores.composite_score)
        
        logger.info(
            f"Schedule {schedule.id} scored: composite={scores.composite_score:.1f}, "
            f"comfort={comfort_score:.1f}, career={career_score:.1f}, "
            f"health={health_score:.1f}, sustainability={sustainability_score:.1f}, "
            f"feasibility={feasibility_score:.1f}"
        )
        
        return scores


def _calculate_comfort_score(schedule: Schedule) -> float:
    if not schedule.time_blocks:
        return 50.0
    
    score = 70.0
    
    total_minutes = sum(b.duration_minutes for b in schedule.time_blocks if not b.is_break)
    if total_minutes > 6 * 60:
        score -= min(30, (total_minutes - 6 * 60) / 10)
    
    breaks = [b for b in schedule.time_blocks if b.is_break]
    break_count = len(breaks)
    if break_count >= 2:
        score += 10
    elif break_count >= 1:
        score += 5
    
    early_blocks = [
        b for b in schedule.time_blocks 
        if b.start_time.hour < 8 and not b.is_break
    ]
    late_blocks = [
        b for b in schedule.time_blocks 
        if b.end_time.hour >= 21 and not b.is_break
    ]
    score -= len(early_blocks) * 5
    score -= len(late_blocks) * 5
    
    high_energy_tasks = [
        b for b in schedule.time_blocks 
        if CATEGORY_ENERGY_MAP.get(b.category.value, 5) >= 7 and not b.is_break
    ]
    
    for task in high_energy_tasks:
        hour = task.start_time.hour
        for period, (start_h, end_h, energy) in TIME_OF_DAY_ENERGY.items():
            if start_h <= hour < end_h:
                if energy >= 7:
                    score += 3
                break
    
    return max(0, min(100, score))


def _calculate_career_score(schedule: Schedule) -> float:
    if not schedule.time_blocks:
        return 30.0
    
    score = 50.0
    
    career_categories = [TaskCategory.WORK, TaskCategory.LEARNING]
    career_blocks = [
        b for b in schedule.time_blocks 
        if b.category in career_categories and not b.is_break
    ]
    
    career_minutes = sum(b.duration_minutes for b in career_blocks)
    
    if career_minutes >= 4 * 60:
        score += 25
    elif career_minutes >= 2 * 60:
        score += 15
    elif career_minutes >= 1 * 60:
        score += 5
    else:
        score -= 10
    
    learning_blocks = [
        b for b in schedule.time_blocks 
        if b.category == TaskCategory.LEARNING
    ]
    learning_minutes = sum(b.duration_minutes for b in learning_blocks)
    if learning_minutes >= 60:
        score += 15
    elif learning_minutes >= 30:
        score += 8
    
    morning_career = [
        b for b in career_blocks 
        if 8 <= b.start_time.hour < 12
    ]
    if morning_career:
        score += 10
    
    unscheduled_penalty = len(schedule.unscheduled_tasks) * 5
    score -= unscheduled_penalty
    
    return max(0, min(100, score))


def _calculate_health_score(
    schedule: Schedule,
    constraints: Optional[UserConstraints] = None
) -> float:
    if not schedule.time_blocks:
        return 40.0
    
    score = 60.0
    
    breaks = [b for b in schedule.time_blocks if b.is_break]
    break_minutes = sum(b.duration_minutes for b in breaks)
    
    total_work = sum(
        b.duration_minutes for b in schedule.time_blocks 
        if b.category in [TaskCategory.WORK, TaskCategory.LEARNING] and not b.is_break
    )
    
    if total_work > 0:
        break_ratio = break_minutes / total_work
        if break_ratio >= 0.15:
            score += 15
        elif break_ratio >= 0.10:
            score += 10
        elif break_ratio >= 0.05:
            score += 5
        else:
            score -= 10
    
    health_blocks = [
        b for b in schedule.time_blocks 
        if b.category == TaskCategory.HEALTH and not b.is_break
    ]
    health_minutes = sum(b.duration_minutes for b in health_blocks)
    
    target_exercise = constraints.exercise_minutes_per_day if constraints else 30
    if health_minutes >= target_exercise:
        score += 20
    elif health_minutes >= target_exercise * 0.5:
        score += 10
    else:
        score -= 10
    
    if constraints:
        latest_block = max(
            (b for b in schedule.time_blocks if not b.is_break),
            key=lambda b: b.end_time,
            default=None
        )
        if latest_block and latest_block.end_time.hour >= 22:
            score -= 15
    
    work_minutes = sum(
        b.duration_minutes for b in schedule.time_blocks 
        if b.category in [TaskCategory.WORK, TaskCategory.LEARNING] and not b.is_break
    )
    if work_minutes > 8 * 60:
        score -= min(25, (work_minutes - 8 * 60) / 12)
    
    sorted_work = sorted(
        [b for b in schedule.time_blocks if not b.is_break],
        key=lambda b: b.start_time
    )
    consecutive_stretch = 0
    max_stretch = 0
    
    for i, block in enumerate(sorted_work):
        if i == 0:
            consecutive_stretch = block.duration_minutes
        else:
            prev_end = sorted_work[i-1].end_time
            gap = (block.start_time - prev_end).total_seconds() / 60
            if gap < 20:
                consecutive_stretch += block.duration_minutes
            else:
                max_stretch = max(max_stretch, consecutive_stretch)
                consecutive_stretch = block.duration_minutes
    
    max_stretch = max(max_stretch, consecutive_stretch)
    if max_stretch > 120:
        score -= min(15, (max_stretch - 120) / 10)
    
    return max(0, min(100, score))


def _calculate_sustainability_score(schedule: Schedule) -> float:
    if not schedule.time_blocks:
        return 70.0
    
    score = 75.0
    
    remote_blocks = [
        b for b in schedule.time_blocks 
        if not b.is_break
    ]
    
    home_blocks = [
        b for b in schedule.time_blocks 
        if b.category in [TaskCategory.PERSONAL, TaskCategory.REST] or b.is_break
    ]
    
    if len(home_blocks) / max(1, len(schedule.time_blocks)) >= 0.3:
        score += 10
    
    errands = [
        b for b in schedule.time_blocks 
        if b.category == TaskCategory.ERRANDS
    ]
    if len(errands) > 3:
        score -= (len(errands) - 3) * 5
    
    return max(0, min(100, score))


def _calculate_feasibility_score(
    schedule: Schedule,
    constraints: Optional[UserConstraints] = None
) -> float:
    score = 100.0
    
    if schedule.has_conflicts():
        from future_self_council.tools.scheduling_tools import detect_conflicts
        conflicts = detect_conflicts(schedule)
        score -= len(conflicts) * 15
    
    if schedule.unscheduled_tasks:
        score -= len(schedule.unscheduled_tasks) * 10
    
    if constraints:
        for block in schedule.time_blocks:
            if block.is_break:
                continue
            
            for hard in constraints.hard_constraints:
                if hard.constraint_type == "no_tasks_after":
                    cutoff_hour = int(hard.value)
                    if block.end_time.hour >= cutoff_hour:
                        score -= 20
                elif hard.constraint_type == "no_tasks_before":
                    start_hour = int(hard.value)
                    if block.start_time.hour < start_hour:
                        score -= 20
    
    sorted_blocks = sorted(
        [b for b in schedule.time_blocks if not b.is_break],
        key=lambda b: b.start_time
    )
    for i in range(len(sorted_blocks) - 1):
        gap = (sorted_blocks[i+1].start_time - sorted_blocks[i].end_time).total_seconds() / 60
        if gap < 5:
            score -= 5
    
    return max(0, min(100, score))


def calculate_composite_score(scores: ScoreVector) -> float:
    return scores.composite_score


def get_score_breakdown(scores: ScoreVector) -> dict:
    return {
        "dimensions": {
            "comfort": {
                "score": scores.comfort,
                "weight": SCORING_WEIGHTS["comfort"],
                "weighted": scores.comfort * SCORING_WEIGHTS["comfort"]
            },
            "career": {
                "score": scores.career,
                "weight": SCORING_WEIGHTS["career"],
                "weighted": scores.career * SCORING_WEIGHTS["career"]
            },
            "health": {
                "score": scores.health,
                "weight": SCORING_WEIGHTS["health"],
                "weighted": scores.health * SCORING_WEIGHTS["health"]
            },
            "sustainability": {
                "score": scores.sustainability,
                "weight": SCORING_WEIGHTS["sustainability"],
                "weighted": scores.sustainability * SCORING_WEIGHTS["sustainability"]
            },
            "feasibility": {
                "score": scores.feasibility,
                "weight": SCORING_WEIGHTS["feasibility"],
                "weighted": scores.feasibility * SCORING_WEIGHTS["feasibility"]
            }
        },
        "composite_score": scores.composite_score
    }


def compare_schedules(
    schedule_a: Schedule,
    schedule_b: Schedule
) -> dict:
    if not schedule_a.scores:
        score_schedule(schedule_a)
    if not schedule_b.scores:
        score_schedule(schedule_b)
    
    scores_a = schedule_a.scores
    scores_b = schedule_b.scores
    
    return {
        "schedule_a_id": schedule_a.id,
        "schedule_b_id": schedule_b.id,
        "differences": {
            "comfort": scores_a.comfort - scores_b.comfort,
            "career": scores_a.career - scores_b.career,
            "health": scores_a.health - scores_b.health,
            "sustainability": scores_a.sustainability - scores_b.sustainability,
            "feasibility": scores_a.feasibility - scores_b.feasibility
        },
        "composite_difference": scores_a.composite_score - scores_b.composite_score,
        "winner": schedule_a.id if scores_a.composite_score > scores_b.composite_score else schedule_b.id
    }

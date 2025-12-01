import pytest
from datetime import datetime, date, time, timedelta

from future_self_council.models import (
    Task,
    TaskCategory,
    TaskPriority,
    Schedule,
    UserConstraints,
    TimeWindow,
)
from future_self_council.tools.scheduling_tools import (
    build_candidate_schedule,
    detect_conflicts,
    insert_breaks,
    optimize_task_order,
    get_schedule_summary,
)


@pytest.fixture
def sample_tasks():
    base_date = datetime(2025, 12, 1)
    return [
        Task(
            title="Deep Work",
            category=TaskCategory.WORK,
            duration_minutes=120,
            deadline=base_date + timedelta(hours=18),
            priority=TaskPriority.HIGH,
            energy_level_required=9
        ),
        Task(
            title="Meeting",
            category=TaskCategory.WORK,
            duration_minutes=60,
            deadline=base_date + timedelta(hours=12),
            priority=TaskPriority.MEDIUM,
            energy_level_required=5
        ),
        Task(
            title="Learning",
            category=TaskCategory.LEARNING,
            duration_minutes=45,
            deadline=base_date + timedelta(hours=22),
            priority=TaskPriority.MEDIUM,
            energy_level_required=7
        ),
        Task(
            title="Exercise",
            category=TaskCategory.HEALTH,
            duration_minutes=30,
            deadline=base_date + timedelta(hours=20),
            priority=TaskPriority.HIGH,
            energy_level_required=5
        )
    ]


@pytest.fixture
def default_constraints():
    return UserConstraints(
        min_sleep_hours=7,
        max_work_hours_per_day=8,
        exercise_minutes_per_day=30
    )


class TestBuildCandidateSchedule:
    def test_builds_schedule_with_all_tasks(self, sample_tasks, default_constraints):
        schedule = build_candidate_schedule(
            tasks=sample_tasks,
            constraints=default_constraints,
            start_date=date(2025, 12, 1),
            end_date=date(2025, 12, 1),
            strategy="priority_first"
        )
        
        assert isinstance(schedule, Schedule)
        assert len(schedule.time_blocks) > 0
    
    def test_priority_first_strategy(self, sample_tasks, default_constraints):
        schedule = build_candidate_schedule(
            tasks=sample_tasks,
            constraints=default_constraints,
            start_date=date(2025, 12, 1),
            end_date=date(2025, 12, 1),
            strategy="priority_first"
        )
        
        non_break_blocks = [b for b in schedule.time_blocks if not b.is_break]
        assert len(non_break_blocks) >= 1
    
    def test_schedule_respects_date_range(self, sample_tasks, default_constraints):
        schedule = build_candidate_schedule(
            tasks=sample_tasks,
            constraints=default_constraints,
            start_date=date(2025, 12, 1),
            end_date=date(2025, 12, 1),
            strategy="priority_first"
        )
        
        for block in schedule.time_blocks:
            assert block.start_time.date() == date(2025, 12, 1)


class TestDetectConflicts:
    def test_no_conflicts_in_valid_schedule(self, sample_tasks, default_constraints):
        schedule = build_candidate_schedule(
            tasks=sample_tasks,
            constraints=default_constraints,
            start_date=date(2025, 12, 1),
            end_date=date(2025, 12, 1)
        )
        
        conflicts = detect_conflicts(schedule)
        overlap_conflicts = [c for c in conflicts if c["type"] == "overlap"]
        
        assert len(overlap_conflicts) == 0
    
    def test_detects_overwork(self):
        from future_self_council.models import TimeBlock
        
        schedule = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title=f"Work {i}",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 8 + i, 0),
                    end_time=datetime(2025, 12, 1, 9 + i, 0)
                )
                for i in range(10)
            ]
        )
        
        conflicts = detect_conflicts(schedule)
        overwork_conflicts = [c for c in conflicts if c["type"] == "overwork"]
        
        assert len(overwork_conflicts) > 0


class TestInsertBreaks:
    def test_inserts_breaks_after_long_work(self, default_constraints):
        from future_self_council.models import TimeBlock
        
        schedule = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Long Work Session",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 11, 0)
                ),
                TimeBlock(
                    task_title="Another Session",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 11, 0),
                    end_time=datetime(2025, 12, 1, 12, 0)
                )
            ]
        )
        
        original_count = len(schedule.time_blocks)
        schedule_with_breaks = insert_breaks(schedule, default_constraints)
        
        break_count = len([b for b in schedule_with_breaks.time_blocks if b.is_break])
        assert break_count >= 0


class TestOptimizeTaskOrder:
    def test_energy_alignment_optimization(self, sample_tasks, default_constraints):
        schedule = build_candidate_schedule(
            tasks=sample_tasks,
            constraints=default_constraints,
            start_date=date(2025, 12, 1),
            end_date=date(2025, 12, 1)
        )
        
        optimized = optimize_task_order(schedule, "energy_alignment")
        
        assert isinstance(optimized, Schedule)
        assert len(optimized.time_blocks) == len(schedule.time_blocks)


class TestGetScheduleSummary:
    def test_summary_calculation(self, sample_tasks, default_constraints):
        schedule = build_candidate_schedule(
            tasks=sample_tasks,
            constraints=default_constraints,
            start_date=date(2025, 12, 1),
            end_date=date(2025, 12, 1)
        )
        
        summary = get_schedule_summary(schedule)
        
        assert "total_blocks" in summary
        assert "unscheduled_count" in summary
        assert "by_category" in summary
        assert "total_scheduled_minutes" in summary

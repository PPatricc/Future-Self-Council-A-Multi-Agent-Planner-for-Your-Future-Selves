import pytest
from datetime import datetime, date, time, timedelta

from future_self_council.models import (
    Task,
    TaskCategory,
    TaskPriority,
    TimeBlock,
    Schedule,
    UserConstraints,
    TimeWindow,
    ScoreVector,
    TransportMode,
)


class TestTask:
    def test_task_creation(self):
        task = Task(
            title="Test Task",
            category=TaskCategory.WORK,
            duration_minutes=60,
            priority=TaskPriority.HIGH
        )
        
        assert task.title == "Test Task"
        assert task.category == TaskCategory.WORK
        assert task.duration_minutes == 60
        assert task.priority == TaskPriority.HIGH
        assert task.is_flexible is True
    
    def test_task_duration_rounding(self):
        task = Task(
            title="Test",
            category=TaskCategory.WORK,
            duration_minutes=37
        )
        assert task.duration_minutes == 40
    
    def test_task_with_deadline(self):
        deadline = datetime(2025, 12, 15, 17, 0)
        task = Task(
            title="Deadline Task",
            category=TaskCategory.WORK,
            duration_minutes=60,
            deadline=deadline
        )
        
        assert task.deadline == deadline


class TestTimeBlock:
    def test_time_block_creation(self):
        start = datetime(2025, 12, 1, 9, 0)
        end = datetime(2025, 12, 1, 10, 0)
        
        block = TimeBlock(
            task_title="Meeting",
            category=TaskCategory.WORK,
            start_time=start,
            end_time=end
        )
        
        assert block.task_title == "Meeting"
        assert block.duration_minutes == 60
        assert block.is_break is False
    
    def test_break_block(self):
        start = datetime(2025, 12, 1, 10, 0)
        end = datetime(2025, 12, 1, 10, 15)
        
        block = TimeBlock(
            task_title="Break",
            category=TaskCategory.REST,
            start_time=start,
            end_time=end,
            is_break=True
        )
        
        assert block.is_break is True
        assert block.duration_minutes == 15


class TestSchedule:
    def test_schedule_creation(self):
        schedule = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1)
        )
        
        assert schedule.date_range_start == date(2025, 12, 1)
        assert len(schedule.time_blocks) == 0
        assert len(schedule.unscheduled_tasks) == 0
    
    def test_schedule_has_no_conflicts(self):
        schedule = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Task 1",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 10, 0)
                ),
                TimeBlock(
                    task_title="Task 2",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 10, 0),
                    end_time=datetime(2025, 12, 1, 11, 0)
                )
            ]
        )
        
        assert schedule.has_conflicts() is False
    
    def test_schedule_has_conflicts(self):
        schedule = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Task 1",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 10, 30)
                ),
                TimeBlock(
                    task_title="Task 2",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 10, 0),
                    end_time=datetime(2025, 12, 1, 11, 0)
                )
            ]
        )
        
        assert schedule.has_conflicts() is True
    
    def test_get_blocks_for_date(self):
        schedule = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 2),
            time_blocks=[
                TimeBlock(
                    task_title="Day 1 Task",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 10, 0)
                ),
                TimeBlock(
                    task_title="Day 2 Task",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 2, 9, 0),
                    end_time=datetime(2025, 12, 2, 10, 0)
                )
            ]
        )
        
        day1_blocks = schedule.get_blocks_for_date(date(2025, 12, 1))
        assert len(day1_blocks) == 1
        assert day1_blocks[0].task_title == "Day 1 Task"


class TestScoreVector:
    def test_score_vector_creation(self):
        scores = ScoreVector(
            comfort=70,
            career=80,
            health=75,
            sustainability=65,
            feasibility=90
        )
        
        assert scores.comfort == 70
        assert scores.career == 80
    
    def test_composite_score(self):
        scores = ScoreVector(
            comfort=100,
            career=100,
            health=100,
            sustainability=100,
            feasibility=100
        )
        
        assert scores.composite_score == 100.0
    
    def test_composite_score_weighted(self):
        scores = ScoreVector(
            comfort=50,
            career=50,
            health=50,
            sustainability=50,
            feasibility=50
        )
        
        assert scores.composite_score == 50.0


class TestUserConstraints:
    def test_default_constraints(self):
        constraints = UserConstraints()
        
        assert constraints.min_sleep_hours == 7.0
        assert constraints.max_work_hours_per_day == 8.0
        assert constraints.exercise_minutes_per_day == 30
    
    def test_custom_constraints(self):
        constraints = UserConstraints(
            min_sleep_hours=8.0,
            max_work_hours_per_day=6.0,
            exercise_minutes_per_day=45
        )
        
        assert constraints.min_sleep_hours == 8.0
        assert constraints.max_work_hours_per_day == 6.0
        assert constraints.exercise_minutes_per_day == 45
    
    def test_time_window(self):
        window = TimeWindow(
            start=time(9, 0),
            end=time(17, 0),
            date=date(2025, 12, 1)
        )
        
        assert window.duration_minutes == 8 * 60

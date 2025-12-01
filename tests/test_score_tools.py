import pytest
from datetime import datetime, date, timedelta

from future_self_council.models import (
    Task,
    TaskCategory,
    TaskPriority,
    Schedule,
    TimeBlock,
    UserConstraints,
    ScoreVector,
)
from future_self_council.tools.score_tools import (
    score_schedule,
    calculate_composite_score,
    get_score_breakdown,
    compare_schedules,
)


@pytest.fixture
def balanced_schedule():
    return Schedule(
        date_range_start=date(2025, 12, 1),
        date_range_end=date(2025, 12, 1),
        time_blocks=[
            TimeBlock(
                task_title="Deep Work",
                category=TaskCategory.WORK,
                start_time=datetime(2025, 12, 1, 9, 0),
                end_time=datetime(2025, 12, 1, 11, 0)
            ),
            TimeBlock(
                task_title="Break",
                category=TaskCategory.REST,
                start_time=datetime(2025, 12, 1, 11, 0),
                end_time=datetime(2025, 12, 1, 11, 15),
                is_break=True
            ),
            TimeBlock(
                task_title="Learning",
                category=TaskCategory.LEARNING,
                start_time=datetime(2025, 12, 1, 11, 15),
                end_time=datetime(2025, 12, 1, 12, 15)
            ),
            TimeBlock(
                task_title="Exercise",
                category=TaskCategory.HEALTH,
                start_time=datetime(2025, 12, 1, 17, 0),
                end_time=datetime(2025, 12, 1, 18, 0)
            ),
            TimeBlock(
                task_title="Personal Time",
                category=TaskCategory.PERSONAL,
                start_time=datetime(2025, 12, 1, 18, 0),
                end_time=datetime(2025, 12, 1, 19, 0)
            )
        ]
    )


@pytest.fixture
def overloaded_schedule():
    return Schedule(
        date_range_start=date(2025, 12, 1),
        date_range_end=date(2025, 12, 1),
        time_blocks=[
            TimeBlock(
                task_title=f"Work Block {i}",
                category=TaskCategory.WORK,
                start_time=datetime(2025, 12, 1, 8 + i, 0),
                end_time=datetime(2025, 12, 1, 9 + i, 0)
            )
            for i in range(12)
        ]
    )


@pytest.fixture
def default_constraints():
    return UserConstraints(
        min_sleep_hours=7,
        max_work_hours_per_day=8,
        exercise_minutes_per_day=30
    )


class TestScoreSchedule:
    def test_returns_score_vector(self, balanced_schedule, default_constraints):
        scores = score_schedule(balanced_schedule, default_constraints)
        
        assert isinstance(scores, ScoreVector)
        assert 0 <= scores.comfort <= 100
        assert 0 <= scores.career <= 100
        assert 0 <= scores.health <= 100
        assert 0 <= scores.sustainability <= 100
        assert 0 <= scores.feasibility <= 100
    
    def test_balanced_schedule_scores_well(self, balanced_schedule, default_constraints):
        scores = score_schedule(balanced_schedule, default_constraints)
        
        assert scores.composite_score >= 50
    
    def test_overloaded_schedule_scores_lower(self, overloaded_schedule, default_constraints):
        scores = score_schedule(overloaded_schedule, default_constraints)
        
        assert scores.health < 70
    
    def test_schedule_with_health_activities_scores_higher_health(self, default_constraints):
        schedule_with_health = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Work",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 12, 0)
                ),
                TimeBlock(
                    task_title="Break",
                    category=TaskCategory.REST,
                    start_time=datetime(2025, 12, 1, 12, 0),
                    end_time=datetime(2025, 12, 1, 12, 30),
                    is_break=True
                ),
                TimeBlock(
                    task_title="Exercise",
                    category=TaskCategory.HEALTH,
                    start_time=datetime(2025, 12, 1, 17, 0),
                    end_time=datetime(2025, 12, 1, 18, 0)
                )
            ]
        )
        
        schedule_without_health = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Work",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 12, 0)
                ),
                TimeBlock(
                    task_title="More Work",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 13, 0),
                    end_time=datetime(2025, 12, 1, 16, 0)
                )
            ]
        )
        
        scores_with = score_schedule(schedule_with_health, default_constraints)
        scores_without = score_schedule(schedule_without_health, default_constraints)
        
        assert scores_with.health >= scores_without.health


class TestCompositeScore:
    def test_perfect_scores_equal_100(self):
        scores = ScoreVector(
            comfort=100,
            career=100,
            health=100,
            sustainability=100,
            feasibility=100
        )
        
        assert calculate_composite_score(scores) == 100.0
    
    def test_zero_scores_equal_zero(self):
        scores = ScoreVector(
            comfort=0,
            career=0,
            health=0,
            sustainability=0,
            feasibility=0
        )
        
        assert calculate_composite_score(scores) == 0.0
    
    def test_weighted_average(self):
        scores = ScoreVector(
            comfort=50,
            career=50,
            health=50,
            sustainability=50,
            feasibility=50
        )
        
        assert calculate_composite_score(scores) == 50.0


class TestScoreBreakdown:
    def test_breakdown_contains_all_dimensions(self, balanced_schedule, default_constraints):
        scores = score_schedule(balanced_schedule, default_constraints)
        breakdown = get_score_breakdown(scores)
        
        assert "dimensions" in breakdown
        assert "comfort" in breakdown["dimensions"]
        assert "career" in breakdown["dimensions"]
        assert "health" in breakdown["dimensions"]
        assert "sustainability" in breakdown["dimensions"]
        assert "feasibility" in breakdown["dimensions"]
    
    def test_breakdown_includes_weights(self, balanced_schedule, default_constraints):
        scores = score_schedule(balanced_schedule, default_constraints)
        breakdown = get_score_breakdown(scores)
        
        for dim in breakdown["dimensions"].values():
            assert "weight" in dim
            assert "weighted" in dim


class TestCompareSchedules:
    def test_comparison_returns_differences(self, balanced_schedule, overloaded_schedule, default_constraints):
        score_schedule(balanced_schedule, default_constraints)
        score_schedule(overloaded_schedule, default_constraints)
        
        comparison = compare_schedules(balanced_schedule, overloaded_schedule)
        
        assert "differences" in comparison
        assert "composite_difference" in comparison
        assert "winner" in comparison
    
    def test_identifies_winner(self, balanced_schedule, overloaded_schedule, default_constraints):
        score_schedule(balanced_schedule, default_constraints)
        score_schedule(overloaded_schedule, default_constraints)
        
        comparison = compare_schedules(balanced_schedule, overloaded_schedule)
        
        assert comparison["winner"] in [balanced_schedule.id, overloaded_schedule.id]

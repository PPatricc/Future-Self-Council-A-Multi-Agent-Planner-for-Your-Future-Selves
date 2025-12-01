import pytest
from datetime import datetime, date, timedelta

from future_self_council.models import (
    Task,
    TaskCategory,
    TaskPriority,
    Schedule,
    TimeBlock,
    UserConstraints,
    AgentFeedback,
)
from future_self_council.agents.present_self_agent import PresentSelfAgent
from future_self_council.agents.career_future_agent import CareerFutureAgent
from future_self_council.agents.health_future_agent import HealthFutureAgent
from future_self_council.agents.planet_budget_future_agent import PlanetBudgetFutureAgent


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
                task_title=f"Work {i}",
                category=TaskCategory.WORK,
                start_time=datetime(2025, 12, 1, 6 + i, 0),
                end_time=datetime(2025, 12, 1, 7 + i, 0)
            )
            for i in range(14)
        ]
    )


@pytest.fixture
def default_constraints():
    return UserConstraints()


class TestPresentSelfAgent:
    def test_evaluate_schedule_returns_feedback(self, balanced_schedule, default_constraints):
        agent = PresentSelfAgent()
        feedback = agent.evaluate_schedule(balanced_schedule, default_constraints)
        
        assert isinstance(feedback, AgentFeedback)
        assert feedback.agent_name == "Present Self"
        assert 0 <= feedback.satisfaction_score <= 100
    
    def test_satisfaction_decreases_with_overwork(self, balanced_schedule, overloaded_schedule, default_constraints):
        agent = PresentSelfAgent()
        
        balanced_feedback = agent.evaluate_schedule(balanced_schedule, default_constraints)
        overloaded_feedback = agent.evaluate_schedule(overloaded_schedule, default_constraints)
        
        assert balanced_feedback.satisfaction_score > overloaded_feedback.satisfaction_score
    
    def test_vetoes_early_morning_tasks(self, default_constraints):
        agent = PresentSelfAgent()
        
        early_schedule = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Too Early Task",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 6, 0),
                    end_time=datetime(2025, 12, 1, 7, 0)
                )
            ]
        )
        
        feedback = agent.evaluate_schedule(early_schedule, default_constraints)
        
        assert len(feedback.vetoed_blocks) > 0


class TestCareerFutureAgent:
    def test_evaluate_schedule_returns_feedback(self, balanced_schedule, default_constraints):
        agent = CareerFutureAgent()
        feedback = agent.evaluate_schedule(balanced_schedule, default_constraints)
        
        assert isinstance(feedback, AgentFeedback)
        assert feedback.agent_name == "Career Future Self"
    
    def test_values_learning_time(self, default_constraints):
        agent = CareerFutureAgent()
        
        with_learning = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Learning",
                    category=TaskCategory.LEARNING,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 10, 0)
                )
            ]
        )
        
        without_learning = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Rest",
                    category=TaskCategory.REST,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 10, 0)
                )
            ]
        )
        
        learning_score = agent.get_satisfaction_score(with_learning, default_constraints)
        no_learning_score = agent.get_satisfaction_score(without_learning, default_constraints)
        
        assert learning_score > no_learning_score
    
    def test_values_morning_career_time(self, default_constraints):
        agent = CareerFutureAgent()
        
        morning_work = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Deep Work",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 11, 0)
                )
            ]
        )
        
        feedback = agent.evaluate_schedule(morning_work, default_constraints)
        
        assert "Good placement" in str(feedback.annotations) or feedback.satisfaction_score >= 50


class TestHealthFutureAgent:
    def test_evaluate_schedule_returns_feedback(self, balanced_schedule, default_constraints):
        agent = HealthFutureAgent()
        feedback = agent.evaluate_schedule(balanced_schedule, default_constraints)
        
        assert isinstance(feedback, AgentFeedback)
        assert feedback.agent_name == "Health Future Self"
    
    def test_vetoes_late_night_tasks(self, default_constraints):
        agent = HealthFutureAgent()
        
        late_schedule = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Late Night Work",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 22, 0),
                    end_time=datetime(2025, 12, 1, 23, 0)
                )
            ]
        )
        
        feedback = agent.evaluate_schedule(late_schedule, default_constraints)
        
        assert len(feedback.vetoed_blocks) > 0
    
    def test_values_exercise(self, default_constraints):
        agent = HealthFutureAgent()
        
        with_exercise = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Exercise",
                    category=TaskCategory.HEALTH,
                    start_time=datetime(2025, 12, 1, 17, 0),
                    end_time=datetime(2025, 12, 1, 18, 0)
                )
            ]
        )
        
        without_exercise = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Work",
                    category=TaskCategory.WORK,
                    start_time=datetime(2025, 12, 1, 17, 0),
                    end_time=datetime(2025, 12, 1, 18, 0)
                )
            ]
        )
        
        exercise_score = agent.get_satisfaction_score(with_exercise, default_constraints)
        no_exercise_score = agent.get_satisfaction_score(without_exercise, default_constraints)
        
        assert exercise_score > no_exercise_score


class TestPlanetBudgetFutureAgent:
    def test_evaluate_schedule_returns_feedback(self, balanced_schedule, default_constraints):
        agent = PlanetBudgetFutureAgent()
        feedback = agent.evaluate_schedule(balanced_schedule, default_constraints)
        
        assert isinstance(feedback, AgentFeedback)
        assert feedback.agent_name == "Planet & Budget Future Self"
    
    def test_penalizes_many_errands(self, default_constraints):
        agent = PlanetBudgetFutureAgent()
        
        many_errands = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title=f"Errand {i}",
                    category=TaskCategory.ERRANDS,
                    start_time=datetime(2025, 12, 1, 9 + i, 0),
                    end_time=datetime(2025, 12, 1, 10 + i, 0)
                )
                for i in range(5)
            ]
        )
        
        few_errands = Schedule(
            date_range_start=date(2025, 12, 1),
            date_range_end=date(2025, 12, 1),
            time_blocks=[
                TimeBlock(
                    task_title="Single Errand",
                    category=TaskCategory.ERRANDS,
                    start_time=datetime(2025, 12, 1, 10, 0),
                    end_time=datetime(2025, 12, 1, 11, 0)
                )
            ]
        )
        
        many_score = agent.get_satisfaction_score(many_errands, default_constraints)
        few_score = agent.get_satisfaction_score(few_errands, default_constraints)
        
        assert few_score >= many_score
    
    def test_provides_carbon_annotations(self, balanced_schedule, default_constraints):
        agent = PlanetBudgetFutureAgent()
        feedback = agent.evaluate_schedule(balanced_schedule, default_constraints)
        
        assert "carbon_total" in feedback.annotations

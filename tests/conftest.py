import pytest
from datetime import datetime, date, time, timedelta

from future_self_council.models import (
    Task,
    TaskCategory,
    TaskPriority,
    TimeBlock,
    Schedule,
    UserConstraints,
    TransportMode,
    UserProfile,
    SessionContext,
)


@pytest.fixture
def sample_task():
    return Task(
        id="task-001",
        title="Team Meeting",
        category=TaskCategory.WORK,
        priority=TaskPriority.HIGH,
        estimated_duration_minutes=60,
        deadline=datetime.now() + timedelta(days=1),
        location="Conference Room A",
        is_flexible=False,
    )


@pytest.fixture
def sample_tasks():
    now = datetime.now()
    return [
        Task(
            id="task-001",
            title="Morning Standup",
            category=TaskCategory.WORK,
            priority=TaskPriority.HIGH,
            estimated_duration_minutes=30,
            deadline=now + timedelta(hours=2),
            is_flexible=False,
        ),
        Task(
            id="task-002",
            title="Deep Work Session",
            category=TaskCategory.WORK,
            priority=TaskPriority.HIGH,
            estimated_duration_minutes=120,
            deadline=now + timedelta(days=1),
            is_flexible=True,
        ),
        Task(
            id="task-003",
            title="Gym Workout",
            category=TaskCategory.HEALTH,
            priority=TaskPriority.MEDIUM,
            estimated_duration_minutes=60,
            is_flexible=True,
        ),
        Task(
            id="task-004",
            title="Online Course",
            category=TaskCategory.LEARNING,
            priority=TaskPriority.MEDIUM,
            estimated_duration_minutes=45,
            is_flexible=True,
        ),
        Task(
            id="task-005",
            title="Grocery Shopping",
            category=TaskCategory.ERRAND,
            priority=TaskPriority.LOW,
            estimated_duration_minutes=30,
            preferred_transport=TransportMode.BIKE,
            is_flexible=True,
        ),
    ]


@pytest.fixture
def sample_time_block(sample_task):
    return TimeBlock(
        task_id=sample_task.id,
        start_time=datetime.now().replace(hour=9, minute=0, second=0, microsecond=0),
        end_time=datetime.now().replace(hour=10, minute=0, second=0, microsecond=0),
        transport_mode=TransportMode.NONE,
    )


@pytest.fixture
def sample_schedule(sample_tasks):
    now = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    blocks = []
    current_time = now
    
    for task in sample_tasks[:3]:
        end_time = current_time + timedelta(minutes=task.estimated_duration_minutes)
        blocks.append(
            TimeBlock(
                task_id=task.id,
                start_time=current_time,
                end_time=end_time,
                transport_mode=TransportMode.NONE,
            )
        )
        current_time = end_time + timedelta(minutes=15)
    
    return Schedule(
        date=date.today(),
        blocks=blocks,
        tasks={task.id: task for task in sample_tasks[:3]},
    )


@pytest.fixture
def sample_constraints():
    return UserConstraints(
        wake_time=time(7, 0),
        sleep_time=time(23, 0),
        work_start=time(9, 0),
        work_end=time(17, 0),
        break_duration_minutes=15,
        max_continuous_work_minutes=90,
        preferred_transport=TransportMode.PUBLIC_TRANSIT,
        carbon_budget_kg=5.0,
        monetary_budget=50.0,
    )


@pytest.fixture
def sample_user_profile():
    return UserProfile(
        user_id="user-001",
        name="Test User",
        career_goals=["Become a senior engineer", "Learn machine learning"],
        health_goals=["Exercise 3x per week", "Sleep 8 hours"],
        sustainability_goals=["Reduce carbon footprint", "Use public transit"],
        preferred_work_hours=(time(9, 0), time(17, 0)),
        energy_pattern="morning_person",
    )


@pytest.fixture
def sample_session_context(sample_user_profile, sample_constraints):
    return SessionContext(
        session_id="session-001",
        user_profile=sample_user_profile,
        constraints=sample_constraints,
        planning_date=date.today(),
    )

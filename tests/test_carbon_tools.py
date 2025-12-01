import pytest
from datetime import datetime, date, timedelta

from future_self_council.models import (
    Schedule,
    TimeBlock,
    TaskCategory,
    CarbonEstimate,
    MealType,
)
from future_self_council.tools.carbon_budget_tools import (
    estimate_carbon_footprint,
    estimate_daily_cost,
    calculate_sustainability_metrics,
    suggest_sustainable_alternatives,
)


@pytest.fixture
def sample_schedule():
    return Schedule(
        date_range_start=date(2025, 12, 1),
        date_range_end=date(2025, 12, 1),
        time_blocks=[
            TimeBlock(
                task_title="Remote Work",
                category=TaskCategory.WORK,
                start_time=datetime(2025, 12, 1, 9, 0),
                end_time=datetime(2025, 12, 1, 12, 0)
            ),
            TimeBlock(
                task_title="Grocery Shopping",
                category=TaskCategory.ERRANDS,
                start_time=datetime(2025, 12, 1, 13, 0),
                end_time=datetime(2025, 12, 1, 14, 0)
            ),
            TimeBlock(
                task_title="Pharmacy",
                category=TaskCategory.ERRANDS,
                start_time=datetime(2025, 12, 1, 15, 0),
                end_time=datetime(2025, 12, 1, 15, 30)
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
def schedule_with_many_errands():
    return Schedule(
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


class TestEstimateCarbonFootprint:
    def test_returns_carbon_estimate(self, sample_schedule):
        estimate = estimate_carbon_footprint(sample_schedule)
        
        assert isinstance(estimate, CarbonEstimate)
        assert estimate.total_kg_co2 >= 0
        assert estimate.transport_kg_co2 >= 0
        assert estimate.food_kg_co2 >= 0
    
    def test_errands_increase_transport_carbon(self, schedule_with_many_errands):
        estimate = estimate_carbon_footprint(schedule_with_many_errands)
        
        assert estimate.transport_kg_co2 > 0
    
    def test_generates_recommendations(self, sample_schedule):
        estimate = estimate_carbon_footprint(sample_schedule)
        
        assert isinstance(estimate.recommendations, list)
    
    def test_custom_meal_plan(self, sample_schedule):
        meal_plan = [MealType.DELIVERY, MealType.DELIVERY, MealType.DELIVERY]
        estimate = estimate_carbon_footprint(sample_schedule, meal_plan=meal_plan)
        
        assert estimate.food_kg_co2 > 5


class TestEstimateDailyCost:
    def test_returns_cost_breakdown(self, sample_schedule):
        cost = estimate_daily_cost(sample_schedule)
        
        assert "transport" in cost
        assert "food" in cost
        assert "total" in cost
        assert cost["total"] >= 0
    
    def test_errands_increase_transport_cost(self, schedule_with_many_errands):
        cost = estimate_daily_cost(schedule_with_many_errands)
        
        assert cost["transport"] > 0


class TestSustainabilityMetrics:
    def test_calculates_budget_utilization(self, sample_schedule):
        metrics = calculate_sustainability_metrics(
            sample_schedule,
            user_monthly_carbon_budget_kg=100.0,
            user_monthly_financial_budget_usd=500.0
        )
        
        assert "carbon_budget_utilization_pct" in metrics
        assert "financial_budget_utilization_pct" in metrics
        assert "is_within_carbon_budget" in metrics
        assert "is_within_financial_budget" in metrics
    
    def test_projects_monthly_values(self, sample_schedule):
        metrics = calculate_sustainability_metrics(sample_schedule)
        
        assert "projected_monthly_carbon_kg" in metrics
        assert "projected_monthly_cost_usd" in metrics


class TestSuggestAlternatives:
    def test_suggests_batching_for_multiple_errands(self, schedule_with_many_errands):
        suggestions = suggest_sustainable_alternatives(schedule_with_many_errands)
        
        batch_suggestions = [s for s in suggestions if s["type"] == "batch_errands"]
        assert len(batch_suggestions) > 0
    
    def test_suggests_meal_prep(self, sample_schedule):
        suggestions = suggest_sustainable_alternatives(sample_schedule)
        
        meal_prep_suggestions = [s for s in suggestions if s["type"] == "meal_prep"]
        assert len(meal_prep_suggestions) > 0
    
    def test_suggestions_include_savings(self, schedule_with_many_errands):
        suggestions = suggest_sustainable_alternatives(schedule_with_many_errands)
        
        for suggestion in suggestions:
            if suggestion["type"] != "meal_prep":
                continue
            assert "potential_carbon_savings_kg" in suggestion
            assert "potential_cost_savings_usd" in suggestion

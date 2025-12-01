from __future__ import annotations

from datetime import datetime
from typing import Optional

from future_self_council.models import (
    Schedule,
    TimeBlock,
    CarbonEstimate,
    TaskCategory,
    TransportMode,
    MealType,
)
from future_self_council.config import get_settings
from future_self_council.logging_config import get_logger, LogContext, get_metrics_collector

logger = get_logger("tools.carbon_budget")

TRANSPORT_CARBON_KG_PER_KM = {
    TransportMode.WALK: 0.0,
    TransportMode.BIKE: 0.0,
    TransportMode.PUBLIC_TRANSIT: 0.089,
    TransportMode.CAR: 0.21,
    TransportMode.REMOTE: 0.0,
}

TRANSPORT_COST_USD_PER_KM = {
    TransportMode.WALK: 0.0,
    TransportMode.BIKE: 0.02,
    TransportMode.PUBLIC_TRANSIT: 0.15,
    TransportMode.CAR: 0.50,
    TransportMode.REMOTE: 0.0,
}

MEAL_CARBON_KG = {
    MealType.HOME_COOKED: 0.5,
    MealType.DELIVERY: 2.5,
    MealType.RESTAURANT: 1.8,
    MealType.MEAL_PREP: 0.3,
}

MEAL_COST_USD = {
    MealType.HOME_COOKED: 5.0,
    MealType.DELIVERY: 18.0,
    MealType.RESTAURANT: 15.0,
    MealType.MEAL_PREP: 4.0,
}


def estimate_carbon_footprint(
    schedule: Schedule,
    transport_distances_km: Optional[dict[str, float]] = None,
    meal_plan: Optional[list[MealType]] = None
) -> CarbonEstimate:
    with LogContext(tool_name="estimate_carbon_footprint"):
        metrics = get_metrics_collector()
        start_time = datetime.now()
        
        transport_carbon = 0.0
        transport_cost = 0.0
        
        if transport_distances_km:
            for block in schedule.time_blocks:
                if block.is_break:
                    continue
                
                block_id = block.task_id or block.id
                distance = transport_distances_km.get(block_id, 0)
                
                mode = TransportMode.REMOTE
                transport_carbon += TRANSPORT_CARBON_KG_PER_KM.get(mode, 0) * distance * 2
                transport_cost += TRANSPORT_COST_USD_PER_KM.get(mode, 0) * distance * 2
        else:
            errands = [
                b for b in schedule.time_blocks 
                if b.category == TaskCategory.ERRANDS and not b.is_break
            ]
            transport_carbon = len(errands) * 1.5
            transport_cost = len(errands) * 3.0
        
        food_carbon = 0.0
        food_cost = 0.0
        
        if meal_plan:
            for meal in meal_plan:
                food_carbon += MEAL_CARBON_KG.get(meal, 1.0)
                food_cost += MEAL_COST_USD.get(meal, 10.0)
        else:
            days = (schedule.date_range_end - schedule.date_range_start).days + 1
            meals_per_day = 3
            food_carbon = days * meals_per_day * MEAL_CARBON_KG[MealType.HOME_COOKED]
            food_cost = days * meals_per_day * MEAL_COST_USD[MealType.HOME_COOKED]
        
        total_carbon = transport_carbon + food_carbon
        total_cost = transport_cost + food_cost
        
        recommendations = _generate_recommendations(
            transport_carbon, 
            food_carbon, 
            total_cost,
            schedule
        )
        
        estimate = CarbonEstimate(
            transport_kg_co2=round(transport_carbon, 2),
            food_kg_co2=round(food_carbon, 2),
            total_kg_co2=round(total_carbon, 2),
            estimated_cost_usd=round(total_cost, 2),
            recommendations=recommendations
        )
        
        duration_ms = (datetime.now() - start_time).total_seconds() * 1000
        metrics.record_tool_call("estimate_carbon_footprint", duration_ms)
        
        logger.info(
            f"Carbon estimate: {total_carbon:.2f} kg CO2, "
            f"Cost: ${total_cost:.2f}"
        )
        
        return estimate


def _generate_recommendations(
    transport_carbon: float,
    food_carbon: float,
    total_cost: float,
    schedule: Schedule
) -> list[str]:
    recommendations = []
    
    if transport_carbon > 5:
        recommendations.append(
            "Consider batching errands to reduce trips, or use public transit/bike for short distances"
        )
    
    if food_carbon > 5:
        recommendations.append(
            "Meal prepping on weekends can reduce food-related emissions by up to 40%"
        )
    
    if total_cost > 50:
        recommendations.append(
            "Home-cooked meals and walking for short trips can significantly reduce daily expenses"
        )
    
    errands = [
        b for b in schedule.time_blocks 
        if b.category == TaskCategory.ERRANDS and not b.is_break
    ]
    if len(errands) > 2:
        recommendations.append(
            f"You have {len(errands)} separate errands - consider grouping them into fewer trips"
        )
    
    if not recommendations:
        recommendations.append(
            "Great job! Your schedule is relatively sustainable"
        )
    
    return recommendations


def estimate_daily_cost(
    schedule: Schedule,
    include_transport: bool = True,
    include_food: bool = True,
    meal_plan: Optional[list[MealType]] = None
) -> dict:
    with LogContext(tool_name="estimate_daily_cost"):
        costs = {
            "transport": 0.0,
            "food": 0.0,
            "total": 0.0,
            "breakdown": []
        }
        
        if include_transport:
            errands = [
                b for b in schedule.time_blocks 
                if b.category == TaskCategory.ERRANDS and not b.is_break
            ]
            costs["transport"] = len(errands) * 3.0
            if errands:
                costs["breakdown"].append({
                    "category": "transport",
                    "item": f"{len(errands)} errands",
                    "cost": costs["transport"]
                })
        
        if include_food:
            days = (schedule.date_range_end - schedule.date_range_start).days + 1
            
            if meal_plan:
                for meal in meal_plan:
                    costs["food"] += MEAL_COST_USD.get(meal, 10.0)
            else:
                costs["food"] = days * 3 * MEAL_COST_USD[MealType.HOME_COOKED]
            
            costs["breakdown"].append({
                "category": "food",
                "item": "meals",
                "cost": costs["food"]
            })
        
        costs["total"] = costs["transport"] + costs["food"]
        
        logger.info(f"Daily cost estimate: ${costs['total']:.2f}")
        
        return costs


def calculate_sustainability_metrics(
    schedule: Schedule,
    user_monthly_carbon_budget_kg: float = 100.0,
    user_monthly_financial_budget_usd: float = 500.0
) -> dict:
    with LogContext(tool_name="calculate_sustainability_metrics"):
        carbon_estimate = estimate_carbon_footprint(schedule)
        cost_estimate = estimate_daily_cost(schedule)
        
        days_in_schedule = (schedule.date_range_end - schedule.date_range_start).days + 1
        
        projected_monthly_carbon = (carbon_estimate.total_kg_co2 / days_in_schedule) * 30
        projected_monthly_cost = (cost_estimate["total"] / days_in_schedule) * 30
        
        carbon_utilization = (projected_monthly_carbon / user_monthly_carbon_budget_kg) * 100
        budget_utilization = (projected_monthly_cost / user_monthly_financial_budget_usd) * 100
        
        return {
            "schedule_carbon_kg": carbon_estimate.total_kg_co2,
            "schedule_cost_usd": cost_estimate["total"],
            "projected_monthly_carbon_kg": round(projected_monthly_carbon, 2),
            "projected_monthly_cost_usd": round(projected_monthly_cost, 2),
            "carbon_budget_utilization_pct": round(carbon_utilization, 1),
            "financial_budget_utilization_pct": round(budget_utilization, 1),
            "is_within_carbon_budget": carbon_utilization <= 100,
            "is_within_financial_budget": budget_utilization <= 100,
            "recommendations": carbon_estimate.recommendations
        }


def suggest_sustainable_alternatives(
    schedule: Schedule
) -> list[dict]:
    with LogContext(tool_name="suggest_sustainable_alternatives"):
        suggestions = []
        
        errands = [
            b for b in schedule.time_blocks 
            if b.category == TaskCategory.ERRANDS and not b.is_break
        ]
        
        if len(errands) >= 2:
            suggestions.append({
                "type": "batch_errands",
                "description": "Combine multiple errands into a single trip",
                "potential_carbon_savings_kg": len(errands) * 0.5,
                "potential_cost_savings_usd": len(errands) * 1.5
            })
        
        social_blocks = [
            b for b in schedule.time_blocks 
            if b.category == TaskCategory.SOCIAL and not b.is_break
        ]
        
        for block in social_blocks:
            suggestions.append({
                "type": "virtual_meeting",
                "description": f"Consider making '{block.task_title}' a virtual meeting if appropriate",
                "potential_carbon_savings_kg": 2.0,
                "potential_cost_savings_usd": 5.0
            })
        
        suggestions.append({
            "type": "meal_prep",
            "description": "Dedicate 1-2 hours on weekend for meal prep to avoid delivery/restaurant meals",
            "potential_carbon_savings_kg": 5.0,
            "potential_cost_savings_usd": 40.0
        })
        
        return suggestions

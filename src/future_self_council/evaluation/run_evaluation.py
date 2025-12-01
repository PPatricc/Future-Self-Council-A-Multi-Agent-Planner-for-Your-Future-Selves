from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional

import yaml

from future_self_council.app import create_app
from future_self_council.models import (
    Task,
    TaskCategory,
    TaskPriority,
    TransportMode,
    UserConstraints,
    PlanningRequest,
    Schedule,
)
from future_self_council.evaluation.baseline_strategies import (
    FIFOPlanner,
    PriorityOnlyPlanner,
    RandomPlanner,
    GreedyComfortPlanner,
)
from future_self_council.tools.score_tools import score_schedule
from future_self_council.tools.scheduling_tools import detect_conflicts
from future_self_council.logging_config import setup_logging, get_logger

logger = get_logger("evaluation")


def load_scenarios(scenarios_path: Optional[Path] = None) -> dict:
    if scenarios_path is None:
        scenarios_path = Path(__file__).parent / "scenarios.yaml"
    
    with open(scenarios_path, "r") as f:
        return yaml.safe_load(f)


def parse_scenario_tasks(scenario: dict) -> list[Task]:
    tasks = []
    base_date = date.today()
    
    for t in scenario.get("tasks", []):
        deadline = datetime.combine(base_date, datetime.min.time().replace(hour=23, minute=59))
        
        tasks.append(Task(
            title=t["title"],
            category=TaskCategory(t.get("category", "work")),
            duration_minutes=t.get("duration_minutes", 60),
            deadline=deadline,
            priority=TaskPriority(t.get("priority", "medium")),
            transport_mode=TransportMode(t.get("transport_mode", "remote")),
            energy_level_required=t.get("energy_level_required", 5)
        ))
    
    return tasks


def parse_scenario_constraints(scenario: dict) -> UserConstraints:
    constraints_data = scenario.get("constraints", {})
    
    return UserConstraints(
        min_sleep_hours=constraints_data.get("min_sleep_hours", 7),
        max_work_hours_per_day=constraints_data.get("max_work_hours_per_day", 8),
        exercise_minutes_per_day=constraints_data.get("exercise_minutes_per_day", 30)
    )


def evaluate_schedule(schedule: Schedule, constraints: UserConstraints) -> dict:
    if not schedule.scores:
        score_schedule(schedule, constraints)
    
    conflicts = detect_conflicts(schedule)
    
    return {
        "composite_score": schedule.scores.composite_score if schedule.scores else 0,
        "comfort_score": schedule.scores.comfort if schedule.scores else 0,
        "career_score": schedule.scores.career if schedule.scores else 0,
        "health_score": schedule.scores.health if schedule.scores else 0,
        "sustainability_score": schedule.scores.sustainability if schedule.scores else 0,
        "feasibility_score": schedule.scores.feasibility if schedule.scores else 0,
        "unscheduled_count": len(schedule.unscheduled_tasks),
        "conflict_count": len(conflicts),
        "total_blocks": len(schedule.time_blocks),
        "break_count": len([b for b in schedule.time_blocks if b.is_break])
    }


def run_baseline_evaluation(
    tasks: list[Task],
    constraints: UserConstraints,
    start_date: date,
    end_date: date
) -> dict[str, dict]:
    results = {}
    
    baselines = [
        FIFOPlanner(),
        PriorityOnlyPlanner(),
        RandomPlanner(seed=42),
        GreedyComfortPlanner()
    ]
    
    for baseline in baselines:
        schedule = baseline.plan(tasks, constraints, start_date, end_date)
        metrics = evaluate_schedule(schedule, constraints)
        results[baseline.name] = {
            "metrics": metrics,
            "schedule_id": schedule.id
        }
    
    return results


async def run_council_evaluation(
    tasks: list[Task],
    constraints: UserConstraints,
    max_iterations: int = 5,
    quality_threshold: float = 70.0,
    use_llm: bool = False
) -> dict:
    app = create_app(use_llm=use_llm)
    
    request = PlanningRequest(
        tasks=tasks,
        constraints=constraints,
        planning_horizon_days=1,
        max_iterations=max_iterations,
        quality_threshold=quality_threshold
    )
    
    result = await app.plan(request)
    
    metrics = evaluate_schedule(result.schedule, constraints)
    metrics["iterations_used"] = result.iterations_used
    metrics["execution_time_seconds"] = result.execution_time_seconds
    metrics["agent_consensus"] = result.agent_consensus
    
    return {
        "metrics": metrics,
        "schedule_id": result.schedule.id
    }


def run_evaluation(
    scenarios_path: Optional[Path] = None,
    output_path: Optional[Path] = None,
    use_llm: bool = False,
    verbose: bool = True
) -> dict:
    setup_logging()
    
    scenarios_data = load_scenarios(scenarios_path)
    config = scenarios_data.get("evaluation_config", {})
    
    max_iterations = config.get("max_iterations", 5)
    quality_threshold = config.get("quality_threshold", 70.0)
    
    all_results = {
        "timestamp": datetime.now().isoformat(),
        "config": config,
        "scenarios": {}
    }
    
    for scenario in scenarios_data.get("scenarios", []):
        scenario_name = scenario["name"]
        
        if verbose:
            print(f"\n{'='*60}")
            print(f"Evaluating scenario: {scenario_name}")
            print(f"Description: {scenario.get('description', 'N/A')}")
            print(f"{'='*60}")
        
        tasks = parse_scenario_tasks(scenario)
        constraints = parse_scenario_constraints(scenario)
        
        start_date = date.today()
        end_date = start_date
        
        if verbose:
            print(f"\nTasks: {len(tasks)}")
            for t in tasks:
                print(f"  - {t.title} ({t.category.value}, {t.duration_minutes}min, {t.priority.value})")
        
        if verbose:
            print("\nRunning baseline evaluations...")
        
        baseline_results = run_baseline_evaluation(tasks, constraints, start_date, end_date)
        
        if verbose:
            print("Running Future Self Council evaluation...")
        
        council_result = asyncio.run(run_council_evaluation(
            tasks=tasks,
            constraints=constraints,
            max_iterations=max_iterations,
            quality_threshold=quality_threshold,
            use_llm=use_llm
        ))
        
        scenario_results = {
            "task_count": len(tasks),
            "baselines": baseline_results,
            "council": council_result,
            "comparison": {}
        }
        
        council_score = council_result["metrics"]["composite_score"]
        
        for baseline_name, baseline_data in baseline_results.items():
            baseline_score = baseline_data["metrics"]["composite_score"]
            improvement = council_score - baseline_score
            scenario_results["comparison"][baseline_name] = {
                "baseline_score": baseline_score,
                "council_score": council_score,
                "improvement": improvement,
                "improvement_pct": (improvement / max(baseline_score, 0.01)) * 100
            }
        
        all_results["scenarios"][scenario_name] = scenario_results
        
        if verbose:
            print(f"\nResults for {scenario_name}:")
            print(f"  Council Score: {council_score:.1f}")
            for baseline_name, comp in scenario_results["comparison"].items():
                print(f"  vs {baseline_name}: {comp['baseline_score']:.1f} -> {council_score:.1f} ({comp['improvement']:+.1f})")
    
    summary = compute_summary(all_results)
    all_results["summary"] = summary
    
    if verbose:
        print("\n" + "="*60)
        print("EVALUATION SUMMARY")
        print("="*60)
        print(f"Scenarios evaluated: {summary['scenario_count']}")
        print(f"Average Council Score: {summary['avg_council_score']:.1f}")
        print(f"Average Improvement over FIFO: {summary['avg_improvement_over_fifo']:.1f}")
        print(f"Win Rate vs Baselines: {summary['win_rate_pct']:.1f}%")
    
    if output_path:
        with open(output_path, "w") as f:
            json.dump(all_results, f, indent=2, default=str)
        if verbose:
            print(f"\nResults saved to {output_path}")
    
    return all_results


def compute_summary(results: dict) -> dict:
    scenarios = results.get("scenarios", {})
    
    if not scenarios:
        return {}
    
    council_scores = []
    improvements_over_fifo = []
    wins = 0
    total_comparisons = 0
    
    for scenario_name, scenario_data in scenarios.items():
        council_score = scenario_data["council"]["metrics"]["composite_score"]
        council_scores.append(council_score)
        
        for baseline_name, comp in scenario_data.get("comparison", {}).items():
            total_comparisons += 1
            if comp["improvement"] > 0:
                wins += 1
            
            if baseline_name == "FIFO Baseline":
                improvements_over_fifo.append(comp["improvement"])
    
    return {
        "scenario_count": len(scenarios),
        "avg_council_score": sum(council_scores) / len(council_scores) if council_scores else 0,
        "min_council_score": min(council_scores) if council_scores else 0,
        "max_council_score": max(council_scores) if council_scores else 0,
        "avg_improvement_over_fifo": (
            sum(improvements_over_fifo) / len(improvements_over_fifo) 
            if improvements_over_fifo else 0
        ),
        "win_rate_pct": (wins / total_comparisons * 100) if total_comparisons > 0 else 0,
        "total_wins": wins,
        "total_comparisons": total_comparisons
    }


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Run Future Self Council evaluation")
    parser.add_argument(
        "--scenarios",
        type=Path,
        default=None,
        help="Path to scenarios YAML file"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evaluation_results.json"),
        help="Path to save results"
    )
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Use LLM for mediation (requires API key)"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress verbose output"
    )
    
    args = parser.parse_args()
    
    results = run_evaluation(
        scenarios_path=args.scenarios,
        output_path=args.output,
        use_llm=args.use_llm,
        verbose=not args.quiet
    )

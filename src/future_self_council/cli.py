from __future__ import annotations

import json
import sys
from datetime import datetime, date, time, timedelta
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from future_self_council.app import create_app
from future_self_council.models import (
    Task,
    TaskCategory,
    TaskPriority,
    TransportMode,
    UserConstraints,
    TimeWindow,
    HardConstraint,
    SoftPreference,
    PlanningRequest,
)
from future_self_council.config import get_settings

app = typer.Typer(
    name="future-self-council",
    help="A Multi-Agent Planner for Your Future Selves",
    add_completion=False
)
console = Console()


def load_input_file(file_path: Path) -> dict:
    with open(file_path, "r") as f:
        return json.load(f)


def parse_tasks(tasks_data: list[dict]) -> list[Task]:
    tasks = []
    for t in tasks_data:
        deadline = None
        if t.get("deadline"):
            deadline = datetime.fromisoformat(t["deadline"])
        
        tasks.append(Task(
            title=t["title"],
            category=TaskCategory(t.get("category", "work")),
            duration_minutes=t.get("duration_minutes", 60),
            deadline=deadline,
            priority=TaskPriority(t.get("priority", "medium")),
            location=t.get("location"),
            transport_mode=TransportMode(t.get("transport_mode", "remote")),
            is_flexible=t.get("is_flexible", True),
            preferred_time=t.get("preferred_time"),
            energy_level_required=t.get("energy_level_required", 5)
        ))
    return tasks


def parse_constraints(constraints_data: dict) -> UserConstraints:
    windows = []
    for w in constraints_data.get("available_windows", []):
        windows.append(TimeWindow(
            start=time.fromisoformat(w["start"]),
            end=time.fromisoformat(w["end"]),
            date=date.fromisoformat(w["date"])
        ))
    
    hard = []
    for h in constraints_data.get("hard_constraints", []):
        hard.append(HardConstraint(**h))
    
    soft = []
    for s in constraints_data.get("soft_preferences", []):
        soft.append(SoftPreference(**s))
    
    return UserConstraints(
        available_windows=windows,
        hard_constraints=hard,
        soft_preferences=soft,
        min_sleep_hours=constraints_data.get("min_sleep_hours", 7.0),
        max_work_hours_per_day=constraints_data.get("max_work_hours_per_day", 8.0),
        min_break_minutes_per_work_hour=constraints_data.get("min_break_minutes_per_work_hour", 10),
        exercise_minutes_per_day=constraints_data.get("exercise_minutes_per_day", 30)
    )


def display_schedule(result) -> None:
    schedule = result.schedule
    
    console.print()
    console.print(Panel.fit(
        f"[bold green]Schedule Generated Successfully![/bold green]\n"
        f"Final Score: [cyan]{result.final_score:.1f}[/cyan]/100\n"
        f"Iterations: {result.iterations_used}\n"
        f"Time: {result.execution_time_seconds:.2f}s",
        title="Future Self Council"
    ))
    
    table = Table(title="Scheduled Activities")
    table.add_column("Time", style="cyan")
    table.add_column("Activity", style="white")
    table.add_column("Category", style="magenta")
    table.add_column("Duration", style="green")
    
    for block in sorted(schedule.time_blocks, key=lambda b: b.start_time):
        time_str = f"{block.start_time.strftime('%Y-%m-%d %H:%M')} - {block.end_time.strftime('%H:%M')}"
        activity = block.task_title
        if block.is_break:
            activity = f"[dim]{activity}[/dim]"
        category = block.category.value
        duration = f"{block.duration_minutes} min"
        
        table.add_row(time_str, activity, category, duration)
    
    console.print(table)
    
    if schedule.unscheduled_tasks:
        console.print(f"\n[yellow]⚠ {len(schedule.unscheduled_tasks)} tasks could not be scheduled[/yellow]")
    
    scores_table = Table(title="Score Breakdown")
    scores_table.add_column("Dimension", style="cyan")
    scores_table.add_column("Score", style="green")
    
    if schedule.scores:
        scores_table.add_row("Comfort", f"{schedule.scores.comfort:.1f}")
        scores_table.add_row("Career", f"{schedule.scores.career:.1f}")
        scores_table.add_row("Health", f"{schedule.scores.health:.1f}")
        scores_table.add_row("Sustainability", f"{schedule.scores.sustainability:.1f}")
        scores_table.add_row("Feasibility", f"{schedule.scores.feasibility:.1f}")
        scores_table.add_row("[bold]Composite[/bold]", f"[bold]{schedule.scores.composite_score:.1f}[/bold]")
    
    console.print(scores_table)
    
    consensus_table = Table(title="Agent Consensus")
    consensus_table.add_column("Agent", style="cyan")
    consensus_table.add_column("Satisfaction", style="green")
    
    for agent, score in result.agent_consensus.items():
        consensus_table.add_row(agent, f"{score:.1f}/100")
    
    console.print(consensus_table)
    
    carbon = result.carbon_estimate
    console.print(Panel(
        f"Transport: {carbon.transport_kg_co2:.2f} kg CO₂\n"
        f"Food: {carbon.food_kg_co2:.2f} kg CO₂\n"
        f"[bold]Total: {carbon.total_kg_co2:.2f} kg CO₂[/bold]\n"
        f"Estimated Cost: ${carbon.estimated_cost_usd:.2f}",
        title="🌍 Environmental Impact"
    ))
    
    if carbon.recommendations:
        console.print("\n[green]💡 Recommendations:[/green]")
        for rec in carbon.recommendations:
            console.print(f"  • {rec}")


@app.command()
def plan(
    input_file: Path = typer.Argument(
        ...,
        help="Path to JSON file with tasks and constraints"
    ),
    output_file: Optional[Path] = typer.Option(
        None,
        "--output", "-o",
        help="Path to save the schedule as JSON"
    ),
    max_iterations: int = typer.Option(
        5,
        "--iterations", "-i",
        help="Maximum negotiation iterations"
    ),
    quality_threshold: float = typer.Option(
        70.0,
        "--quality", "-q",
        help="Quality score threshold to stop iteration"
    ),
    no_llm: bool = typer.Option(
        False,
        "--no-llm",
        help="Disable LLM-based mediation (faster, rule-based only)"
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose", "-v",
        help="Show detailed progress"
    )
):
    """
    Generate an optimized schedule using the Future Self Council.
    
    The input file should be a JSON file containing:
    - tasks: list of tasks with title, category, duration, etc.
    - constraints: user constraints like available windows, hard limits
    
    Example:
        future-self-council plan examples/sample_day.json
    """
    settings = get_settings()
    
    if not no_llm and not settings.google_api_key:
        console.print("[yellow]⚠ GOOGLE_API_KEY not set. Running in rule-based mode.[/yellow]")
        console.print("Set your API key in .env or as environment variable for LLM features.\n")
        no_llm = True
    
    if not input_file.exists():
        console.print(f"[red]Error: Input file not found: {input_file}[/red]")
        raise typer.Exit(1)
    
    try:
        data = load_input_file(input_file)
    except json.JSONDecodeError as e:
        console.print(f"[red]Error: Invalid JSON in input file: {e}[/red]")
        raise typer.Exit(1)
    
    tasks = parse_tasks(data.get("tasks", []))
    constraints = parse_constraints(data.get("constraints", {}))
    
    if not tasks:
        console.print("[red]Error: No tasks found in input file[/red]")
        raise typer.Exit(1)
    
    console.print(f"[cyan]Loaded {len(tasks)} tasks from {input_file}[/cyan]")
    
    request = PlanningRequest(
        tasks=tasks,
        constraints=constraints,
        planning_horizon_days=data.get("planning_horizon_days", 1),
        max_iterations=max_iterations,
        quality_threshold=quality_threshold
    )
    
    council_app = create_app(use_llm=not no_llm)
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True
    ) as progress:
        progress.add_task("Council is deliberating...", total=None)
        result = council_app.plan_sync(request)
    
    display_schedule(result)
    
    if output_file:
        output_data = {
            "schedule": {
                "id": result.schedule.id,
                "date_range": {
                    "start": result.schedule.date_range_start.isoformat(),
                    "end": result.schedule.date_range_end.isoformat()
                },
                "time_blocks": [
                    {
                        "id": b.id,
                        "task_title": b.task_title,
                        "category": b.category.value,
                        "start_time": b.start_time.isoformat(),
                        "end_time": b.end_time.isoformat(),
                        "is_break": b.is_break,
                        "justification": b.justification
                    }
                    for b in result.schedule.time_blocks
                ],
                "unscheduled_tasks": result.schedule.unscheduled_tasks
            },
            "scores": {
                "comfort": result.schedule.scores.comfort if result.schedule.scores else 0,
                "career": result.schedule.scores.career if result.schedule.scores else 0,
                "health": result.schedule.scores.health if result.schedule.scores else 0,
                "sustainability": result.schedule.scores.sustainability if result.schedule.scores else 0,
                "feasibility": result.schedule.scores.feasibility if result.schedule.scores else 0,
                "composite": result.final_score
            },
            "agent_consensus": result.agent_consensus,
            "carbon_estimate": {
                "transport_kg_co2": result.carbon_estimate.transport_kg_co2,
                "food_kg_co2": result.carbon_estimate.food_kg_co2,
                "total_kg_co2": result.carbon_estimate.total_kg_co2,
                "estimated_cost_usd": result.carbon_estimate.estimated_cost_usd
            },
            "metadata": {
                "iterations_used": result.iterations_used,
                "execution_time_seconds": result.execution_time_seconds
            }
        }
        
        with open(output_file, "w") as f:
            json.dump(output_data, f, indent=2)
        
        console.print(f"\n[green]✓ Schedule saved to {output_file}[/green]")


@app.command()
def interactive():
    """
    Start an interactive planning session.
    
    This mode allows you to enter tasks one by one and get an optimized schedule.
    """
    console.print(Panel.fit(
        "[bold cyan]Future Self Council[/bold cyan]\n"
        "Interactive Planning Mode\n\n"
        "Enter your tasks and constraints to generate an optimized schedule.",
        title="Welcome"
    ))
    
    tasks = []
    
    console.print("\n[cyan]Enter your tasks (type 'done' when finished):[/cyan]\n")
    
    while True:
        title = typer.prompt("Task title (or 'done')")
        if title.lower() == "done":
            break
        
        category = typer.prompt(
            "Category",
            default="work",
            show_default=True
        )
        
        duration = typer.prompt(
            "Duration (minutes)",
            default="60",
            show_default=True
        )
        
        priority = typer.prompt(
            "Priority (critical/high/medium/low)",
            default="medium",
            show_default=True
        )
        
        try:
            tasks.append(Task(
                title=title,
                category=TaskCategory(category),
                duration_minutes=int(duration),
                priority=TaskPriority(priority),
                deadline=datetime.now() + timedelta(days=1)
            ))
            console.print(f"[green]✓ Added: {title}[/green]\n")
        except ValueError as e:
            console.print(f"[red]Invalid input: {e}[/red]\n")
    
    if not tasks:
        console.print("[yellow]No tasks entered. Exiting.[/yellow]")
        raise typer.Exit(0)
    
    console.print(f"\n[cyan]Creating schedule for {len(tasks)} tasks...[/cyan]\n")
    
    constraints = UserConstraints()
    request = PlanningRequest(
        tasks=tasks,
        constraints=constraints,
        planning_horizon_days=1,
        max_iterations=5,
        quality_threshold=70.0
    )
    
    settings = get_settings()
    use_llm = bool(settings.google_api_key)
    
    council_app = create_app(use_llm=use_llm)
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True
    ) as progress:
        progress.add_task("Council is deliberating...", total=None)
        result = council_app.plan_sync(request)
    
    display_schedule(result)


@app.command()
def version():
    """Show the version and configuration status."""
    from future_self_council import __version__
    
    settings = get_settings()
    
    console.print(Panel.fit(
        f"[bold]Future Self Council[/bold] v{__version__}\n\n"
        f"Gemini Model: {settings.gemini_model}\n"
        f"API Key Set: {'✓' if settings.google_api_key else '✗'}\n"
        f"Cloud Project: {settings.google_cloud_project or 'Not set'}\n"
        f"Memory Bank: {'Enabled' if settings.enable_memory_bank else 'Disabled'}",
        title="Configuration"
    ))


def main():
    app()


if __name__ == "__main__":
    main()

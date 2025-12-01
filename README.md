# Future Self Council

A multi-agent AI system that helps you plan your day by consulting with your future selves. Built with Google's Agent Development Kit (ADK) and Gemini models for the Kaggle "Agents Intensive – Capstone Project" competition.

## Overview

Future Self Council reimagines daily planning as a democratic process where different aspects of your future self—career aspirations, health goals, sustainability values, and present comfort—each have a voice. Rather than a single AI making decisions for you, four specialized agents advocate for different priorities, and an orchestrator synthesizes their feedback into a balanced schedule.

### The Council

- **Present Self Agent**: Advocates for comfort, energy management, and immediate well-being
- **Career Future Agent**: Champions professional growth, skill development, and career advancement
- **Health Future Agent**: Prioritizes physical wellness, exercise, nutrition, and mental health
- **Planet Budget Future Agent**: Ensures sustainability through carbon footprint and budget consciousness

### Key Features

- **Multi-Agent Deliberation**: Each agent evaluates proposed schedules from their unique perspective
- **Iterative Refinement**: The orchestrator runs multiple rounds of feedback and adjustment
- **Carbon & Budget Tracking**: Real-time estimation of environmental and financial impact
- **Session Memory**: Learns from past planning sessions to improve recommendations
- **Comprehensive Scoring**: Multi-dimensional evaluation across comfort, career, health, and sustainability

## Installation

### Prerequisites

- Python 3.10 or higher
- Google Cloud account with Gemini API access
- pip or uv package manager

### Quick Start

```bash
git clone https://github.com/yourusername/future-self-council.git
cd future-self-council

python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac

pip install -e .

cp .env.example .env
# Edit .env with your Google API key
```

### Environment Variables

Create a `.env` file with the following:

```
GOOGLE_API_KEY=your-google-api-key
GOOGLE_CLOUD_PROJECT=your-project-id
LOG_LEVEL=INFO
```

## Usage

### Command Line Interface

Plan a single day:
```bash
future-self plan examples/sample_day.json
```

Plan with verbose output:
```bash
future-self plan examples/sample_day.json --verbose
```

Run evaluation against baseline strategies:
```bash
future-self evaluate --scenarios src/future_self_council/evaluation/scenarios.yaml
```

### Programmatic Usage

```python
import asyncio
from datetime import date

from future_self_council.app import create_app
from future_self_council.models import Task, TaskCategory, TaskPriority, UserConstraints

async def main():
    app = create_app()
    
    tasks = [
        Task(
            id="1",
            title="Team standup",
            category=TaskCategory.WORK,
            priority=TaskPriority.HIGH,
            estimated_duration_minutes=30,
        ),
        Task(
            id="2", 
            title="Gym session",
            category=TaskCategory.HEALTH,
            priority=TaskPriority.MEDIUM,
            estimated_duration_minutes=60,
        ),
    ]
    
    constraints = UserConstraints()
    
    result = await app.orchestrator.plan_schedule(
        tasks=tasks,
        constraints=constraints,
        planning_date=date.today(),
    )
    
    print(f"Schedule quality: {result.quality_score:.2f}")
    for block in result.schedule.blocks:
        task = result.schedule.tasks[block.task_id]
        print(f"{block.start_time:%H:%M} - {task.title}")

asyncio.run(main())
```

### Input Format

Tasks are provided as JSON:

```json
{
  "tasks": [
    {
      "id": "task-1",
      "title": "Morning workout",
      "category": "health",
      "priority": "high",
      "estimated_duration_minutes": 45,
      "is_flexible": true
    },
    {
      "id": "task-2",
      "title": "Project meeting",
      "category": "work",
      "priority": "high",
      "estimated_duration_minutes": 60,
      "deadline": "2025-01-15T14:00:00",
      "is_flexible": false
    }
  ],
  "constraints": {
    "wake_time": "07:00",
    "sleep_time": "23:00",
    "work_start": "09:00",
    "work_end": "17:00",
    "carbon_budget_kg": 5.0,
    "monetary_budget": 50.0
  }
}
```

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                         CLI / API                           │
├─────────────────────────────────────────────────────────────┤
│                    Orchestrator Agent                       │
│                   (Gemini 2.0 Flash)                        │
├──────────┬──────────┬──────────┬──────────┬────────────────┤
│ Present  │  Career  │  Health  │  Planet  │                │
│  Self    │  Future  │  Future  │  Budget  │    Tools       │
│  Agent   │  Agent   │  Agent   │  Agent   │                │
├──────────┴──────────┴──────────┴──────────┼────────────────┤
│              Session Manager              │  Scheduling    │
│              Memory Store                 │  Scoring       │
│                                           │  Carbon Est.   │
└───────────────────────────────────────────┴────────────────┘
```

### Planning Flow

1. **Task Ingestion**: User provides tasks with metadata
2. **Initial Schedule**: Orchestrator creates baseline schedule
3. **Council Deliberation**: Each agent evaluates and provides feedback
4. **Iterative Refinement**: Orchestrator adjusts based on weighted feedback
5. **Final Synthesis**: Best schedule selected and returned

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed technical documentation.

## Evaluation

The system includes an evaluation pipeline comparing against baseline strategies:

- **FIFO**: First-in-first-out scheduling
- **Priority-Based**: Highest priority tasks first
- **Random**: Random task ordering

Run evaluation:
```bash
future-self evaluate --output results.json
```

Metrics tracked:
- Schedule feasibility (no conflicts, within constraints)
- Multi-dimensional score (comfort, career, health, sustainability)
- Carbon footprint estimation
- Budget utilization

## Development

### Setup Development Environment

```bash
pip install -e ".[dev]"
```

### Running Tests

```bash
pytest
```

### Code Quality

```bash
ruff check src tests
ruff format src tests
mypy src
```

## Project Structure

```
future-self-council/
├── src/future_self_council/
│   ├── agents/           # Agent implementations
│   │   ├── base_agent.py
│   │   ├── present_self_agent.py
│   │   ├── career_future_agent.py
│   │   ├── health_future_agent.py
│   │   ├── planet_budget_future_agent.py
│   │   └── orchestrator_agent.py
│   ├── tools/            # ADK tools
│   │   ├── scheduling_tools.py
│   │   ├── score_tools.py
│   │   └── carbon_budget_tools.py
│   ├── memory/           # Session and memory management
│   │   ├── session_setup.py
│   │   └── memory_setup.py
│   ├── evaluation/       # Evaluation pipeline
│   │   ├── baseline_strategies.py
│   │   ├── scenarios.yaml
│   │   └── run_evaluation.py
│   ├── models.py         # Pydantic data models
│   ├── config.py         # Configuration management
│   ├── logging_config.py # Structured logging
│   ├── app.py           # Application factory
│   └── cli.py           # Command-line interface
├── tests/               # Test suite
├── examples/            # Sample input files
├── docs/               # Documentation
└── pyproject.toml      # Project configuration
```

## ADK Features Demonstrated

This project showcases several Google ADK capabilities:

| Feature | Implementation |
|---------|---------------|
| Multi-Agent Systems | Orchestrator coordinates 4 specialized sub-agents |
| Tools | Custom tools for scheduling, scoring, carbon estimation |
| Sessions | SessionManager tracks conversation context |
| Memory | MemoryStore persists user preferences and history |
| Observability | Structured logging with correlation IDs |
| LLM Integration | Gemini 2.0 Flash for orchestration reasoning |

## License

MIT License - see [LICENSE](LICENSE) for details.

## Acknowledgments

- Google AI for the Agent Development Kit and Gemini models
- Kaggle for hosting the Agents Intensive competition
- The open-source Python ecosystem
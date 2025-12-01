# Architecture Documentation

This document provides detailed technical documentation for the Future Self Council system architecture.

## System Overview

Future Self Council is a multi-agent planning system that coordinates four specialized "future self" perspectives to create balanced daily schedules. The system is built on Google's Agent Development Kit (ADK) with Gemini 2.0 Flash as the orchestration LLM.

```
┌────────────────────────────────────────────────────────────────────────────┐
│                              User Interface                                 │
│                         (CLI / Programmatic API)                           │
└─────────────────────────────────┬──────────────────────────────────────────┘
                                  │
                                  ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                           Application Layer                                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐   │
│  │   app.py     │  │    cli.py    │  │  config.py   │  │logging_config│   │
│  │ (App Factory)│  │ (Typer CLI)  │  │ (Settings)   │  │   (Logging)  │   │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘   │
└─────────────────────────────────┬──────────────────────────────────────────┘
                                  │
                                  ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                           Agent Layer                                       │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                      Orchestrator Agent                              │   │
│  │                     (Gemini 2.0 Flash)                               │   │
│  │  • Ingests tasks and constraints                                     │   │
│  │  • Builds initial schedule                                           │   │
│  │  • Coordinates sub-agent feedback                                    │   │
│  │  • Synthesizes final schedule                                        │   │
│  └───────────────────────────┬─────────────────────────────────────────┘   │
│                              │                                              │
│          ┌───────────────────┼───────────────────┐                         │
│          │                   │                   │                         │
│          ▼                   ▼                   ▼                         │
│  ┌───────────────┐  ┌───────────────┐  ┌───────────────┐  ┌─────────────┐ │
│  │ Present Self  │  │ Career Future │  │ Health Future │  │Planet Budget│ │
│  │    Agent      │  │    Agent      │  │    Agent      │  │   Agent     │ │
│  └───────────────┘  └───────────────┘  └───────────────┘  └─────────────┘ │
└─────────────────────────────────┬──────────────────────────────────────────┘
                                  │
                                  ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                           Tools Layer                                       │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────────────┐  │
│  │ Scheduling Tools │  │  Scoring Tools   │  │ Carbon & Budget Tools    │  │
│  │                  │  │                  │  │                          │  │
│  │ • build_schedule │  │ • calc_score     │  │ • estimate_carbon        │  │
│  │ • detect_conflict│  │ • composite_score│  │ • estimate_cost          │  │
│  │ • insert_breaks  │  │ • score_by_dim   │  │ • calc_transport_impact  │  │
│  │ • optimize_order │  │                  │  │                          │  │
│  └──────────────────┘  └──────────────────┘  └──────────────────────────┘  │
└─────────────────────────────────┬──────────────────────────────────────────┘
                                  │
                                  ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                           Memory Layer                                      │
│  ┌────────────────────────────┐  ┌─────────────────────────────────────┐   │
│  │     Session Manager        │  │         Memory Store                 │   │
│  │                            │  │                                      │   │
│  │ • Create/get sessions      │  │ • Store/retrieve memories            │   │
│  │ • Track session context    │  │ • File-based persistence             │   │
│  │ • Manage session lifecycle │  │ • User preference learning           │   │
│  └────────────────────────────┘  └─────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────┘
```

## Component Details

### Models (`models.py`)

The data layer uses Pydantic v2 for type-safe modeling with runtime validation.

#### Core Entities

```
Task
├── id: str (unique identifier)
├── title: str
├── category: TaskCategory (work, health, learning, errand, social, personal)
├── priority: TaskPriority (critical, high, medium, low)
├── estimated_duration_minutes: int
├── deadline: Optional[datetime]
├── location: Optional[str]
├── preferred_transport: Optional[TransportMode]
├── energy_level_required: EnergyLevel
├── is_flexible: bool
└── depends_on: List[str] (task IDs)

TimeBlock
├── task_id: str
├── start_time: datetime
├── end_time: datetime
├── transport_mode: TransportMode
├── travel_duration_minutes: int
└── notes: Optional[str]

Schedule
├── date: date
├── blocks: List[TimeBlock]
├── tasks: Dict[str, Task]
├── total_carbon_kg: float
└── total_cost: float
```

#### Supporting Types

```
UserConstraints
├── wake_time: time (default 07:00)
├── sleep_time: time (default 23:00)
├── work_start: time (default 09:00)
├── work_end: time (default 17:00)
├── break_duration_minutes: int (default 15)
├── max_continuous_work_minutes: int (default 90)
├── preferred_transport: TransportMode
├── carbon_budget_kg: float (default 5.0)
└── monetary_budget: float (default 50.0)

AgentFeedback
├── agent_name: str
├── schedule_id: str
├── approval_score: float (0.0 - 1.0)
├── concerns: List[str]
├── suggestions: List[str]
├── priority_adjustments: Dict[str, float]
└── timestamp: datetime
```

### Agents

#### Base Agent (`base_agent.py`)

Abstract base class defining the sub-agent interface:

```python
class BaseSubAgent(ABC):
    name: str
    description: str
    priority_weight: float
    
    @abstractmethod
    def evaluate_schedule(schedule: Schedule, constraints: UserConstraints) -> AgentFeedback
    
    @abstractmethod
    def get_priority_factors() -> Dict[TaskCategory, float]
```

#### Present Self Agent

Focuses on immediate feasibility and comfort.

Evaluation criteria:
- Break frequency and duration
- Energy level matching (demanding tasks during high-energy periods)
- Realistic time allocations
- Buffer time between commitments

Priority factors:
```
PERSONAL: 1.0
HEALTH: 0.8
WORK: 0.6
LEARNING: 0.4
ERRAND: 0.5
SOCIAL: 0.7
```

#### Career Future Agent

Champions professional growth.

Evaluation criteria:
- Learning activities included
- High-priority work tasks prioritized
- Skill development time protected
- Networking/social opportunities for career growth

Priority factors:
```
WORK: 1.0
LEARNING: 0.9
SOCIAL: 0.6
PERSONAL: 0.3
HEALTH: 0.4
ERRAND: 0.2
```

#### Health Future Agent

Prioritizes physical and mental wellness.

Evaluation criteria:
- Exercise scheduled
- Adequate sleep time protected
- Breaks between sedentary activities
- Meals/nutrition time allocated

Priority factors:
```
HEALTH: 1.0
PERSONAL: 0.7
SOCIAL: 0.5
WORK: 0.4
LEARNING: 0.3
ERRAND: 0.3
```

#### Planet Budget Future Agent

Ensures sustainability and financial responsibility.

Evaluation criteria:
- Transportation carbon footprint
- Budget utilization
- Eco-friendly alternatives suggested
- Consolidated errands to reduce trips

Priority factors:
```
ERRAND: 0.8 (to consolidate)
HEALTH: 0.7 (walking/biking)
PERSONAL: 0.5
WORK: 0.4
LEARNING: 0.4
SOCIAL: 0.4
```

#### Orchestrator Agent

The central coordination agent using Gemini 2.0 Flash.

```
OrchestratorAgent
├── model: genai.GenerativeModel
├── sub_agents: List[BaseSubAgent]
├── session_manager: SessionManager
├── memory_store: MemoryStore
├── max_iterations: int (default 3)
└── convergence_threshold: float (default 0.1)

Methods:
├── plan_schedule(tasks, constraints, date) -> PlanningResult
├── _build_initial_schedule(tasks, constraints, date) -> Schedule
├── _collect_feedback(schedule, constraints) -> List[AgentFeedback]
├── _apply_feedback(schedule, feedback) -> Schedule
└── _calculate_quality_score(schedule, feedback) -> float
```

### Tools

#### Scheduling Tools (`scheduling_tools.py`)

```python
def build_candidate_schedule(
    tasks: List[Task],
    constraints: UserConstraints,
    planning_date: date
) -> Schedule

def detect_conflicts(schedule: Schedule) -> List[ScheduleConflict]

def insert_breaks(
    schedule: Schedule,
    break_duration: int,
    max_continuous: int
) -> Schedule

def optimize_task_order(
    tasks: List[Task],
    constraints: UserConstraints
) -> List[Task]
```

#### Scoring Tools (`score_tools.py`)

```python
def calculate_schedule_score(
    schedule: Schedule,
    constraints: UserConstraints,
    dimension: ScoreDimension
) -> float

def calculate_composite_score(
    schedule: Schedule,
    constraints: UserConstraints,
    weights: Optional[Dict[ScoreDimension, float]] = None
) -> ScoreResult
```

Score dimensions:
- **Comfort**: Break frequency, energy matching, buffer time
- **Career**: Work/learning task allocation, priority handling
- **Health**: Exercise inclusion, sedentary breaks, meal time
- **Sustainability**: Carbon footprint, budget utilization
- **Feasibility**: No conflicts, all constraints met

#### Carbon & Budget Tools (`carbon_budget_tools.py`)

```python
def estimate_carbon_footprint(
    transport_mode: TransportMode,
    distance_km: float
) -> CarbonEstimate

def estimate_activity_cost(
    task: Task,
    location: Optional[str]
) -> float

def calculate_transport_impact(
    schedule: Schedule
) -> TransportImpact
```

Carbon factors (kg CO2 per km):
```
CAR: 0.21
PUBLIC_TRANSIT: 0.089
BIKE: 0.0
WALK: 0.0
ELECTRIC_VEHICLE: 0.053
RIDESHARE: 0.17
```

### Memory System

#### Session Manager (`session_setup.py`)

Manages planning session lifecycle:

```python
class SessionManager:
    sessions: Dict[str, SessionContext]
    
    def create_session(user_id: str, date: date) -> SessionContext
    def get_session(session_id: str) -> Optional[SessionContext]
    def update_session(session_id: str, **updates) -> SessionContext
    def close_session(session_id: str) -> None
```

Session context includes:
- User profile reference
- Current constraints
- Planning date
- Iteration history
- Feedback log

#### Memory Store (`memory_setup.py`)

Persistent storage for cross-session learning:

```python
class MemoryStore:
    storage_path: Path
    
    def store_memory(user_id: str, key: str, value: Any) -> None
    def retrieve_memory(user_id: str, key: str) -> Optional[Any]
    def list_memories(user_id: str) -> List[str]
    def delete_memory(user_id: str, key: str) -> None
```

Memory types:
- User preferences (wake time patterns, transport preferences)
- Historical schedules (successful patterns)
- Feedback patterns (agent weight adjustments)

### Evaluation Pipeline

#### Baseline Strategies (`baseline_strategies.py`)

Reference implementations for comparison:

```python
class FIFOPlanner:
    def plan(tasks: List[Task], constraints: UserConstraints) -> Schedule

class PriorityPlanner:
    def plan(tasks: List[Task], constraints: UserConstraints) -> Schedule

class RandomPlanner:
    def plan(tasks: List[Task], constraints: UserConstraints) -> Schedule
```

#### Evaluation Runner (`run_evaluation.py`)

```python
def run_evaluation(
    scenarios_path: Path,
    output_path: Optional[Path]
) -> EvaluationResults

def compare_strategies(
    tasks: List[Task],
    constraints: UserConstraints,
    strategies: List[BaseStrategy]
) -> ComparisonResult
```

## Data Flow

### Planning Request Flow

```
1. User submits tasks + constraints via CLI/API
                    │
                    ▼
2. App creates planning session
   └── SessionManager.create_session()
                    │
                    ▼
3. Orchestrator builds initial schedule
   └── scheduling_tools.build_candidate_schedule()
   └── scheduling_tools.optimize_task_order()
                    │
                    ▼
4. Feedback collection loop (max N iterations)
   ├── Each sub-agent evaluates schedule
   │   └── BaseSubAgent.evaluate_schedule()
   ├── Orchestrator synthesizes feedback
   │   └── LLM reasoning for synthesis
   └── Apply adjustments to schedule
       └── scheduling_tools.insert_breaks()
                    │
                    ▼
5. Score final schedule
   └── score_tools.calculate_composite_score()
   └── carbon_budget_tools.calculate_transport_impact()
                    │
                    ▼
6. Return PlanningResult
   └── Store to memory if successful
       └── MemoryStore.store_memory()
```

### Feedback Synthesis

The orchestrator uses Gemini to synthesize potentially conflicting feedback:

```
Input:
- Current schedule state
- Feedback from all 4 sub-agents
- Agent priority weights
- User constraints

Gemini Prompt:
"Given the current schedule and feedback from multiple perspectives,
determine which adjustments to apply. Prioritize changes that:
1. Resolve feasibility issues (conflicts, constraint violations)
2. Address high-weight agent concerns
3. Maintain overall balance across dimensions"

Output:
- List of schedule modifications
- Rationale for each change
```

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| GOOGLE_API_KEY | Gemini API key | Required |
| GOOGLE_CLOUD_PROJECT | GCP project ID | Required |
| LOG_LEVEL | Logging verbosity | INFO |
| MEMORY_STORE_PATH | Memory persistence location | ./data/memory |
| DEFAULT_MODEL | Gemini model version | gemini-2.0-flash |
| CARBON_BUDGET_KG | Default daily carbon budget | 5.0 |
| MONETARY_BUDGET | Default daily spending budget | 50.0 |

### Agent Weights

Default priority weights (configurable per user):

```python
AGENT_WEIGHTS = {
    "present_self": 0.25,
    "career_future": 0.25,
    "health_future": 0.25,
    "planet_budget": 0.25,
}
```

## Error Handling

### Retry Strategy

- Gemini API calls: Exponential backoff, max 3 retries
- File I/O: Immediate retry once, then fail
- Validation errors: Fail fast with detailed message

### Graceful Degradation

If sub-agents fail:
1. Log warning with details
2. Continue with remaining agents
3. Note partial evaluation in result

If orchestrator Gemini call fails:
1. Fall back to rule-based synthesis
2. Weight feedback by agent priority
3. Apply non-conflicting suggestions

## Testing Strategy

### Unit Tests

- Models: Validation, serialization
- Tools: Pure function behavior
- Agents: Feedback generation

### Integration Tests

- Full planning flow
- Session lifecycle
- Memory persistence

### Evaluation Tests

- Baseline comparison
- Scenario coverage
- Metric accuracy

## Performance Considerations

### Latency

- Initial schedule: <100ms (local computation)
- Sub-agent evaluation: <50ms each (rule-based)
- Orchestrator synthesis: 500-2000ms (Gemini API)
- Total planning: 1-5 seconds typical

### Optimization Opportunities

- Cache repeated Gemini calls with similar context
- Parallel sub-agent evaluation
- Batch memory store writes
- Incremental schedule updates vs full rebuild

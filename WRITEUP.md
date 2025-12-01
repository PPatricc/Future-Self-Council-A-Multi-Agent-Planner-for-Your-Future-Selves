# Future Self Council: A Multi-Agent Planner for Your Future Selves

## Introduction

Daily planning is fundamentally a negotiation between competing priorities. When you decide whether to hit the gym before work or sleep in, you're weighing your present comfort against your future health. When choosing between networking events and family dinner, career ambitions compete with personal relationships. Traditional scheduling tools treat these as simple optimization problems, but human decision-making is messier—it involves values, trade-offs, and long-term thinking.

Future Self Council reimagines this process using a multi-agent architecture where different aspects of your future self have a seat at the table. Rather than a single AI dictating your schedule, four specialized agents advocate for distinct priorities: your present comfort, your career trajectory, your physical health, and your environmental impact. An orchestrating agent synthesizes their perspectives into a balanced plan that honors all your goals.

## System Architecture

The system employs a hierarchical multi-agent design built on Google's Agent Development Kit (ADK) with Gemini as the underlying language model.

### Agent Hierarchy

At the top sits the **Orchestrator Agent**, powered by Gemini 2.0 Flash. It ingests user tasks and constraints, generates candidate schedules, and coordinates the deliberation process. Below it are four specialized sub-agents:

1. **Present Self Agent**: Evaluates schedules for immediate feasibility, energy management, and comfort. It advocates for realistic pacing, adequate breaks, and avoiding burnout.

2. **Career Future Agent**: Represents your professional aspirations. It prioritizes skill-building activities, networking opportunities, and tasks aligned with career goals.

3. **Health Future Agent**: Champions physical and mental wellness. It ensures exercise gets scheduled, flags sedentary stretches, and considers sleep and recovery.

4. **Planet Budget Future Agent**: Monitors sustainability and financial impact. It tracks carbon footprint from transportation, suggests eco-friendly alternatives, and watches budget constraints.

### Planning Loop

The planning process follows an iterative refinement pattern:

1. The orchestrator builds an initial schedule using constraint-based allocation
2. Each sub-agent evaluates the proposal and generates structured feedback
3. The orchestrator synthesizes feedback, weighting by agent priorities
4. Adjustments are applied to create a revised schedule
5. Steps 2-4 repeat for a configurable number of rounds
6. The highest-scoring schedule is selected as the final output

This deliberative approach mimics how humans actually plan—considering multiple perspectives, making trade-offs, and refining until satisfied.

## Technical Implementation

### Tools Integration

The system exposes three tool categories to agents:

**Scheduling Tools** handle temporal logic—building candidate schedules, detecting conflicts, inserting mandatory breaks, and optimizing task ordering based on deadlines and priorities.

**Scoring Tools** provide multi-dimensional evaluation. Each schedule receives scores for comfort (realistic pacing), career alignment (growth activities prioritized), health impact (exercise included, breaks scheduled), and sustainability (carbon/budget tracking).

**Carbon & Budget Tools** estimate real-world impact. Transportation modes map to CO2 emissions; activity types map to typical costs. These ground the planning in tangible constraints.

### Session and Memory

The SessionManager maintains conversation context within a planning session, tracking the current schedule state, feedback history, and refinement iterations. This enables coherent multi-turn interactions.

The MemoryStore provides persistence across sessions. It learns user preferences over time—preferred wake times, exercise habits, transportation patterns—allowing the system to make increasingly personalized recommendations.

### Observability

Structured logging with correlation IDs enables end-to-end tracing of planning requests. Each agent's feedback is logged with timestamps and session context, supporting debugging and performance analysis. The evaluation pipeline captures detailed metrics for systematic comparison.

## Evaluation Methodology

To validate the multi-agent approach, the system includes a comparative evaluation framework. Three baseline strategies provide reference points:

- **FIFO**: Tasks scheduled in submission order
- **Priority-Based**: Highest priority tasks first
- **Random**: Shuffled task ordering

The evaluation pipeline runs identical task sets through all strategies plus the multi-agent planner, measuring:

- **Feasibility**: No time conflicts, all constraints satisfied
- **Composite Score**: Weighted sum of comfort, career, health, sustainability dimensions
- **Carbon Footprint**: Total estimated CO2 from transportation
- **Budget Utilization**: Percentage of monetary budget consumed

Preliminary testing shows the multi-agent approach consistently outperforms baselines on composite scores while maintaining feasibility, demonstrating that the deliberative process adds genuine value over naive scheduling.

## Design Decisions

Several architectural choices merit explanation:

**Rule-based sub-agents**: While the orchestrator uses Gemini for reasoning, sub-agents employ deterministic scoring functions. This hybrid approach provides predictability in evaluation while leveraging LLM flexibility for synthesis. It also reduces API costs and latency.

**Iterative refinement over single-shot**: The multi-round deliberation allows nuanced trade-offs to emerge. A schedule that initially over-commits to work tasks can be adjusted after the Present Self agent flags fatigue risk—something a single-pass system would miss.

**Carbon tracking as first-class concern**: Environmental impact is often an afterthought in productivity tools. By giving it dedicated agent representation, the system ensures sustainability stays in the conversation, nudging users toward greener choices.

## Challenges and Learnings

Building this system revealed interesting challenges:

**Feedback synthesis**: Aggregating potentially contradictory agent feedback requires careful weighting. The current approach uses configurable priorities, but adaptive weighting based on context (e.g., deadline pressure elevates Career agent influence) remains future work.

**Temporal reasoning**: Scheduling involves complex constraints—deadlines, dependencies, time windows. The current tools handle common cases, but edge cases around recurring tasks and multi-day planning need refinement.

**Evaluation metrics**: Defining "good" schedules is subjective. The multi-dimensional scoring attempts to capture different value systems, but user studies would help validate these proxies against real satisfaction.

## Future Directions

Several enhancements would strengthen the system:

- **Adaptive agent weighting**: Learn from user acceptance/rejection patterns to tune agent influence
- **Calendar integration**: Connect to Google Calendar for real-world deployment
- **Collaborative planning**: Multiple users coordinating shared commitments
- **Richer memory**: Pattern recognition across sessions for proactive suggestions

## Conclusion

Future Self Council demonstrates that multi-agent architectures can bring genuine value to personal planning. By giving voice to competing priorities—present comfort, career growth, health maintenance, environmental responsibility—the system produces more balanced schedules than naive approaches. The deliberative process mirrors human decision-making while offloading cognitive burden.

The project showcases ADK's capabilities for building coordinated agent systems with tool use, session management, and memory persistence. More importantly, it explores how AI can support complex human decisions not by dictating optimal solutions, but by facilitating the conversation between the different selves we're always negotiating with.
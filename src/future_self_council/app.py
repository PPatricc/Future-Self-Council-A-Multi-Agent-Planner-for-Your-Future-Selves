from __future__ import annotations

import asyncio
from typing import Optional

from future_self_council.agents.orchestrator_agent import OrchestratorAgent
from future_self_council.memory.session_setup import get_session_manager, ADKSessionAdapter
from future_self_council.memory.memory_setup import get_memory_store
from future_self_council.models import PlanningRequest, PlanningResult, UserProfile
from future_self_council.config import get_settings
from future_self_council.logging_config import (
    setup_logging,
    get_logger,
    get_metrics_collector,
    set_context,
)

logger = get_logger("app")


class FutureSelfCouncilApp:
    """
    Main application class for the Future Self Council multi-agent planner.
    
    This class provides the primary interface for:
    - Creating planning sessions
    - Executing planning requests
    - Managing user profiles and history
    - Accessing metrics and observability data
    
    For local development:
        app = FutureSelfCouncilApp()
        result = await app.plan(request)
    
    For Vertex AI Agent Engine deployment:
        See docs/ARCHITECTURE.md for deployment configuration.
    """
    
    def __init__(
        self,
        use_llm: bool = True,
        session_adapter: Optional[ADKSessionAdapter] = None
    ):
        self._settings = get_settings()
        self._orchestrator = OrchestratorAgent(use_llm=use_llm)
        self._session_manager = get_session_manager()
        self._session_adapter = session_adapter or ADKSessionAdapter()
        self._memory_store = get_memory_store()
        self._metrics = get_metrics_collector()
        
        setup_logging()
        
        logger.info("Future Self Council App initialized")
    
    async def plan(
        self,
        request: PlanningRequest,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> PlanningResult:
        """
        Execute a planning request through the Future Self Council.
        
        Args:
            request: The planning request containing tasks and constraints
            session_id: Optional existing session ID for continuity
            user_id: Optional user ID for personalization
        
        Returns:
            PlanningResult with the optimized schedule and metrics
        """
        if not session_id:
            session = self._session_manager.create_session(user_id)
            session_id = session.session_id
        else:
            session = self._session_manager.get_session(session_id)
            if not session:
                session = self._session_manager.create_session(user_id)
                session_id = session.session_id
        
        set_context(session_id=session_id)
        
        logger.info(f"Starting planning request in session {session_id}")
        
        if user_id:
            recommendations = self._memory_store.get_recommendations_from_history(user_id)
            if recommendations:
                logger.info(f"User history recommendations: {recommendations}")
        
        result = await self._orchestrator.plan(request)
        
        self._session_manager.update_session(
            session_id,
            planning_result=result
        )
        
        if user_id:
            self._memory_store.record_planning_result(user_id, result)
        
        return result
    
    def plan_sync(
        self,
        request: PlanningRequest,
        session_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> PlanningResult:
        """Synchronous wrapper for plan()."""
        return asyncio.run(self.plan(request, session_id, user_id))
    
    def create_session(self, user_id: Optional[str] = None) -> dict:
        """Create a new planning session."""
        return self._session_adapter.create_session(user_id)
    
    def get_session_stats(self, session_id: str) -> dict:
        """Get statistics for a session."""
        return self._session_manager.get_session_stats(session_id)
    
    def save_user_profile(self, profile: UserProfile) -> bool:
        """Save or update a user profile."""
        return self._memory_store.save_user_profile(profile)
    
    def get_user_profile(self, user_id: str) -> Optional[UserProfile]:
        """Retrieve a user profile."""
        return self._memory_store.get_user_profile(user_id)
    
    def get_user_history(self, user_id: str, limit: int = 10) -> list[dict]:
        """Get planning history for a user."""
        return self._memory_store.get_user_history(user_id, limit)
    
    def get_metrics(self) -> dict:
        """Get current metrics summary."""
        return self._metrics.get_summary()
    
    def get_detailed_metrics(self) -> list[dict]:
        """Get all recorded metrics."""
        return self._metrics.get_metrics()


def create_app(
    use_llm: bool = True,
    use_vertex_sessions: bool = False
) -> FutureSelfCouncilApp:
    """
    Factory function to create a Future Self Council application instance.
    
    Args:
        use_llm: Whether to use LLM for mediation (set False for testing)
        use_vertex_sessions: Whether to use Vertex-managed sessions
    
    Returns:
        Configured FutureSelfCouncilApp instance
    """
    session_adapter = ADKSessionAdapter(use_vertex=use_vertex_sessions)
    return FutureSelfCouncilApp(
        use_llm=use_llm,
        session_adapter=session_adapter
    )


"""
Vertex AI Agent Engine Deployment Notes
=======================================

To deploy this application to Vertex AI Agent Engine:

1. Package the application:
   ```bash
   pip install build
   python -m build
   ```

2. Create an Agent Engine configuration:
   ```python
   from google.cloud import aiplatform
   from google.cloud.aiplatform import Agent
   
   agent = Agent.create(
       display_name="future-self-council",
       project="your-project-id",
       location="us-central1",
       python_package_spec={
           "package_uris": ["gs://your-bucket/future_self_council-1.0.0.tar.gz"],
           "python_module": "future_self_council.app",
           "args": []
       },
       environment_variables={
           "GOOGLE_API_KEY": "your-gemini-api-key",
           "ENABLE_MEMORY_BANK": "true",
           "LOG_LEVEL": "INFO"
       }
   )
   ```

3. Configure sessions and memory:
   - Enable Memory Bank in the Agent Engine console
   - Set ENABLE_MEMORY_BANK=true
   - Configure MEMORY_BANK_COLLECTION for your namespace

4. Deploy and test:
   ```python
   endpoint = agent.deploy(
       machine_type="n1-standard-4",
       min_replica_count=1,
       max_replica_count=3
   )
   ```

See docs/ARCHITECTURE.md for detailed deployment instructions.
"""

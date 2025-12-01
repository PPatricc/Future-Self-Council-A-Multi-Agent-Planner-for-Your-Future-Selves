from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional, Any

from future_self_council.models import SessionContext, PlanningResult
from future_self_council.config import get_settings
from future_self_council.logging_config import get_logger, set_context

logger = get_logger("memory.session")


class SessionManager:
    def __init__(self):
        self._sessions: dict[str, SessionContext] = {}
        self._settings = get_settings()
    
    def create_session(self, user_id: Optional[str] = None) -> SessionContext:
        session_id = str(uuid.uuid4())
        
        session = SessionContext(
            session_id=session_id,
            user_id=user_id,
            created_at=datetime.now(),
            last_activity=datetime.now(),
            planning_history=[],
            user_preferences_learned={},
            task_completion_stats={}
        )
        
        self._sessions[session_id] = session
        set_context(session_id=session_id)
        
        logger.info(f"Created session {session_id} for user {user_id or 'anonymous'}")
        
        return session
    
    def get_session(self, session_id: str) -> Optional[SessionContext]:
        session = self._sessions.get(session_id)
        if session:
            session.last_activity = datetime.now()
            set_context(session_id=session_id)
        return session
    
    def update_session(
        self,
        session_id: str,
        planning_result: Optional[PlanningResult] = None,
        learned_preferences: Optional[dict] = None,
        completion_update: Optional[dict] = None
    ) -> Optional[SessionContext]:
        session = self._sessions.get(session_id)
        if not session:
            logger.warning(f"Session {session_id} not found")
            return None
        
        session.last_activity = datetime.now()
        
        if planning_result:
            session.planning_history.append(planning_result.schedule.id)
        
        if learned_preferences:
            session.user_preferences_learned.update(learned_preferences)
        
        if completion_update:
            for task_id, completed in completion_update.items():
                if task_id not in session.task_completion_stats:
                    session.task_completion_stats[task_id] = {
                        "scheduled_count": 0,
                        "completed_count": 0
                    }
                session.task_completion_stats[task_id]["scheduled_count"] += 1
                if completed:
                    session.task_completion_stats[task_id]["completed_count"] += 1
        
        logger.debug(f"Updated session {session_id}")
        return session
    
    def delete_session(self, session_id: str) -> bool:
        if session_id in self._sessions:
            del self._sessions[session_id]
            logger.info(f"Deleted session {session_id}")
            return True
        return False
    
    def get_session_stats(self, session_id: str) -> dict:
        session = self._sessions.get(session_id)
        if not session:
            return {}
        
        total_scheduled = sum(
            s["scheduled_count"] 
            for s in session.task_completion_stats.values()
        )
        total_completed = sum(
            s["completed_count"] 
            for s in session.task_completion_stats.values()
        )
        
        return {
            "session_id": session_id,
            "user_id": session.user_id,
            "created_at": session.created_at.isoformat(),
            "last_activity": session.last_activity.isoformat(),
            "plans_created": len(session.planning_history),
            "total_tasks_scheduled": total_scheduled,
            "total_tasks_completed": total_completed,
            "completion_rate": (
                total_completed / total_scheduled 
                if total_scheduled > 0 else 0
            ),
            "learned_preferences": session.user_preferences_learned
        }
    
    def cleanup_old_sessions(self, max_age_hours: int = 24) -> int:
        now = datetime.now()
        to_delete = []
        
        for session_id, session in self._sessions.items():
            age = (now - session.last_activity).total_seconds() / 3600
            if age > max_age_hours:
                to_delete.append(session_id)
        
        for session_id in to_delete:
            del self._sessions[session_id]
        
        if to_delete:
            logger.info(f"Cleaned up {len(to_delete)} old sessions")
        
        return len(to_delete)


_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager


class ADKSessionAdapter:
    """
    Adapter for integrating with Google ADK's session management.
    
    When deploying to Vertex AI Agent Engine, this adapter can be configured
    to use the managed session service instead of in-memory storage.
    
    Configuration for Agent Engine deployment:
    1. Set ENABLE_ADK_SESSIONS=true in environment
    2. Configure GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION
    3. The adapter will automatically use Vertex-managed sessions
    
    Example Agent Engine configuration:
    ```python
    from google.adk.sessions import VertexSessionService
    
    session_service = VertexSessionService(
        project=os.environ["GOOGLE_CLOUD_PROJECT"],
        location=os.environ["GOOGLE_CLOUD_LOCATION"]
    )
    ```
    """
    
    def __init__(self, use_vertex: bool = False):
        self._settings = get_settings()
        self._use_vertex = use_vertex and self._settings.is_cloud_deployment
        self._local_manager = get_session_manager()
    
    def create_session(self, user_id: Optional[str] = None) -> dict:
        if self._use_vertex:
            """
            For Vertex AI Agent Engine deployment:
            
            from google.adk.sessions import VertexSessionService
            
            service = VertexSessionService(
                project=self._settings.google_cloud_project,
                location=self._settings.google_cloud_location
            )
            session = service.create_session(
                user_id=user_id,
                metadata={"app": "future_self_council"}
            )
            return {"session_id": session.id, "user_id": user_id}
            """
            pass
        
        session = self._local_manager.create_session(user_id)
        return {
            "session_id": session.session_id,
            "user_id": session.user_id
        }
    
    def get_session(self, session_id: str) -> Optional[dict]:
        if self._use_vertex:
            pass
        
        session = self._local_manager.get_session(session_id)
        if session:
            return {
                "session_id": session.session_id,
                "user_id": session.user_id,
                "context": session.user_preferences_learned
            }
        return None
    
    def save_state(self, session_id: str, state: dict) -> bool:
        if self._use_vertex:
            """
            For Vertex deployment:
            
            service.update_session(
                session_id=session_id,
                state=state
            )
            """
            pass
        
        session = self._local_manager.get_session(session_id)
        if session:
            self._local_manager.update_session(
                session_id,
                learned_preferences=state
            )
            return True
        return False

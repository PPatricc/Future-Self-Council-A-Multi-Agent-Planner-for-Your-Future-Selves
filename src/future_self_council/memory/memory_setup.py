from __future__ import annotations

from datetime import datetime
from typing import Optional, Any
import json

from future_self_council.models import UserProfile, Schedule, PlanningResult
from future_self_council.config import get_settings
from future_self_council.logging_config import get_logger

logger = get_logger("memory.store")


class MemoryStore:
    """
    Long-term memory store for user preferences and historical data.
    
    This implementation uses in-memory storage for local development.
    When deployed to Vertex AI Agent Engine with Memory Bank enabled,
    the store can be configured to use persistent storage.
    
    Memory Bank Integration (for Agent Engine deployment):
    
    1. Enable Memory Bank in your Agent Engine configuration
    2. Set ENABLE_MEMORY_BANK=true in environment
    3. Configure the collection name via MEMORY_BANK_COLLECTION
    
    The Memory Bank provides:
    - Persistent storage across sessions
    - Vector search for relevant memories
    - Automatic memory summarization
    - Cross-session context retrieval
    """
    
    def __init__(self):
        self._settings = get_settings()
        self._user_profiles: dict[str, UserProfile] = {}
        self._schedule_history: dict[str, list[dict]] = {}
        self._learned_patterns: dict[str, dict] = {}
        self._use_memory_bank = self._settings.enable_memory_bank
    
    def save_user_profile(self, profile: UserProfile) -> bool:
        if self._use_memory_bank:
            return self._save_to_memory_bank("user_profiles", profile.user_id, profile.model_dump())
        
        self._user_profiles[profile.user_id] = profile
        logger.debug(f"Saved user profile: {profile.user_id}")
        return True
    
    def get_user_profile(self, user_id: str) -> Optional[UserProfile]:
        if self._use_memory_bank:
            data = self._get_from_memory_bank("user_profiles", user_id)
            if data:
                return UserProfile(**data)
            return None
        
        return self._user_profiles.get(user_id)
    
    def record_planning_result(
        self,
        user_id: str,
        result: PlanningResult
    ) -> bool:
        record = {
            "timestamp": datetime.now().isoformat(),
            "schedule_id": result.schedule.id,
            "final_score": result.final_score,
            "iterations_used": result.iterations_used,
            "agent_consensus": result.agent_consensus,
            "carbon_footprint_kg": result.carbon_estimate.total_kg_co2,
            "task_count": len(result.schedule.time_blocks),
            "unscheduled_count": len(result.schedule.unscheduled_tasks)
        }
        
        if self._use_memory_bank:
            return self._append_to_memory_bank(
                "schedule_history",
                user_id,
                record
            )
        
        if user_id not in self._schedule_history:
            self._schedule_history[user_id] = []
        self._schedule_history[user_id].append(record)
        
        self._update_patterns(user_id, result)
        
        logger.debug(f"Recorded planning result for user {user_id}")
        return True
    
    def get_user_history(
        self,
        user_id: str,
        limit: int = 10
    ) -> list[dict]:
        if self._use_memory_bank:
            history = self._get_from_memory_bank("schedule_history", user_id)
            if history:
                return history[-limit:]
            return []
        
        history = self._schedule_history.get(user_id, [])
        return history[-limit:]
    
    def get_learned_patterns(self, user_id: str) -> dict:
        if self._use_memory_bank:
            patterns = self._get_from_memory_bank("learned_patterns", user_id)
            return patterns or {}
        
        return self._learned_patterns.get(user_id, {})
    
    def _update_patterns(self, user_id: str, result: PlanningResult) -> None:
        if user_id not in self._learned_patterns:
            self._learned_patterns[user_id] = {
                "avg_score": 0,
                "total_plans": 0,
                "preferred_work_hours": {},
                "common_issues": [],
                "agent_satisfaction_trends": {
                    "Present Self": [],
                    "Career Future Self": [],
                    "Health Future Self": [],
                    "Planet & Budget Future Self": []
                }
            }
        
        patterns = self._learned_patterns[user_id]
        
        n = patterns["total_plans"]
        patterns["avg_score"] = (
            (patterns["avg_score"] * n + result.final_score) / (n + 1)
        )
        patterns["total_plans"] = n + 1
        
        for agent_name, satisfaction in result.agent_consensus.items():
            if agent_name in patterns["agent_satisfaction_trends"]:
                trend = patterns["agent_satisfaction_trends"][agent_name]
                trend.append(satisfaction)
                if len(trend) > 20:
                    patterns["agent_satisfaction_trends"][agent_name] = trend[-20:]
        
        for block in result.schedule.time_blocks:
            if block.is_break:
                continue
            hour = block.start_time.hour
            category = block.category.value
            key = f"{hour}:{category}"
            patterns["preferred_work_hours"][key] = (
                patterns["preferred_work_hours"].get(key, 0) + 1
            )
    
    def get_recommendations_from_history(self, user_id: str) -> list[str]:
        patterns = self.get_learned_patterns(user_id)
        if not patterns or patterns.get("total_plans", 0) < 3:
            return []
        
        recommendations = []
        
        trends = patterns.get("agent_satisfaction_trends", {})
        for agent_name, scores in trends.items():
            if len(scores) >= 3:
                avg = sum(scores[-5:]) / len(scores[-5:])
                if avg < 60:
                    recommendations.append(
                        f"Consider addressing {agent_name}'s concerns - "
                        f"recent average satisfaction is {avg:.0f}/100"
                    )
        
        hour_prefs = patterns.get("preferred_work_hours", {})
        if hour_prefs:
            top_slots = sorted(
                hour_prefs.items(),
                key=lambda x: x[1],
                reverse=True
            )[:3]
            slots_desc = ", ".join(
                f"{slot.split(':')[0]}:00 ({slot.split(':')[1]})"
                for slot, _ in top_slots
            )
            recommendations.append(
                f"Your most productive slots historically: {slots_desc}"
            )
        
        return recommendations
    
    def _save_to_memory_bank(
        self,
        collection: str,
        key: str,
        data: dict
    ) -> bool:
        """
        Placeholder for Memory Bank integration.
        
        When deployed with Memory Bank enabled:
        
        ```python
        from google.adk.memory import MemoryBankClient
        
        client = MemoryBankClient(
            project=settings.google_cloud_project,
            location=settings.google_cloud_location,
            collection=settings.memory_bank_collection
        )
        
        client.upsert(
            namespace=collection,
            key=key,
            content=json.dumps(data),
            metadata={"updated_at": datetime.now().isoformat()}
        )
        ```
        """
        logger.debug(f"Memory Bank save: {collection}/{key}")
        return False
    
    def _get_from_memory_bank(
        self,
        collection: str,
        key: str
    ) -> Optional[dict]:
        """
        Placeholder for Memory Bank retrieval.
        
        When deployed with Memory Bank enabled:
        
        ```python
        result = client.get(
            namespace=collection,
            key=key
        )
        if result:
            return json.loads(result.content)
        ```
        """
        logger.debug(f"Memory Bank get: {collection}/{key}")
        return None
    
    def _append_to_memory_bank(
        self,
        collection: str,
        key: str,
        record: dict
    ) -> bool:
        """
        Placeholder for appending to Memory Bank list.
        
        For Agent Engine deployment, consider using a time-series
        approach or maintaining a summary document that gets updated.
        """
        logger.debug(f"Memory Bank append: {collection}/{key}")
        return False


_memory_store: Optional[MemoryStore] = None


def get_memory_store() -> MemoryStore:
    global _memory_store
    if _memory_store is None:
        _memory_store = MemoryStore()
    return _memory_store


def search_relevant_memories(
    user_id: str,
    query: str,
    limit: int = 5
) -> list[dict]:
    """
    Search for relevant memories using semantic search.
    
    This is a placeholder for Memory Bank's vector search capability.
    
    When deployed with Memory Bank:
    
    ```python
    from google.adk.memory import MemoryBankClient
    
    client = MemoryBankClient(...)
    
    results = client.search(
        namespace="user_memories",
        query=query,
        user_id=user_id,
        limit=limit
    )
    
    return [
        {
            "content": r.content,
            "relevance": r.score,
            "timestamp": r.metadata.get("timestamp")
        }
        for r in results
    ]
    ```
    """
    logger.debug(f"Memory search for user {user_id}: {query}")
    return []

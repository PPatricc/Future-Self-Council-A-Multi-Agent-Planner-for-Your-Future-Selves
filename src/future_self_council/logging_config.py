from __future__ import annotations

import logging
import sys
import json
from datetime import datetime
from typing import Any, Optional
from contextvars import ContextVar

from future_self_council.config import get_settings

session_context: ContextVar[dict] = ContextVar("session_context", default={})


class StructuredFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ctx = session_context.get()
        
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "session_id": ctx.get("session_id", "unknown"),
            "agent_name": ctx.get("agent_name", ""),
            "tool_name": ctx.get("tool_name", ""),
        }
        
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        
        if hasattr(record, "extra_data"):
            log_entry["data"] = record.extra_data
        
        return json.dumps(log_entry)


class ConsoleFormatter(logging.Formatter):
    COLORS = {
        "DEBUG": "\033[36m",
        "INFO": "\033[32m",
        "WARNING": "\033[33m",
        "ERROR": "\033[31m",
        "CRITICAL": "\033[35m",
        "RESET": "\033[0m"
    }
    
    def format(self, record: logging.LogRecord) -> str:
        ctx = session_context.get()
        color = self.COLORS.get(record.levelname, self.COLORS["RESET"])
        reset = self.COLORS["RESET"]
        
        agent = ctx.get("agent_name", "")
        agent_prefix = f"[{agent}] " if agent else ""
        
        tool = ctx.get("tool_name", "")
        tool_prefix = f"(tool:{tool}) " if tool else ""
        
        return (
            f"{color}{record.levelname:8}{reset} | "
            f"{agent_prefix}{tool_prefix}{record.getMessage()}"
        )


def setup_logging(
    log_level: Optional[str] = None,
    log_format: Optional[str] = None
) -> logging.Logger:
    settings = get_settings()
    level = log_level or settings.log_level
    fmt = log_format or settings.log_format
    
    root_logger = logging.getLogger("future_self_council")
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    
    root_logger.handlers.clear()
    
    console_handler = logging.StreamHandler(sys.stdout)
    
    if fmt == "json":
        console_handler.setFormatter(StructuredFormatter())
    else:
        console_handler.setFormatter(ConsoleFormatter())
    
    root_logger.addHandler(console_handler)
    
    return root_logger


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"future_self_council.{name}")


def set_context(
    session_id: Optional[str] = None,
    agent_name: Optional[str] = None,
    tool_name: Optional[str] = None
) -> None:
    ctx = session_context.get().copy()
    if session_id is not None:
        ctx["session_id"] = session_id
    if agent_name is not None:
        ctx["agent_name"] = agent_name
    if tool_name is not None:
        ctx["tool_name"] = tool_name
    session_context.set(ctx)


def clear_context() -> None:
    session_context.set({})


class LogContext:
    def __init__(
        self,
        session_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        tool_name: Optional[str] = None
    ):
        self.session_id = session_id
        self.agent_name = agent_name
        self.tool_name = tool_name
        self._previous_ctx: dict = {}
    
    def __enter__(self) -> "LogContext":
        self._previous_ctx = session_context.get().copy()
        set_context(
            session_id=self.session_id,
            agent_name=self.agent_name,
            tool_name=self.tool_name
        )
        return self
    
    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        session_context.set(self._previous_ctx)


class MetricsCollector:
    def __init__(self):
        self._metrics: list[dict] = []
        self._logger = get_logger("metrics")
    
    def record(
        self,
        metric_name: str,
        value: float | int | str,
        metadata: Optional[dict] = None
    ) -> None:
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "metric": metric_name,
            "value": value,
            "metadata": metadata or {}
        }
        self._metrics.append(entry)
        self._logger.debug(f"Metric recorded: {metric_name}={value}")
    
    def record_iteration(self, iteration: int, scores: dict) -> None:
        self.record("negotiation_iteration", iteration, {"scores": scores})
    
    def record_tool_call(self, tool_name: str, duration_ms: float) -> None:
        self.record("tool_call", duration_ms, {"tool": tool_name})
    
    def record_schedule_quality(self, schedule_id: str, composite_score: float) -> None:
        self.record("schedule_quality", composite_score, {"schedule_id": schedule_id})
    
    def get_metrics(self) -> list[dict]:
        return self._metrics.copy()
    
    def get_summary(self) -> dict:
        if not self._metrics:
            return {}
        
        iterations = [m["value"] for m in self._metrics if m["metric"] == "negotiation_iteration"]
        tool_calls = [m for m in self._metrics if m["metric"] == "tool_call"]
        qualities = [m["value"] for m in self._metrics if m["metric"] == "schedule_quality"]
        
        return {
            "total_iterations": len(iterations),
            "total_tool_calls": len(tool_calls),
            "avg_tool_duration_ms": (
                sum(t["value"] for t in tool_calls) / len(tool_calls) 
                if tool_calls else 0
            ),
            "final_quality_score": qualities[-1] if qualities else None
        }
    
    def clear(self) -> None:
        self._metrics.clear()


_metrics_collector: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector

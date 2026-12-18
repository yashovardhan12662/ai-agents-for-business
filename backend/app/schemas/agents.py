from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class WorkflowTriggerIn(BaseModel):
    disaster_id: Optional[str] = None
    trigger_reason: str = Field(default="Scheduled flood monitoring & response coordination")
    simulate_road_blockage: bool = False
    idempotency_key: Optional[str] = None


class WorkflowResumeIn(BaseModel):
    approval_id: str
    approved: bool
    decision_notes: str = Field(default="", max_length=1000)


class AgentSummaryStructured(BaseModel):
    """Structured Pydantic output returned by Gemini / LLM providers inside agents."""

    agent_name: str
    summary: str
    risk_or_priority: str
    key_findings: List[str] = Field(default_factory=list)
    recommended_next_steps: List[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=0.8)


class DashboardSummaryOut(BaseModel):
    active_disasters: int
    critical_alerts: int
    total_affected_population: int
    active_relief_camps: int
    available_resources_units: int
    critical_supply_shortages: int
    available_suppliers: int
    active_delivery_vehicles: int
    completed_deliveries: int
    delayed_deliveries: int
    active_ai_agents: int
    pending_approvals: int
    simulation_mode: bool = True
    generated_at: datetime


class MCPToolInvokeIn(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)

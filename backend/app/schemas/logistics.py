from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AllocationPlanOut(BaseModel):
    disaster_id: str
    optimization_status: str
    solver_name: str
    objective_value: float
    allocation_plan: List[Dict[str, Any]]
    quantities_per_camp: Dict[str, Dict[str, int]]
    warehouse_assignments: Dict[str, List[Dict[str, Any]]]
    unmet_demand: Dict[str, Dict[str, int]]
    explanation: str


class VehicleAssignmentOut(BaseModel):
    optimization_status: str
    solver_name: str
    vehicle_assignments: List[Dict[str, Any]]
    assigned_deliveries: int
    vehicle_capacity_utilization: Dict[str, float]
    estimated_delivery_times: Dict[str, float]
    total_distance_km: float


class ScenarioSimulationOut(BaseModel):
    disaster_id: str
    scenario_name: str
    scenario_results: Dict[str, Any]
    resource_shortages: List[Dict[str, Any]]
    delivery_performance: Dict[str, Any]
    comparison_metrics: Dict[str, Any]


class SafeRouteOut(BaseModel):
    route_id: str
    origin: Dict[str, Any]
    destination: Dict[str, Any]
    route_geometry: Dict[str, Any]
    distance_km: float
    estimated_duration: float
    known_hazards: List[Dict[str, Any]]
    road_closures: List[Dict[str, Any]]
    data_freshness: datetime
    route_confidence: float
    verification_required: bool = True
    safety_disclaimer: str
    is_simulated: bool


class RecalculateRouteOut(BaseModel):
    vehicle_id: str
    alternative_routes: List[SafeRouteOut]
    updated_eta: datetime
    route_change_reason: str
    verification_required: bool = True


class VehicleLocationOut(BaseModel):
    vehicle_id: str
    callsign: str
    registration_number: str
    vehicle_type: str
    coordinates: Dict[str, float]
    current_status: str
    speed: float
    capacity_kg: float
    is_simulated: bool
    last_updated: datetime


class ReliefOrderCreateOut(BaseModel):
    order_id: str
    order_number: str
    total_cost: float
    order_status: str
    approval_required: bool
    items_count: int


class ApprovalOut(BaseModel):
    approval_id: str
    entity_type: str
    entity_id: str
    order_id: Optional[str] = None
    workflow_thread_id: Optional[str] = None
    action_type: str
    requested_by: str
    justification: str
    approval_status: str
    reviewed_by: Optional[str] = None
    decision_notes: str = ""
    requested_at: datetime
    reviewed_at: Optional[datetime] = None


class ApprovalDecisionIn(BaseModel):
    approved: bool
    decision_notes: str = Field(default="", max_length=1000)


class ExecuteOrderOut(BaseModel):
    order_id: str
    approval_id: str
    execution_status: str
    reservation_status: str
    dispatch_status: str
    delivery_id: Optional[str] = None


class DeliveryTrackOut(BaseModel):
    delivery_id: str
    tracking_code: str
    order_id: str
    vehicle_id: Optional[str] = None
    delivery_status: str
    vehicle_location: Optional[Dict[str, float]] = None
    estimated_arrival: Optional[datetime] = None
    delay_information: Dict[str, Any]
    is_simulated: bool


class DeliveryIncidentOut(BaseModel):
    incident_id: str
    delivery_id: str
    incident_type: str
    incident_status: str
    recommended_action: str
    replanning_triggered: bool = True


class DeliveryConfirmOut(BaseModel):
    delivery_id: str
    delivery_confirmation: str
    delivered_quantity: int
    remaining_quantity: int
    recipient_id: str
    evidence_reference: str

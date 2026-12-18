from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ResourceDemandItem(BaseModel):
    resource_name: str
    product_id: str
    category: str
    required_quantity: int = Field(ge=0)
    available_in_region: int = Field(ge=0)
    shortage_quantity: int = Field(ge=0)
    unit: str
    priority: str
    calculation_method: str


class DemandCalculationOut(BaseModel):
    camp_id: str
    camp_name: str
    affected_population: int
    emergency_duration_days: int
    items: List[ResourceDemandItem]
    assumptions: List[str]
    limitations: List[str]
    data_freshness: datetime


class ForecastDemandOut(BaseModel):
    area_id: str
    forecast_days: int
    population_estimate: int
    forecasted_demand: Dict[str, Any]
    resource_shortages: List[Dict[str, Any]]
    confidence_score: float = Field(ge=0.0, le=1.0)
    assumptions: List[str]
    limitations: List[str]
    data_freshness: datetime


class SupplierMatchOut(BaseModel):
    supplier_id: str
    supplier_name: str
    region: str
    available_quantity: int
    distance: float
    estimated_price: float
    lead_time_hours: float
    reliability_score: float
    verification_status: str
    operating_status: str
    is_simulated: bool


class SupplierComparisonOut(BaseModel):
    resource_type: str
    required_quantity: int
    ranked_suppliers: List[Dict[str, Any]]
    comparison_metrics: Dict[str, Any]
    recommendation_reason: str


class SupplierDetailsOut(BaseModel):
    supplier_id: str
    supplier_name: str
    region: str
    address: str
    contact_information: Dict[str, Any]
    inventory: List[Dict[str, Any]]
    operating_status: str
    verification_status: str
    reliability_score: float
    is_simulated: bool


class InventoryCheckOut(BaseModel):
    inventory_id: str
    warehouse_id: Optional[str] = None
    warehouse_name: Optional[str] = None
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    product_id: str
    item_name: str
    category: str
    available_quantity: int
    reserved_quantity: int
    unit_price_inr: float
    expiry_date: Optional[datetime] = None
    stock_status: str


class ReserveInventoryOut(BaseModel):
    reservation_id: str
    supplier_id: Optional[str] = None
    warehouse_id: Optional[str] = None
    resource_id: str
    reserved_quantity: int
    remaining_available: int
    reservation_status: str
    approval_required: bool = False


class UpdateInventoryOut(BaseModel):
    warehouse_id: str
    resource_id: str
    previous_quantity: int
    updated_quantity: int
    transaction_id: str
    transaction_status: str

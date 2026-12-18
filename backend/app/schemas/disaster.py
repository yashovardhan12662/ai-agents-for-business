from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DisasterStatusOut(BaseModel):
    disaster_id: str
    title: str
    disaster_type: str
    severity: str
    affected_regions: List[str]
    affected_population: int
    status: str
    risk_score: float
    latitude: float
    longitude: float
    source: str
    is_simulated: bool
    data_freshness: datetime
    last_updated: datetime


class RegisterDisasterIn(BaseModel):
    disaster_type: str = Field(min_length=2, max_length=64)
    location: Dict[str, Any] = Field(description="Contains region/title and latitude, longitude")
    severity: str = Field(pattern="^(low|moderate|high|critical)$")
    description: str = Field(min_length=4, max_length=2000)
    source: str = Field(min_length=2, max_length=120)
    affected_population: int = Field(default=5000, ge=0)
    is_simulated: bool = True


class RegisterDisasterOut(BaseModel):
    disaster_id: str
    registration_status: str
    severity: str
    region: str
    is_simulated: bool


class AffectedAreaOut(BaseModel):
    affected_area_id: str
    disaster_id: str
    name: str
    coordinates: Dict[str, Any]
    population: int
    risk_level: str
    accessible_shelters: int
    water_level_m: float
    road_closures: List[Dict[str, Any]] = Field(default_factory=list)
    is_simulated: bool


class RiskAssessmentOut(BaseModel):
    disaster_id: str
    risk_score: float = Field(ge=0.0, le=100.0)
    severity: str
    confidence: float = Field(ge=0.0, le=1.0)
    contributing_factors: List[Dict[str, Any]]
    recommended_actions: List[str]
    data_freshness: datetime
    is_simulated: bool


class WeatherAlertOut(BaseModel):
    alert_type: str
    severity: str
    description: str
    start_time: datetime
    expiry_time: datetime
    source: str
    is_simulated: bool
    data_freshness: datetime


class WeatherForecastPoint(BaseModel):
    rainfall: float
    temperature: float
    wind_speed: float
    forecast_timestamp: datetime
    source: str
    is_simulated: bool

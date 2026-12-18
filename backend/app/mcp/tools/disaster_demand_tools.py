from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import MCPServer

from app.database.session import session_scope
from app.mcp.auth.guard import get_current_caller
from app.services.demand_service import calculate_resource_demand, forecast_future_demand
from app.services.disaster_service import (
    assess_disaster_risk,
    get_affected_areas,
    get_disaster_status,
    get_weather_alerts_service,
    get_weather_forecast_service,
    register_disaster,
)


def register_disaster_and_demand_tools(mcp: MCPServer) -> None:
    """Register Domain A (Disaster), B (Weather), and C (Demand Forecasting) MCP tools (Tools 1-8)."""

    @mcp.tool(
        name="get_disaster_status",
        description="Retrieve active or historical disasters and their current severity, affected regions, and population.",
    )
    async def tool_get_disaster_status(
        disaster_id: Optional[str] = None,
        disaster_type: Optional[str] = None,
        region: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            items = await get_disaster_status(db, disaster_id=disaster_id, disaster_type=disaster_type, region=region)
            return {"disasters": items, "count": len(items)}

    @mcp.tool(
        name="register_disaster",
        description="Register a new emergency event with type, location coordinates/region, severity, description, and source.",
    )
    async def tool_register_disaster(
        disaster_type: str,
        location: Dict[str, Any],
        severity: str,
        description: str,
        source: str,
        affected_population: int = 5000,
    ) -> Dict[str, Any]:
        caller = get_current_caller()
        async with session_scope() as db:
            return await register_disaster(
                db,
                disaster_type=disaster_type,
                location=location,
                severity=severity,
                description=description,
                source=source,
                affected_population=affected_population,
                is_simulated=True,
                actor_id=caller.caller_user_id,
                actor_role=caller.caller_role,
            )

    @mcp.tool(
        name="get_affected_areas",
        description="Retrieve geographical areas affected by an emergency, with coordinates, population, risk level, and shelter counts.",
    )
    async def tool_get_affected_areas(
        disaster_id: str,
        geographic_boundary: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            areas = await get_affected_areas(db, disaster_id=disaster_id, geographic_boundary=geographic_boundary)
            return {"disaster_id": disaster_id, "affected_areas": areas, "count": len(areas)}

    @mcp.tool(
        name="assess_disaster_risk",
        description="Calculate a weighted disaster risk score using weather, population exposure, infrastructure reports, and incident data.",
    )
    async def tool_assess_disaster_risk(disaster_id: str) -> Dict[str, Any]:
        async with session_scope() as db:
            return await assess_disaster_risk(db, disaster_id=disaster_id)

    @mcp.tool(
        name="get_weather_alerts",
        description="Retrieve active weather warnings within radius_km of latitude/longitude.",
    )
    async def tool_get_weather_alerts(latitude: float, longitude: float, radius_km: float = 35.0) -> Dict[str, Any]:
        alerts = await get_weather_alerts_service(latitude=latitude, longitude=longitude, radius_km=radius_km)
        return {"alerts": alerts, "count": len(alerts)}

    @mcp.tool(
        name="get_weather_forecast",
        description="Retrieve hourly weather forecasts (rainfall, temperature, wind speed) for affected coordinates.",
    )
    async def tool_get_weather_forecast(latitude: float, longitude: float, forecast_hours: int = 24) -> Dict[str, Any]:
        points = await get_weather_forecast_service(latitude=latitude, longitude=longitude, forecast_hours=forecast_hours)
        return {"latitude": latitude, "longitude": longitude, "forecast": points}

    @mcp.tool(
        name="calculate_resource_demand",
        description="Calculate required essential supplies for a relief camp based on affected population, duration, and categories.",
    )
    async def tool_calculate_resource_demand(
        camp_id: str,
        affected_population: Optional[int] = None,
        emergency_duration_days: int = 3,
        resource_categories: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            return await calculate_resource_demand(
                db,
                camp_id=camp_id,
                affected_population=affected_population,
                emergency_duration_days=emergency_duration_days,
                resource_categories=resource_categories,
            )

    @mcp.tool(
        name="forecast_future_demand",
        description="Estimate future resource demand and shortages for an affected area, disclosing assumptions and data limitations.",
    )
    async def tool_forecast_future_demand(
        area_id: str,
        forecast_days: int = 5,
        population_estimate: Optional[int] = None,
        historical_consumption: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        async with session_scope() as db:
            return await forecast_future_demand(
                db,
                area_id=area_id,
                forecast_days=forecast_days,
                population_estimate=population_estimate,
                historical_consumption=historical_consumption,
            )

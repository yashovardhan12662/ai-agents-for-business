import pytest

from app.database.session import session_scope
from app.optimization.allocator import CampDemandInput, ProductSpecInput, WarehouseSupplyInput, solve_resource_allocation
from app.optimization.vrptw import DeliveryTaskInput, VehicleInput, solve_vrptw_assignment
from app.services.optimization_service import simulate_relief_scenario
from app.services.routing_fleet_service import find_safe_routes, recalculate_route


def test_ortools_allocator_enforces_capacity_and_equity():
    camps = [
        CampDemandInput("c1", "Camp 1", 17.37, 78.50, 1500, 1, 6.0, {"water": 100}),
        CampDemandInput("c2", "Camp 2", 17.39, 78.52, 1200, 2, 8.0, {"water": 100}),
    ]
    warehouses = [
        WarehouseSupplyInput("w1", "WH 1", 17.47, 78.44, {"water": 120}, vehicle_capacity_kg=5000.0),
    ]
    products = {"water": ProductSpecInput("water", "Water", "cans", weight_kg=20.0, criticality_weight=1.6)}

    res = solve_resource_allocation(camps, warehouses, products, min_equity_ratio=0.3)
    assert res["optimization_status"] == "OPTIMAL"
    assert res["metrics"]["total_allocated_units"] == 120
    # Equity ensures both camps receive essential share even under supply deficit
    assert res["quantities_per_camp"]["c1"]["water"] > 0
    assert res["quantities_per_camp"]["c2"]["water"] > 0


def test_ortools_vrptw_assigns_within_vehicle_capacity():
    tasks = [
        DeliveryTaskInput("D1", "w1", 17.47, 78.44, "c1", 17.37, 78.50, demand_kg=1200.0, time_window_min=(0, 180)),
        DeliveryTaskInput("D2", "w1", 17.47, 78.44, "c2", 17.39, 78.52, demand_kg=1400.0, time_window_min=(0, 220)),
    ]
    vehicles = [
        VehicleInput("v1", "TRK-1", 17.47, 78.44, capacity_kg=1600.0),
        VehicleInput("v2", "TRK-2", 17.47, 78.44, capacity_kg=2000.0),
    ]
    res = solve_vrptw_assignment(tasks, vehicles)
    assert res["optimization_status"] == "OPTIMAL"
    assert res["assigned_deliveries"] == 2
    assert all(u <= 100.0 for u in res["vehicle_capacity_utilization"].values())


@pytest.mark.asyncio
async def test_safe_route_never_claims_unverified_safety_and_reroutes():
    async with session_scope() as db:
        routes = await find_safe_routes(
            db,
            origin={"label": "Balanagar", "latitude": 17.4699, "longitude": 78.4422},
            destination={"label": "Malakpet", "latitude": 17.3728, "longitude": 78.5032},
            disaster_id="dis-hyd-flood-01",
        )
        assert len(routes) >= 2
        for r in routes:
            assert r["verification_required"] is True
            assert 0.0 < r["route_confidence"] < 1.0
            assert "verification" in r["safety_disclaimer"].lower()

        recalc = await recalculate_route(
            db,
            vehicle_id="veh-hyd-02",
            current_location={"latitude": 17.3736, "longitude": 78.4922},
            destination={"label": "Malakpet", "latitude": 17.3728, "longitude": 78.5032},
            updated_hazards=[{"type": "road_closure", "blocked": True, "latitude": 17.3736, "longitude": 78.4922, "radius_km": 1.0}],
        )
        assert len(recalc["alternative_routes"]) >= 1
        assert recalc["verification_required"] is True


@pytest.mark.asyncio
async def test_scenario_simulation_compares_surge_vs_baseline():
    async with session_scope() as db:
        sim = await simulate_relief_scenario(
            db,
            disaster_id="dis-hyd-flood-01",
            scenario_parameters={"demand_multiplier": 1.5, "supply_multiplier": 0.7},
        )
        assert sim["scenario_results"]["optimization_status"] in ("OPTIMAL", "FEASIBLE")
        assert "delta_allocated_units" in sim["comparison_metrics"]

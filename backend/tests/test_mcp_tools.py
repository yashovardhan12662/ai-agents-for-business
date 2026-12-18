import json
import pytest
from mcp import Client
from sqlalchemy import select

from app.database.session import session_scope
from app.mcp.auth.guard import MCPCallerContext, bind_caller_context
from app.mcp.server import mcp_server
from app.models.telemetry_audit import MCPToolLog


EXPECTED_28_TOOLS = {
    "get_disaster_status",
    "register_disaster",
    "get_affected_areas",
    "assess_disaster_risk",
    "get_weather_alerts",
    "get_weather_forecast",
    "calculate_resource_demand",
    "forecast_future_demand",
    "find_suppliers",
    "compare_suppliers",
    "get_supplier_details",
    "check_inventory",
    "reserve_inventory",
    "update_inventory",
    "optimize_resource_allocation",
    "optimize_vehicle_assignment",
    "simulate_relief_scenario",
    "find_safe_routes",
    "recalculate_route",
    "get_vehicle_locations",
    "update_vehicle_status",
    "assign_vehicle",
    "create_relief_order",
    "request_order_approval",
    "execute_approved_order",
    "track_delivery",
    "report_delivery_incident",
    "confirm_delivery",
}


def _parse(res):
    assert not getattr(res, "is_error", getattr(res, "isError", False)), f"MCP error: {res.content}"
    return json.loads(res.content[0].text)


@pytest.mark.asyncio
async def test_mcp_catalog_has_all_28_tools_7_resources_6_prompts():
    async with Client(mcp_server) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        resources = {str(r.uri) for r in (await client.list_resources()).resources}
        prompts = {p.name for p in (await client.list_prompts()).prompts}

    assert tools == EXPECTED_28_TOOLS
    assert resources == {
        "resqgrid://disasters/active",
        "resqgrid://weather/alerts",
        "resqgrid://suppliers/available",
        "resqgrid://inventory/summary",
        "resqgrid://fleet/locations",
        "resqgrid://deliveries/active",
        "resqgrid://operations/summary",
    }
    assert prompts == {
        "emergency_assessment",
        "supply_shortage_analysis",
        "resource_allocation_planning",
        "delivery_route_analysis",
        "emergency_operations_report",
        "disaster_response_simulation",
    }


@pytest.mark.asyncio
async def test_all_28_mcp_tools_execute_end_to_end():
    ctx = MCPCallerContext(
        caller_user_id="test-mgr",
        caller_role="emergency_manager",
        caller_agent="pytest_suite",
    )
    with bind_caller_context(ctx):
        async with Client(mcp_server) as client:
            # A. Disaster tools (1-4)
            d_list = _parse(await client.call_tool("get_disaster_status", {}))
            assert d_list["count"] >= 1

            reg = _parse(
                await client.call_tool(
                    "register_disaster",
                    {
                        "disaster_type": "flood",
                        "location": {"region": "Kukatpally", "title": "Test Flood", "latitude": 17.494, "longitude": 78.399},
                        "severity": "high",
                        "description": "Test event registration",
                        "source": "pytest",
                        "affected_population": 3000,
                    },
                )
            )
            assert reg["registration_status"] == "registered"

            areas = _parse(await client.call_tool("get_affected_areas", {"disaster_id": "dis-hyd-flood-01"}))
            assert areas["count"] == 3

            risk = _parse(await client.call_tool("assess_disaster_risk", {"disaster_id": "dis-hyd-flood-01"}))
            assert 0 < risk["risk_score"] <= 100

            # B. Weather tools (5-6)
            alerts = _parse(await client.call_tool("get_weather_alerts", {"latitude": 17.3753, "longitude": 78.4980, "radius_km": 35}))
            assert alerts["count"] >= 1
            fcst = _parse(await client.call_tool("get_weather_forecast", {"latitude": 17.3753, "longitude": 78.4980, "forecast_hours": 6}))
            assert len(fcst["forecast"]) == 6

            # C. Demand tools (7-8)
            cd = _parse(await client.call_tool("calculate_resource_demand", {"camp_id": "camp-hyd-malakpet", "emergency_duration_days": 3}))
            assert len(cd["items"]) >= 4 and len(cd["assumptions"]) >= 1 and len(cd["limitations"]) >= 1

            fd = _parse(await client.call_tool("forecast_future_demand", {"area_id": "area-hyd-malakpet", "forecast_days": 4}))
            assert fd["confidence_score"] > 0 and len(fd["limitations"]) >= 1

            # D. Supplier tools (9-11)
            sups = _parse(
                await client.call_tool(
                    "find_suppliers",
                    {"resource_type": "water", "required_quantity": 500, "location": {"latitude": 17.38, "longitude": 78.49}, "maximum_distance_km": 100},
                )
            )
            assert sups["count"] >= 1
            cmp_res = _parse(
                await client.call_tool(
                    "compare_suppliers",
                    {"supplier_ids": ["sup-hyd-medchal", "sup-hyd-shamshabad"], "resource_type": "water", "required_quantity": 500},
                )
            )
            assert len(cmp_res["ranked_suppliers"]) == 2
            det = _parse(await client.call_tool("get_supplier_details", {"supplier_id": "sup-hyd-medchal"}))
            assert det["supplier_name"] == "Medchal Aqua & Rations Co-op"

            # E. Inventory tools (12-14)
            inv = _parse(await client.call_tool("check_inventory", {"warehouse_id": "wh-hyd-balanagar"}))
            assert inv["count"] >= 1
            resv = _parse(
                await client.call_tool(
                    "reserve_inventory",
                    {
                        "supplier_id": "sup-hyd-medchal",
                        "warehouse_id": "wh-hyd-balanagar",
                        "resource_id": "prod-water-20l",
                        "quantity": 10,
                        "relief_order_id": "ord-mcp-unit-test",
                    },
                )
            )
            assert resv["reservation_status"] == "reserved"
            upd = _parse(
                await client.call_tool(
                    "update_inventory",
                    {
                        "warehouse_id": "wh-hyd-balanagar",
                        "resource_id": "prod-water-20l",
                        "quantity_change": 15,
                        "transaction_type": "restock",
                        "reference_id": "test-restock-01",
                    },
                )
            )
            assert upd["transaction_status"] == "committed"

            # F. Optimization tools (15-17)
            opt = _parse(await client.call_tool("optimize_resource_allocation", {"disaster_id": "dis-hyd-flood-01"}))
            assert opt["optimization_status"] in ("OPTIMAL", "FEASIBLE")
            vrp = _parse(await client.call_tool("optimize_vehicle_assignment", {}))
            assert vrp["assigned_deliveries"] >= 1
            sim = _parse(await client.call_tool("simulate_relief_scenario", {"disaster_id": "dis-hyd-flood-01"}))
            assert "comparison_metrics" in sim

            # G. Route tools (18-19)
            routes = _parse(
                await client.call_tool(
                    "find_safe_routes",
                    {
                        "origin": {"label": "Balanagar", "latitude": 17.4699, "longitude": 78.4422},
                        "destination": {"label": "Malakpet", "latitude": 17.3728, "longitude": 78.5032},
                        "disaster_id": "dis-hyd-flood-01",
                    },
                )
            )
            assert routes["count"] >= 1 and routes["routes"][0]["verification_required"] is True
            recalc = _parse(
                await client.call_tool(
                    "recalculate_route",
                    {
                        "vehicle_id": "veh-hyd-02",
                        "current_location": {"latitude": 17.3736, "longitude": 78.4922},
                        "destination": {"label": "Malakpet", "latitude": 17.3728, "longitude": 78.5032},
                    },
                )
            )
            assert len(recalc["alternative_routes"]) >= 1

            # H. Fleet tools (20-22)
            locs = _parse(await client.call_tool("get_vehicle_locations", {}))
            assert locs["count"] == 10
            v_upd = _parse(await client.call_tool("update_vehicle_status", {"vehicle_id": "veh-hyd-01", "status": "available"}))
            assert v_upd["current_status"] == "available"
            asgn = _parse(await client.call_tool("assign_vehicle", {"vehicle_id": "veh-hyd-03", "delivery_id": "del-hyd-active-02"}))
            assert asgn["assignment_status"] == "assigned_and_dispatched"

            # I. Order tools (23-25)
            created = _parse(
                await client.call_tool(
                    "create_relief_order",
                    {
                        "supplier_id": "sup-hyd-medchal",
                        "warehouse_id": "wh-hyd-balanagar",
                        "destination_camp_id": "camp-hyd-amberpet",
                        "items": ["prod-water-20l"],
                        "quantities": [12],
                        "delivery_priority": "high",
                    },
                )
            )
            assert created["approval_required"] is True
            apr_req = _parse(
                await client.call_tool(
                    "request_order_approval",
                    {"order_id": created["order_id"], "requested_by": "pytest", "justification": "MCP test order"},
                )
            )
            assert apr_req["approval_status"] == "pending"

            # Unapproved execution MUST fail
            bad_exec = await client.call_tool("execute_approved_order", {"order_id": created["order_id"], "approval_id": apr_req["approval_id"]})
            assert getattr(bad_exec, "is_error", getattr(bad_exec, "isError", False)) is True

            # Approve via service and then execute via MCP tool 25
            from app.services.order_delivery_service import review_approval

            async with session_scope() as db:
                await review_approval(db, apr_req["approval_id"], True, "manager@resqgrid.ai", "emergency_manager", "Approved in MCP test")

            exec_ok = _parse(await client.call_tool("execute_approved_order", {"order_id": created["order_id"], "approval_id": apr_req["approval_id"]}))
            assert exec_ok["execution_status"] == "executed"

            # J. Delivery tools (26-28)
            del_id = exec_ok["delivery_id"]
            trk = _parse(await client.call_tool("track_delivery", {"delivery_id": del_id}))
            assert trk["delivery_id"] == del_id

            inc = _parse(
                await client.call_tool(
                    "report_delivery_incident",
                    {
                        "delivery_id": del_id,
                        "incident_type": "road_closure",
                        "location": {"latitude": 17.38, "longitude": 78.50},
                        "description": "MCP test blockage",
                    },
                )
            )
            assert inc["replanning_triggered"] is True

            conf = _parse(
                await client.call_tool(
                    "confirm_delivery",
                    {
                        "delivery_id": del_id,
                        "received_quantity": 12,
                        "recipient_id": "camp-lead-amberpet",
                        "evidence_reference": "POD-MCP-TEST-01",
                    },
                )
            )
            assert conf["delivery_confirmation"] == "delivered"

            # Verify resources & prompts return valid payloads
            ops_res = await client.read_resource("resqgrid://operations/summary")
            assert "active_disasters" in ops_res.contents[0].text
            prompt_res = await client.get_prompt("emergency_assessment", {"disaster_id": "dis-hyd-flood-01"})
            assert "Disaster Intelligence Agent" in prompt_res.messages[0].content.text

    # Verify MCP audit logs persisted
    async with session_scope() as db:
        logs = list((await db.execute(select(MCPToolLog))).scalars().all())
        assert len(logs) >= 25


@pytest.mark.asyncio
async def test_mcp_rbac_denies_viewer_from_mutations():
    viewer_ctx = MCPCallerContext(caller_user_id="viewer-1", caller_role="viewer", caller_agent="untrusted_viewer")
    with bind_caller_context(viewer_ctx):
        async with Client(mcp_server) as client:
            try:
                res = await client.call_tool(
                    "register_disaster",
                    {
                        "disaster_type": "flood",
                        "location": {"latitude": 17.4, "longitude": 78.5},
                        "severity": "high",
                        "description": "Unauthorized attempt",
                        "source": "viewer",
                    },
                )
                assert getattr(res, "is_error", getattr(res, "isError", False)) is True
                msg = res.content[0].text.lower()
            except Exception as exc:
                msg = str(exc).lower()
            assert "permission" in msg or "forbidden" in msg or "lacks" in msg

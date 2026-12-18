import pytest
from sqlalchemy import select

from app.agents.specialists import (
    run_demand_forecasting_agent,
    run_disaster_intelligence_agent,
    run_resource_allocation_agent,
    run_route_optimization_agent,
    run_supplier_discovery_agent,
)
from app.database.session import session_scope
from app.models.telemetry_audit import AgentExecution, AgentMessage
from app.services.order_delivery_service import review_approval
from app.workflows.emergency_workflow import resume_emergency_workflow, start_emergency_workflow


@pytest.mark.asyncio
async def test_individual_specialised_agents_via_mcp():
    tid = "test-thread-agents-01"
    dis_out = await run_disaster_intelligence_agent(tid, "dis-hyd-flood-01")
    assert dis_out["disaster"]["disaster_id"] == "dis-hyd-flood-01"
    assert dis_out["risk_assessment"]["risk_score"] > 0

    dem_out = await run_demand_forecasting_agent(
        tid, "dis-hyd-flood-01", dis_out["affected_areas"], ["camp-hyd-malakpet"]
    )
    assert len(dem_out["camp_demands"]) == 1

    sup_out = await run_supplier_discovery_agent(tid, "dis-hyd-flood-01", 17.3753, 78.4980)
    assert "water" in sup_out["matched_suppliers"]

    alloc_out = await run_resource_allocation_agent(tid, "dis-hyd-flood-01")
    assert alloc_out["allocation"]["optimization_status"] in ("OPTIMAL", "FEASIBLE")

    rte_out = await run_route_optimization_agent(
        tid,
        "dis-hyd-flood-01",
        [
            {
                "origin": {"label": "Balanagar", "latitude": 17.4699, "longitude": 78.4422},
                "destination": {"label": "Malakpet", "latitude": 17.3728, "longitude": 78.5032},
            }
        ],
    )
    assert len(rte_out["planned_routes"]) == 1


@pytest.mark.asyncio
async def test_langgraph_hitl_workflow_approve_and_auto_replan():
    started = await start_emergency_workflow(
        disaster_id="dis-hyd-flood-01",
        simulate_road_blockage=True,
        idempotency_key="wf-idem-01",
    )
    assert started["status"] == "awaiting_human_approval"
    assert len(started["approval_requests"]) >= 1

    # Idempotent replay returns same thread
    replayed = await start_emergency_workflow(
        disaster_id="dis-hyd-flood-01",
        simulate_road_blockage=True,
        idempotency_key="wf-idem-01",
    )
    assert replayed["thread_id"] == started["thread_id"]

    # Approve first order via DB & resume LangGraph interrupt
    apr_id = started["approval_requests"][0]["approval_id"]
    async with session_scope() as db:
        await review_approval(db, apr_id, True, "manager@resqgrid.ai", "emergency_manager", "Cleared for dispatch")

    resumed = await resume_emergency_workflow(started["thread_id"], approved=True, decision_notes="Cleared for dispatch")
    assert len(resumed["dispatches"]) >= 1
    assert resumed["replan_count"] == 1

    async with session_scope() as db:
        execs = list((await db.execute(select(AgentExecution).where(AgentExecution.thread_id == started["thread_id"]))).scalars().all())
        msgs = list((await db.execute(select(AgentMessage).where(AgentMessage.thread_id == started["thread_id"]))).scalars().all())
        assert len(execs) >= 6
        assert len(msgs) >= 5


@pytest.mark.asyncio
async def test_langgraph_hitl_workflow_rejection_halts_dispatch():
    started = await start_emergency_workflow(disaster_id="dis-hyd-flood-01", simulate_road_blockage=False)
    apr_id = started["approval_requests"][0]["approval_id"]
    async with session_scope() as db:
        await review_approval(db, apr_id, False, "manager@resqgrid.ai", "emergency_manager", "Hold dispatch")

    resumed = await resume_emergency_workflow(started["thread_id"], approved=False, decision_notes="Hold dispatch")
    assert resumed["status"] == "halted_by_human_rejection"
    assert resumed["dispatches"] == []

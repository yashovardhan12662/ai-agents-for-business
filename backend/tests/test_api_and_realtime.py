from fastapi.testclient import TestClient

from app.main import create_app


def _login(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_rest_api_rbac_dashboard_optimization_and_mcp():
    with TestClient(create_app()) as client:
        # Unauthenticated rejected
        assert client.get("/api/v1/dashboard/summary").status_code == 401

        mgr_hdr = _login(client, "manager@resqgrid.ai", "ResqManager!2026")
        op_hdr = _login(client, "operator@resqgrid.ai", "ResqOperator!2026")

        # 12 KPI summary widgets
        summary = client.get("/api/v1/dashboard/summary", headers=mgr_hdr).json()
        assert summary["active_disasters"] >= 1
        assert summary["active_relief_camps"] == 3
        assert summary["available_suppliers"] == 5
        assert summary["active_ai_agents"] == 7

        # Map layers
        map_data = client.get("/api/v1/dashboard/map", headers=mgr_hdr).json()
        assert len(map_data["relief_camps"]) == 3
        assert len(map_data["vehicles"]) == 10
        assert len(map_data["road_closures"]) >= 1

        # Analytics & Settings
        assert client.get("/api/v1/dashboard/analytics", headers=mgr_hdr).status_code == 200
        settings = client.get("/api/v1/dashboard/settings", headers=mgr_hdr).json()
        assert "llm_provider" in settings

        # Operator can create order, CANNOT approve order
        created = client.post(
            "/api/v1/orders",
            json={
                "warehouse_id": "wh-hyd-balanagar",
                "destination_camp_id": "camp-hyd-malakpet",
                "items": ["prod-water-20l"],
                "quantities": [10],
                "justification": "API integration test",
            },
            headers=op_hdr,
        )
        assert created.status_code == 200
        apr_id = created.json()["approval"]["approval_id"]

        denied = client.post(
            f"/api/v1/approvals/{apr_id}/decision",
            json={"approved": True, "decision_notes": "Operator self-approve"},
            headers=op_hdr,
        )
        assert denied.status_code == 403

        # Emergency manager approves -> executes order -> creates delivery
        approved = client.post(
            f"/api/v1/approvals/{apr_id}/decision",
            json={"approved": True, "decision_notes": "Manager approved"},
            headers=mgr_hdr,
        )
        assert approved.status_code == 200
        assert approved.json()["approval"]["approval_status"] == "approved"

        # MCP catalog & invocation
        catalog = client.get("/api/v1/mcp/catalog", headers=mgr_hdr).json()
        assert len(catalog["tools"]) == 28
        invoked = client.post(
            "/api/v1/mcp/invoke",
            json={"tool_name": "get_disaster_status", "arguments": {}},
            headers=mgr_hdr,
        )
        assert invoked.status_code == 200
        assert invoked.json()["result"]["count"] >= 1


def test_websocket_realtime_events():
    with TestClient(create_app()) as client:
        mgr_hdr = _login(client, "manager@resqgrid.ai", "ResqManager!2026")
        with client.websocket_connect("/ws/events") as ws:
            ws.send_text("ping")
            seen_pong = False
            for _ in range(25):
                msg = ws.receive_json()
                if msg.get("event") == "pong":
                    seen_pong = True
                    break
            assert seen_pong

            tick = client.post("/api/v1/simulation/tick", headers=mgr_hdr)
            assert tick.status_code == 200
            seen_loc = False
            for _ in range(15):
                msg = ws.receive_json()
                if msg.get("event") == "vehicle.location.updated":
                    seen_loc = True
                    break
            assert seen_loc

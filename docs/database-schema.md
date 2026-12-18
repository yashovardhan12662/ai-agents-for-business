# RESQGRID AI — Database Schema Design

RESQGRID AI uses **PostgreSQL 16 + PostGIS 3.4** in production/Docker (with `GIST` spatial indexes and `JSONB` columns) and maintains SQLAlchemy dialect compatibility with SQLite (storing WKT geometries and JSON) for rapid isolated unit/integration tests.

## Entity Relationship Summary (25 Tables)

1. **`roles`**: RBAC roles (`admin`, `emergency_manager`, `logistics_operator`, `field_responder`, `auditor`, `viewer`) with JSON permission sets.
2. **`users`**: Platform accounts linked to `roles`, hashed passwords (`pbkdf2_sha256`), active flag, and timestamps.
3. **`disasters`**: Active and historical emergencies (`disaster_type`, `severity`, `status`, `title`, `description`, `source`, `latitude`, `longitude`, PostGIS `geom` POINT, `affected_population`, `risk_score`, `is_simulated`, `data_freshness`).
4. **`affected_areas`**: Geographical impact zones linked to `disasters` (`name`, `risk_level`, `population`, `accessible_shelters`, `centroid_lat`, `centroid_lon`, PostGIS `boundary_geom` POLYGON, `boundary_geojson`, `road_closures`).
5. **`relief_camps`**: Emergency shelters (`name`, `disaster_id`, `affected_area_id`, `latitude`, `longitude`, PostGIS `geom`, `capacity`, `current_occupancy`, `priority_level`, `status`, `contact_info`, `is_simulated`).
6. **`suppliers`**: Verified/unverified regional vendors (`name`, `region`, `address`, `latitude`, `longitude`, PostGIS `geom`, `contact_info`, `reliability_score`, `verification_status`, `operating_status`, `lead_time_hours`, `is_simulated`).
7. **`warehouses`**: Relief depots (`name`, `code`, `supplier_id` nullable, `region`, `address`, `latitude`, `longitude`, PostGIS `geom`, `capacity_units`, `operating_status`, `is_simulated`).
8. **`products`**: Standardized emergency supplies (`sku`, `name`, `category`, `unit`, `weight_kg`, `volume_m3`, `unit_cost_inr`, `perishable`, `min_daily_per_person`).
9. **`inventory`**: Stock holdings per warehouse/supplier & product (`warehouse_id`, `supplier_id`, `product_id`, `available_quantity`, `reserved_quantity`, `unit_price`, `expiry_date`, `stock_status`, `updated_at`). Enforces `available_quantity >= 0` and `reserved_quantity >= 0`.
10. **`inventory_transactions`**: Immutable stock ledger (`inventory_id`, `warehouse_id`, `product_id`, `quantity_change`, `transaction_type`, `reference_id`, `performed_by`, `created_at`).
11. **`resource_requests`**: Camp supply demands (`camp_id`, `disaster_id`, `product_id`, `requested_quantity`, `fulfilled_quantity`, `priority`, `status`, `needed_by`, `is_simulated`).
12. **`demand_forecasts`**: Forecast outputs (`disaster_id`, `area_id`, `camp_id`, `horizon_days`, `population_estimate`, `forecast_payload`, `shortages_payload`, `confidence_score`, `assumptions`, `limitations`, `created_at`).
13. **`vehicles`**: Fleet registry (`registration_number`, `vehicle_type`, `capacity_kg`, `capacity_m3`, `home_warehouse_id`, `current_status`, `driver_name`, `driver_contact`, `is_simulated`).
14. **`vehicle_locations`**: Time-series GPS telemetry (`vehicle_id`, `latitude`, `longitude`, PostGIS `geom`, `speed_kmh`, `heading_deg`, `status`, `is_simulated`, `recorded_at`).
15. **`routes`**: Planned & active routes (`disaster_id`, `origin_type`, `origin_id`, `destination_type`, `destination_id`, `origin_lat`, `origin_lon`, `dest_lat`, `dest_lon`, `distance_km`, `estimated_duration_min`, `route_geojson`, PostGIS `route_geom` LINESTRING, `known_hazards`, `road_closures`, `route_confidence`, `data_freshness`, `status`, `is_alternative`).
16. **`relief_orders`**: Procurement & dispatch orders (`order_number`, `disaster_id`, `supplier_id`, `warehouse_id`, `destination_camp_id`, `total_cost`, `delivery_priority`, `status`, `approval_required`, `idempotency_key`, `created_by`, `created_at`).
17. **`order_items`**: Line items for `relief_orders` (`order_id`, `product_id`, `quantity`, `unit_price`, `subtotal`, `reserved_quantity`).
18. **`approvals`**: HITL approval requests & decisions (`entity_type`, `entity_id`, `order_id`, `workflow_thread_id`, `action_type`, `requested_by`, `justification`, `status`, `reviewed_by`, `decision_notes`, `requested_at`, `reviewed_at`).
19. **`deliveries`**: Active & completed shipments (`tracking_code`, `order_id`, `vehicle_id`, `route_id`, `status`, `eta`, `dispatched_at`, `delivered_at`, `received_quantity`, `recipient_id`, `evidence_reference`, `delay_minutes`).
20. **`delivery_incidents`**: Road closures, breakdowns, delays (`delivery_id`, `vehicle_id`, `incident_type`, `severity`, `latitude`, `longitude`, `description`, `recommended_action`, `resolved`, `reported_at`).
21. **`agent_executions`**: LangGraph & agent run records (`thread_id`, `disaster_id`, `agent_name`, `step_name`, `status`, `input_summary`, `output_summary`, `error_message`, `duration_ms`, `started_at`, `completed_at`).
22. **`agent_messages`**: Inter-agent state handoffs (`thread_id`, `from_agent`, `to_agent`, `message_type`, `payload`, `created_at`).
23. **`mcp_tool_logs`**: Every MCP tool/resource/prompt execution (`tool_name`, `caller_agent`, `caller_user_id`, `request_params`, `response_summary`, `status`, `error_message`, `duration_ms`, `created_at`).
24. **`notifications`**: Stakeholder alerts (`channel`, `recipient`, `severity`, `title`, `message`, `entity_type`, `entity_id`, `delivery_status`, `created_at`).
25. **`audit_logs`**: Immutable compliance log (`actor_id`, `actor_role`, `actor_type`, `action`, `resource_type`, `resource_id`, `details`, `ip_address`, `created_at`).

## Indexing Strategy

- **Primary Keys**: UUID / string IDs or integer sequences with B-tree indexes.
- **Foreign Keys**: Indexed across all parent-child relationships (`disaster_id`, `camp_id`, `warehouse_id`, `supplier_id`, `product_id`, `order_id`, `vehicle_id`, `delivery_id`, `thread_id`).
- **Geospatial Indexes (PostGIS)**: `GIST` indexes on `disasters.geom`, `affected_areas.boundary_geom`, `relief_camps.geom`, `suppliers.geom`, `warehouses.geom`, `vehicle_locations.geom`, and `routes.route_geom`.
- **Operational Lookups**: Composite indexes on `(inventory.warehouse_id, inventory.product_id)`, `(vehicle_locations.vehicle_id, vehicle_locations.recorded_at)`, `(audit_logs.created_at)`, `(mcp_tool_logs.tool_name, mcp_tool_logs.created_at)`.

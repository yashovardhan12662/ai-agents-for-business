from dataclasses import dataclass
from typing import Any, Dict, List

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from app.optimization.geo import haversine_km


@dataclass
class DeliveryTaskInput:
    delivery_ref: str
    origin_id: str
    origin_lat: float
    origin_lon: float
    destination_id: str
    dest_lat: float
    dest_lon: float
    demand_kg: float
    time_window_min: tuple[int, int] = (0, 360)


@dataclass
class VehicleInput:
    vehicle_id: str
    callsign: str
    start_lat: float
    start_lon: float
    capacity_kg: float
    speed_kmh: float = 35.0


def solve_vrptw_assignment(
    tasks: List[DeliveryTaskInput],
    vehicles: List[VehicleInput],
    time_limit_seconds: int = 2,
) -> Dict[str, Any]:
    """Assign relief deliveries to vehicles using OR-Tools VRPTW.

    Models each vehicle's current position as its start depot and delivery destinations
    as demand nodes with weight capacities and time windows. Allows graceful disjunctions
    with high drop penalty if fleet capacity is insufficient.
    """
    if not tasks or not vehicles:
        return {
            "optimization_status": "NO_WORK" if not tasks else "NO_VEHICLES",
            "solver_name": "OR-Tools VRPTW Constraint Solver",
            "vehicle_assignments": [],
            "assigned_deliveries": 0,
            "vehicle_capacity_utilization": {},
            "estimated_delivery_times": {},
            "total_distance_km": 0.0,
        }

    # Build node coordinates: [vehicle starts ..., task destinations ...]
    num_vehicles = len(vehicles)
    node_coords: List[tuple[float, float]] = [(v.start_lat, v.start_lon) for v in vehicles]
    for t in tasks:
        node_coords.append((t.dest_lat, t.dest_lon))

    num_nodes = len(node_coords)
    starts = list(range(num_vehicles))
    ends = list(range(num_vehicles))

    # Build integer distance (meters) and time (minutes) matrices
    dist_matrix: List[List[int]] = []
    time_matrix: List[List[int]] = []
    for i in range(num_nodes):
        row_d: List[int] = []
        row_t: List[int] = []
        for j in range(num_nodes):
            if i == j:
                row_d.append(0)
                row_t.append(0)
            else:
                km = haversine_km(node_coords[i][0], node_coords[i][1], node_coords[j][0], node_coords[j][1]) * 1.28
                row_d.append(max(1, int(round(km * 1000))))
                # Average urban flood detour speed 28 km/h
                minutes = max(2, int(round((km / 28.0) * 60.0)))
                row_t.append(minutes)
        dist_matrix.append(row_d)
        time_matrix.append(row_t)

    demands = [0] * num_vehicles + [max(1, int(round(t.demand_kg))) for t in tasks]
    time_windows = [(0, 720)] * num_vehicles + [t.time_window_min for t in tasks]

    manager = pywrapcp.RoutingIndexManager(num_nodes, num_vehicles, starts, ends)
    routing = pywrapcp.RoutingModel(manager)

    def distance_callback(from_index: int, to_index: int) -> int:
        return dist_matrix[manager.IndexToNode(from_index)][manager.IndexToNode(to_index)]

    dist_cb_idx = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(dist_cb_idx)

    def demand_callback(from_index: int) -> int:
        return demands[manager.IndexToNode(from_index)]

    demand_cb_idx = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(
        demand_cb_idx,
        0,
        [max(1, int(round(v.capacity_kg))) for v in vehicles],
        True,
        "Capacity",
    )

    def time_callback(from_index: int, to_index: int) -> int:
        return time_matrix[manager.IndexToNode(from_index)][manager.IndexToNode(to_index)] + 10  # 10 min unload

    time_cb_idx = routing.RegisterTransitCallback(time_callback)
    routing.AddDimension(
        time_cb_idx,
        60,
        720,
        True,
        "Time",
    )
    time_dim = routing.GetMutableDimension("Time")

    for task_idx in range(len(tasks)):
        node = num_vehicles + task_idx
        idx = manager.NodeToIndex(node)
        tw_start, tw_end = time_windows[node]
        time_dim.CumulVar(idx).SetMin(tw_start)
        time_dim.CumulVar(idx).SetMax(max(tw_start + 60, tw_end))
        routing.AddDisjunction([idx], 1_000_000)

    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    if len(tasks) > 12:
        search_params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    else:
        search_params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GREEDY_DESCENT
    search_params.time_limit.seconds = time_limit_seconds

    solution = routing.SolveWithParameters(search_params)

    assignments: List[Dict[str, Any]] = []
    capacity_util: Dict[str, float] = {}
    est_times: Dict[str, float] = {}
    total_distance_m = 0
    assigned_count = 0

    if solution is None:
        return {
            "optimization_status": "INFEASIBLE",
            "solver_name": "OR-Tools VRPTW Constraint Solver",
            "vehicle_assignments": [],
            "assigned_deliveries": 0,
            "vehicle_capacity_utilization": {},
            "estimated_delivery_times": {},
            "total_distance_km": 0.0,
        }

    for v_idx, veh in enumerate(vehicles):
        index = routing.Start(v_idx)
        route_stops: List[Dict[str, Any]] = []
        route_load = 0.0
        route_dist_m = 0
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            next_index = solution.Value(routing.NextVar(index))
            route_dist_m += routing.GetArcCostForVehicle(index, next_index, v_idx)
            if node >= num_vehicles:
                t = tasks[node - num_vehicles]
                arrival_min = solution.Value(time_dim.CumulVar(index))
                route_load += t.demand_kg
                assigned_count += 1
                est_times[t.delivery_ref] = float(arrival_min)
                route_stops.append(
                    {
                        "delivery_ref": t.delivery_ref,
                        "origin_id": t.origin_id,
                        "destination_id": t.destination_id,
                        "demand_kg": t.demand_kg,
                        "eta_minutes": arrival_min,
                    }
                )
            index = next_index
        if route_stops:
            util_pct = round(min(100.0, (route_load / max(1.0, veh.capacity_kg)) * 100.0), 2)
            capacity_util[veh.vehicle_id] = util_pct
            total_distance_m += route_dist_m
            assignments.append(
                {
                    "vehicle_id": veh.vehicle_id,
                    "callsign": veh.callsign,
                    "stops": route_stops,
                    "total_load_kg": round(route_load, 2),
                    "capacity_kg": veh.capacity_kg,
                    "utilization_percent": util_pct,
                    "route_distance_km": round(route_dist_m / 1000.0, 2),
                }
            )

    return {
        "optimization_status": "OPTIMAL",
        "solver_name": "OR-Tools VRPTW Constraint Solver",
        "vehicle_assignments": assignments,
        "assigned_deliveries": assigned_count,
        "vehicle_capacity_utilization": capacity_util,
        "estimated_delivery_times": est_times,
        "total_distance_km": round(total_distance_m / 1000.0, 2),
    }

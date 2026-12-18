from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ortools.linear_solver import pywraplp

from app.optimization.geo import haversine_km


@dataclass
class CampDemandInput:
    camp_id: str
    camp_name: str
    latitude: float
    longitude: float
    population: int
    priority_level: int  # 1 (highest) .. 5
    deadline_hours: float
    demands: Dict[str, int]  # product_id -> qty


@dataclass
class WarehouseSupplyInput:
    warehouse_id: str
    warehouse_name: str
    latitude: float
    longitude: float
    available_stock: Dict[str, int]  # product_id -> available_qty
    vehicle_capacity_kg: float = 50000.0


@dataclass
class ProductSpecInput:
    product_id: str
    name: str
    unit: str
    weight_kg: float = 1.0
    criticality_weight: float = 1.0


def solve_resource_allocation(
    camps: List[CampDemandInput],
    warehouses: List[WarehouseSupplyInput],
    products: Dict[str, ProductSpecInput],
    priority_weights: Optional[Dict[str, float]] = None,
    min_equity_ratio: float = 0.25,
) -> Dict[str, Any]:
    """Solve multi-warehouse to multi-camp resource allocation using OR-Tools LP/MIP.

    Balances:
      1. Maximizing demand fulfillment weighted by emergency priority & population.
      2. Enforcing minimum essential equity share across camps when stock permits.
      3. Minimizing transport distance and favoring shorter deadline compliance.
      4. Respecting warehouse inventory and outbound vehicle capacity constraints.
    """
    solver = pywraplp.Solver.CreateSolver("CBC")
    if solver is None:
        solver = pywraplp.Solver.CreateSolver("GLOP")
    if solver is None:
        raise RuntimeError("OR-Tools linear solver backend unavailable.")

    weights = priority_weights or {}
    product_ids = list(products.keys())

    # Decision variables
    # x[(w_id, c_id, p_id)] = allocated quantity
    x: Dict[tuple[str, str, str], pywraplp.Variable] = {}
    shortfall: Dict[tuple[str, str], pywraplp.Variable] = {}
    equity_slack: Dict[tuple[str, str], pywraplp.Variable] = {}

    for w in warehouses:
        for c in camps:
            for p_id in product_ids:
                demand_qty = c.demands.get(p_id, 0)
                avail_qty = w.available_stock.get(p_id, 0)
                ub = float(min(demand_qty, avail_qty))
                if ub > 0:
                    x[(w.warehouse_id, c.camp_id, p_id)] = solver.IntVar(0.0, ub, f"x_{w.warehouse_id}_{c.camp_id}_{p_id}")

    for c in camps:
        for p_id in product_ids:
            demand_qty = float(c.demands.get(p_id, 0))
            if demand_qty > 0:
                shortfall[(c.camp_id, p_id)] = solver.NumVar(0.0, demand_qty, f"sf_{c.camp_id}_{p_id}")
                equity_slack[(c.camp_id, p_id)] = solver.NumVar(0.0, demand_qty, f"eq_{c.camp_id}_{p_id}")

    # 1. Supply capacity per warehouse & product
    for w in warehouses:
        for p_id in product_ids:
            avail = float(w.available_stock.get(p_id, 0))
            vars_wp = [x[(w.warehouse_id, c.camp_id, p_id)] for c in camps if (w.warehouse_id, c.camp_id, p_id) in x]
            if vars_wp:
                solver.Add(solver.Sum(vars_wp) <= avail)

        # 2. Vehicle outbound weight capacity per warehouse
        weight_terms = []
        for c in camps:
            for p_id in product_ids:
                if (w.warehouse_id, c.camp_id, p_id) in x:
                    w_kg = products[p_id].weight_kg
                    weight_terms.append(x[(w.warehouse_id, c.camp_id, p_id)] * w_kg)
        if weight_terms:
            solver.Add(solver.Sum(weight_terms) <= float(w.vehicle_capacity_kg))

    # 3. Camp demand & equity floor constraints
    total_supply_by_prod = {
        p_id: sum(w.available_stock.get(p_id, 0) for w in warehouses) for p_id in product_ids
    }
    total_demand_by_prod = {
        p_id: sum(c.demands.get(p_id, 0) for c in camps) for p_id in product_ids
    }

    for c in camps:
        for p_id in product_ids:
            demand_qty = float(c.demands.get(p_id, 0))
            if demand_qty <= 0:
                continue
            inbound = [x[(w.warehouse_id, c.camp_id, p_id)] for w in warehouses if (w.warehouse_id, c.camp_id, p_id) in x]
            solver.Add(solver.Sum(inbound) + shortfall[(c.camp_id, p_id)] == demand_qty)

            # Equity floor proportional to available supply ratio
            sup_ratio = min(1.0, total_supply_by_prod[p_id] / max(1.0, total_demand_by_prod[p_id]))
            min_target = demand_qty * min(min_equity_ratio, sup_ratio * 0.85)
            solver.Add(solver.Sum(inbound) + equity_slack[(c.camp_id, p_id)] >= min_target)

    # 4. Objective: minimize weighted unmet demand + equity deviation + distance-time cost
    objective = solver.Objective()
    for c in camps:
        camp_priority_boost = weights.get(c.camp_id, max(1.0, 6.0 - c.priority_level))
        pop_factor = 1.0 + min(2.0, c.population / 5000.0)
        deadline_urgency = 1.0 + (12.0 / max(2.0, c.deadline_hours))
        for p_id in product_ids:
            if (c.camp_id, p_id) in shortfall:
                crit = products[p_id].criticality_weight
                penalty = 1000.0 * camp_priority_boost * pop_factor * crit * deadline_urgency
                objective.SetCoefficient(shortfall[(c.camp_id, p_id)], penalty)
                objective.SetCoefficient(equity_slack[(c.camp_id, p_id)], penalty * 0.5)

    for (w_id, c_id, p_id), var in x.items():
        w = next(item for item in warehouses if item.warehouse_id == w_id)
        c = next(item for item in camps if item.camp_id == c_id)
        dist_km = haversine_km(w.latitude, w.longitude, c.latitude, c.longitude)
        # Small transport penalty relative to unmet demand so solver fills demand first, via nearest depots
        objective.SetCoefficient(var, 0.05 * dist_km + 0.01)

    objective.SetMinimization()
    solver.SetTimeLimit(1500)
    solver_params = pywraplp.MPSolverParameters()
    solver_params.SetDoubleParam(pywraplp.MPSolverParameters.RELATIVE_MIP_GAP, 0.01)
    status = solver.Solve(solver_params)

    status_map = {
        pywraplp.Solver.OPTIMAL: "OPTIMAL",
        pywraplp.Solver.FEASIBLE: "FEASIBLE",
        pywraplp.Solver.INFEASIBLE: "INFEASIBLE",
        pywraplp.Solver.UNBOUNDED: "UNBOUNDED",
    }
    opt_status = status_map.get(status, "UNKNOWN")

    allocation_plan: List[Dict[str, Any]] = []
    quantities_per_camp: Dict[str, Dict[str, int]] = defaultdict(dict)
    warehouse_assignments: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    unmet_demand: Dict[str, Dict[str, int]] = defaultdict(dict)

    if status in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        for (w_id, c_id, p_id), var in x.items():
            qty = int(round(var.solution_value()))
            if qty > 0:
                w = next(item for item in warehouses if item.warehouse_id == w_id)
                c = next(item for item in camps if item.camp_id == c_id)
                prod = products[p_id]
                dist_km = haversine_km(w.latitude, w.longitude, c.latitude, c.longitude)
                entry = {
                    "warehouse_id": w_id,
                    "warehouse_name": w.warehouse_name,
                    "camp_id": c_id,
                    "camp_name": c.camp_name,
                    "product_id": p_id,
                    "product_name": prod.name,
                    "quantity": qty,
                    "unit": prod.unit,
                    "weight_kg": round(qty * prod.weight_kg, 2),
                    "distance_km": dist_km,
                }
                allocation_plan.append(entry)
                quantities_per_camp[c_id][p_id] = quantities_per_camp[c_id].get(p_id, 0) + qty
                warehouse_assignments[w_id].append(entry)

        for (c_id, p_id), sf_var in shortfall.items():
            rem = int(round(sf_var.solution_value()))
            if rem > 0:
                unmet_demand[c_id][p_id] = rem

    total_requested = sum(sum(c.demands.values()) for c in camps)
    total_allocated = sum(item["quantity"] for item in allocation_plan)
    fill_rate = round((total_allocated / max(1, total_requested)) * 100.0, 2)

    return {
        "optimization_status": opt_status,
        "solver_name": "OR-Tools CBC Mixed-Integer Linear Solver",
        "objective_value": round(objective.Value(), 2) if status in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE) else 0.0,
        "allocation_plan": allocation_plan,
        "quantities_per_camp": dict(quantities_per_camp),
        "warehouse_assignments": dict(warehouse_assignments),
        "unmet_demand": dict(unmet_demand),
        "metrics": {
            "total_requested_units": total_requested,
            "total_allocated_units": total_allocated,
            "fill_rate_percent": fill_rate,
            "camps_covered": len(quantities_per_camp),
            "warehouses_utilized": len(warehouse_assignments),
        },
    }

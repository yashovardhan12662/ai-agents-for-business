"""Hyderabad, India Flood Emergency Demo Seed & Live Simulation Scenarios.

Canonical implementation lives in `backend/app/services/hyderabad_seed_data.py` so the
backend service builds standalone on Vercel; this module re-exports it for repo-root scripts.
"""

from pathlib import Path
import sys

_BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.services.hyderabad_seed_data import seed_hyderabad_demo, step_simulated_gps  # noqa: E402, F401

__all__ = ["seed_hyderabad_demo", "step_simulated_gps"]

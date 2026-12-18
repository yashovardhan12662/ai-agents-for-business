import os
from pathlib import Path
import sys

import pytest

# Ensure backend and repo root are on sys.path
BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_PATH = BACKEND_DIR / "test_resqgrid.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["SYNC_DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["GEMINI_API_KEY"] = ""
os.environ["USE_EXTERNAL_WEATHER_API"] = "false"
os.environ["USE_EXTERNAL_ROUTING_API"] = "false"
os.environ["USE_EXTERNAL_OSM_API"] = "false"
os.environ["USE_REDIS"] = "false"

from app.core.config import get_settings  # noqa: E402
from app.database.session import init_db, reset_engines, session_scope  # noqa: E402
from app.services.simulation_service import initialize_demo_data  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    get_settings.cache_clear()
    reset_engines()

    import asyncio

    async def _boot():
        await init_db()
        async with session_scope() as db:
            await initialize_demo_data(db)

    asyncio.run(_boot())
    yield
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except OSError:
            pass

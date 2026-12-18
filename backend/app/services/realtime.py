import asyncio
from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Set

from fastapi import WebSocket

from app.core.config import get_settings

logger = logging.getLogger("resqgrid.realtime")

ALLOWED_EVENT_TYPES: Set[str] = {
    "disaster.detected",
    "disaster.updated",
    "weather.alert",
    "demand.created",
    "shortage.detected",
    "supplier.matched",
    "inventory.updated",
    "allocation.completed",
    "route.updated",
    "vehicle.location.updated",
    "order.created",
    "order.approved",
    "delivery.started",
    "delivery.delayed",
    "delivery.completed",
    "agent.status.updated",
}


class RealtimeEventHub:
    """Manages live WebSocket clients and optional Redis Pub/Sub fan-out."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._locks: Dict[int, asyncio.Lock] = {}
        self._recent_events: List[Dict[str, Any]] = []
        self._redis_client = None

    def _get_lock(self) -> asyncio.Lock:
        loop_id = id(asyncio.get_running_loop())
        lock = self._locks.get(loop_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[loop_id] = lock
        return lock

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._get_lock():
            self._connections.add(websocket)
        # Send recent events snapshot on connect
        for evt in self._recent_events[-15:]:
            try:
                await websocket.send_json(evt)
            except Exception:
                break

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._get_lock():
            self._connections.discard(websocket)

    async def publish(self, event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if event_type not in ALLOWED_EVENT_TYPES:
            logger.warning("Unknown realtime event type emitted: %s", event_type)
        envelope = {
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        self._recent_events.append(envelope)
        if len(self._recent_events) > 200:
            self._recent_events = self._recent_events[-200:]

        # Optional Redis publish
        settings = get_settings()
        if settings.USE_REDIS:
            try:
                import redis.asyncio as aioredis

                if self._redis_client is None:
                    self._redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
                await self._redis_client.publish("resqgrid:events", json.dumps(envelope, default=str))
            except Exception as exc:
                logger.debug("Redis publish skipped/unavailable (%s); using in-process broadcast.", exc)

        async with self._get_lock():
            targets = list(self._connections)

        stale: List[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(envelope)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._get_lock():
                for ws in stale:
                    self._connections.discard(ws)
        return envelope

    def recent_events(self, limit: int = 40) -> List[Dict[str, Any]]:
        return list(self._recent_events[-limit:])


event_hub = RealtimeEventHub()

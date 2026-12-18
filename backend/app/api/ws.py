from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.realtime import event_hub

router = APIRouter(tags=["Realtime WebSocket"])


@router.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    await event_hub.connect(websocket)
    try:
        while True:
            # Keep connection alive and handle optional client pings
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        await event_hub.disconnect(websocket)
    except Exception:
        await event_hub.disconnect(websocket)

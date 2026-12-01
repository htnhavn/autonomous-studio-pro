"""Clean WebSocket bridge for studio timeline commands and health pings."""

from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


class ConnectionManager:
    """Manages active WebSocket studio frontend connections."""

    def __init__(self) -> None:
        self.active_connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections.discard(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        payload = json.dumps(message)
        dead: list[WebSocket] = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(payload)
            except Exception:
                dead.append(connection)
        for conn in dead:
            self.active_connections.discard(conn)


manager = ConnectionManager()


async def broadcast_command(command_dict: dict[str, Any]) -> None:
    """Broadcast a timeline command payload to all connected studio clients."""
    await manager.broadcast(
        {
            "type": "EXECUTE_COMMAND",
            "eventType": "EXECUTE_COMMAND",
            "command": command_dict,
            "timestampMs": int(time.time() * 1000),
        }
    )


@router.websocket("/ws/studio")
async def studio_websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket endpoint handling PING/PONG and EXECUTE_COMMAND / BATCH_COMMANDS broadcasts."""
    await manager.connect(websocket)
    try:
        while True:
            raw_text = await websocket.receive_text()
            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({"type": "ERROR", "error": "invalid_json"}))
                continue

            if not isinstance(data, dict):
                await websocket.send_text(json.dumps({"type": "ERROR", "error": "invalid_payload"}))
                continue

            msg_type = str(data.get("type") or data.get("eventType") or "").upper()

            if msg_type == "PING":
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "PONG",
                            "eventType": "PONG",
                            "timestampMs": int(time.time() * 1000),
                        }
                    )
                )
            elif msg_type == "EXECUTE_COMMAND":
                command = data.get("command")
                if not isinstance(command, dict):
                    await websocket.send_text(
                        json.dumps({"type": "ERROR", "error": "missing_command"})
                    )
                    continue
                await broadcast_command(command)
            elif msg_type == "BATCH_COMMANDS":
                commands = data.get("commands")
                if not isinstance(commands, list):
                    await websocket.send_text(
                        json.dumps({"type": "ERROR", "error": "missing_commands"})
                    )
                    continue
                await manager.broadcast(
                    {
                        "type": "BATCH_COMMANDS",
                        "eventType": "BATCH_COMMANDS",
                        "commands": commands,
                        "timestampMs": int(time.time() * 1000),
                    }
                )
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)

# services/api/routes/websocket.py
# WebSocket API routes
# Dependencies: fastapi, websockets, redis

import os
import json
import asyncio
import logging
from typing import Dict, Set
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
import structlog

logger = structlog.get_logger()

router = APIRouter()

# Connection manager
class ConnectionManager:
    """Manages WebSocket connections per project."""
    
    def __init__(self):
        self._connections: Dict[str, Set[WebSocket]] = {}
    
    async def connect(self, project_id: str, websocket: WebSocket):
        """Add a connection for a project."""
        await websocket.accept()
        
        if project_id not in self._connections:
            self._connections[project_id] = set()
        
        self._connections[project_id].add(websocket)
        logger.info("WebSocket connected", project_id=project_id, total=len(self._connections[project_id]))
    
    def disconnect(self, project_id: str, websocket: WebSocket):
        """Remove a connection for a project."""
        if project_id in self._connections:
            self._connections[project_id].discard(websocket)
            
            if not self._connections[project_id]:
                del self._connections[project_id]
            
            logger.info("WebSocket disconnected", project_id=project_id)
    
    async def send_to_project(self, project_id: str, message: dict):
        """Send a message to all connections for a project."""
        if project_id not in self._connections:
            return
        
        message["ts"] = int(datetime.utcnow().timestamp())
        
        disconnected = set()
        
        for websocket in self._connections[project_id]:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.add(websocket)
        
        # Clean up disconnected
        for ws in disconnected:
            self._connections[project_id].discard(ws)
    
    def get_connection_count(self, project_id: str) -> int:
        """Get connection count for a project."""
        return len(self._connections.get(project_id, set()))


manager = ConnectionManager()


@router.websocket("/ws/live/{project_id}")
async def websocket_live(
    websocket: WebSocket,
    project_id: str,
    token: str = Query(..., description="Bearer token for auth"),
):
    """
    WebSocket endpoint for real-time updates.
    
    Authenticates via token, then pushes:
    - metrics_update: summary metrics every 5 seconds
    - new_event: new LLM events as they arrive
    - alert_fired: when alerts trigger
    """
    # Simple token validation (in production, validate properly)
    if not token or len(token) < 10:
        await websocket.close(code=4001)
        return
    
    await manager.connect(project_id, websocket)
    
    try:
        # Start background tasks
        metrics_task = asyncio.create_task(_send_metrics_loop(project_id))
        
        # Keep connection alive and handle messages
        while True:
            data = await websocket.receive_text()
            # Handle any client messages if needed
            try:
                message = json.loads(data)
                logger.debug("Received WebSocket message", project_id=project_id, message=message)
            except json.JSONDecodeError:
                pass
        
    except WebSocketDisconnect:
        manager.disconnect(project_id, websocket)
    except Exception as e:
        logger.error("WebSocket error", error=str(e), error_type=type(e).__name__)
        manager.disconnect(project_id, websocket)
    finally:
        metrics_task.cancel() if 'metrics_task' in locals() else None


async def _send_metrics_loop(project_id: str):
    """Send metrics updates every 5 seconds."""
    from services.api.queries import clickhouse
    
    while True:
        try:
            # Get current timestamp
            now = int(datetime.utcnow().timestamp())
            start_ts = now - 3600  # Last hour
            
            # Get summary metrics
            summary = clickhouse.get_summary(
                project_id=project_id,
                start_ts=start_ts,
                end_ts=now,
            )
            
            # Send metrics update
            await manager.send_to_project(project_id, {
                "type": "metrics_update",
                "data": summary,
            })
            
            # Get recent events
            events = clickhouse.get_recent_events(project_id, limit=10)
            
            # Send new events
            for event in events:
                await manager.send_to_project(project_id, {
                    "type": "new_event",
                    "data": event,
                })
            
        except Exception as e:
            logger.error("Error sending metrics", error=str(e))
        
        await asyncio.sleep(5)


async def broadcast_alert(project_id: str, alert_data: dict):
    """Broadcast an alert to a project's connections."""
    await manager.send_to_project(project_id, {
        "type": "alert_fired",
        "data": alert_data,
    })

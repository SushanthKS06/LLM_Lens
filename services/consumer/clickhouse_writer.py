# services/consumer/clickhouse_writer.py
# ClickHouse batch writer with retry logic
# Dependencies: clickhouse-driver, structlog

import os
import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

from clickhouse_driver import Client
from clickhouse_driver.errors import Error as ClickHouseError
import structlog

logger = structlog.get_logger()


class ClickHouseWriter:
    """Batch writer for ClickHouse with retry logic."""
    
    def __init__(
        self,
        host: str = None,
        port: int = None,
        database: str = None,
        user: str = None,
        password: str = None,
        max_retries: int = 3,
        retry_delay: float = 1.0,
    ):
        self.host = host or os.getenv("CLICKHOUSE_HOST", "clickhouse")
        self.port = port or int(os.getenv("CLICKHOUSE_PORT", "9000"))
        self.database = database or os.getenv("CLICKHOUSE_DB", "llmlens")
        self.user = user or os.getenv("CLICKHOUSE_USER", "llmlens")
        self.password = password or os.getenv("CLICKHOUSE_PASSWORD", "llmlens")
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        
        self._client: Optional[Client] = None
        self._connect()
    
    def _connect(self):
        """Establish connection to ClickHouse."""
        try:
            self._client = Client(
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                connect_timeout=10,
                send_receive_timeout=30,
                settings={
                    "use_numpy": False,
                    "max_execution_time": 30,
                },
            )
            
            # Test connection
            self._client.execute("SELECT 1")
            
            logger.info(
                "Connected to ClickHouse",
                host=self.host,
                port=self.port,
                database=self.database,
            )
            
        except Exception as e:
            logger.error(
                "Failed to connect to ClickHouse",
                error=str(e),
                error_type=type(e).__name__,
            )
            raise
    
    async def insert_batch(self, events: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of events into ClickHouse.
        
        Args:
            events: List of event dictionaries
        
        Returns:
            Number of events inserted
        """
        if not events:
            return 0
        
        # Prepare rows for insertion
        rows = []
        for event in events:
            row = (
                event.get("event_id"),
                event.get("project_id"),
                event.get("model_name"),
                event.get("prompt_hash"),
                event.get("response_hash"),
                event.get("tokens_in", 0),
                event.get("tokens_out", 0),
                event.get("latency_ms", 0),
                event.get("cost_usd", 0.0),
                event.get("quality_score"),
                event.get("error_type"),
                event.get("user_id"),
                event.get("session_id"),
                event.get("cluster_id"),
                event.get("created_at"),
            )
            rows.append(row)
        
        # Insert with retry
        for attempt in range(self.max_retries):
            try:
                self._insert_rows(rows)
                logger.info(
                    "Batch inserted",
                    count=len(rows),
                    attempt=attempt + 1,
                )
                return len(rows)
                
            except ClickHouseError as e:
                logger.warning(
                    "ClickHouse insert error, retrying",
                    error=str(e),
                    attempt=attempt + 1,
                    count=len(rows),
                )
                
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (2 ** attempt))
                else:
                    logger.error(
                        "Failed to insert batch after all retries",
                        error=str(e),
                        count=len(rows),
                    )
                    raise
            
            except Exception as e:
                logger.error(
                    "Unexpected error inserting batch",
                    error=str(e),
                    error_type=type(e).__name__,
                    count=len(rows),
                )
                raise
    
    def _insert_rows(self, rows: List[tuple]):
        """Execute the actual insert."""
        query = """
            INSERT INTO llm_events (
                event_id, project_id, model_name, prompt_hash, response_hash,
                tokens_in, tokens_out, latency_ms, cost_usd, quality_score,
                error_type, user_id, session_id, cluster_id, created_at
            ) VALUES
        """
        
        self._client.execute(query, rows)
    
    def close(self):
        """Close the connection."""
        if self._client:
            self._client.disconnect()
            self._client = None
            logger.info("ClickHouse connection closed")
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

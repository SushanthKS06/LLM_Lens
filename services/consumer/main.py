# services/consumer/main.py
# Kafka consumer - reads events from Kafka, writes to ClickHouse
# Dependencies: confluent-kafka, clickhouse-driver, structlog

import os
import sys
import json
import logging
import signal
import time
from typing import List, Dict, Any, Optional

from confluent_kafka import Consumer, KafkaError, KafkaException
import structlog

from services.consumer.clickhouse_writer import ClickHouseWriter
from services.consumer.event_validator import validate_and_enrich

# Configure structured logging
structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
)

logger = structlog.get_logger()

# Configuration
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:29092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "llm.calls")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "llm-lens-consumer")

# Batch configuration
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "1000"))
BATCH_TIMEOUT_SECONDS = int(os.getenv("BATCH_TIMEOUT_SECONDS", "5"))

# Global state
_consumer: Optional[Consumer] = None
_writer: Optional[ClickHouseWriter] = None
_running = True


def _create_consumer() -> Consumer:
    """Create Kafka consumer."""
    config = {
        "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
        "group.id": KAFKA_GROUP_ID,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
        "auto.commit.interval.ms": 5000,
        "session.timeout.ms": 30000,
        "heartbeat.interval.ms": 10000,
        "max.poll.interval.ms": 300000,
        "fetch.min.bytes": 1,
        "fetch.wait.max.ms": 500,
    }
    
    return Consumer(config)


def _signal_handler(signum, frame):
    """Handle shutdown signals."""
    global _running
    logger.info("Received shutdown signal", signal=signum)
    _running = False


def _process_message(msg) -> Optional[Dict[str, Any]]:
    """Process a single Kafka message."""
    try:
        value = msg.value()
        if value is None:
            return None
        
        # Parse JSON
        event = json.loads(value.decode("utf-8"))
        
        # Validate and enrich
        validated = validate_and_enrich(event)
        
        return validated
        
    except json.JSONDecodeError as e:
        logger.error("Failed to decode message", error=str(e))
        return None
    except Exception as e:
        logger.error("Error processing message", error=str(e), error_type=type(e).__name__)
        return None


def _send_to_errors_topic(consumer: Consumer, event: Dict[str, Any], error: str):
    """Send failed event to llm.errors topic."""
    try:
        error_event = {
            **event,
            "error": error,
            "processed_at": time.time(),
        }
        
        # Produce to errors topic (simplified - in production use separate producer)
        logger.warning("Event failed processing", event_id=event.get("event_id"), error=error)
        
    except Exception as e:
        logger.error("Failed to send to errors topic", error=str(e))


async def _run_consumer():
    """Main consumer loop."""
    global _consumer, _writer, _running
    
    logger.info(
        "Starting consumer",
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        topic=KAFKA_TOPIC,
        group_id=KAFKA_GROUP_ID,
    )
    
    # Initialize ClickHouse writer
    _writer = ClickHouseWriter()
    
    # Initialize consumer
    _consumer = _create_consumer()
    _consumer.subscribe([KAFKA_TOPIC])
    
    # Batch accumulator
    batch: List[Dict[str, Any]] = []
    last_flush_time = time.time()
    
    logger.info("Consumer started, waiting for messages...")
    
    try:
        while _running:
            # Poll with timeout
            msg = _consumer.poll(timeout=1.0)
            
            if msg is None:
                # No message, check if we should flush
                if batch and (time.time() - last_flush_time) >= BATCH_TIMEOUT_SECONDS:
                    await _flush_batch(batch, _consumer)
                    batch = []
                    last_flush_time = time.time()
                continue
            
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    logger.debug("Reached end of partition", partition=msg.partition())
                else:
                    logger.error("Kafka error", error=str(msg.error()))
                continue
            
            # Process message
            event = _process_message(msg)
            
            if event:
                batch.append(event)
                
                # Flush if batch is full
                if len(batch) >= BATCH_SIZE:
                    await _flush_batch(batch, _consumer)
                    batch = []
                    last_flush_time = time.time()
            
            # Check for flush timeout
            if batch and (time.time() - last_flush_time) >= BATCH_TIMEOUT_SECONDS:
                await _flush_batch(batch, _consumer)
                batch = []
                last_flush_time = time.time()
    
    except KafkaException as e:
        logger.error("Kafka exception", error=str(e))
    except Exception as e:
        logger.error("Consumer error", error=str(e), error_type=type(e).__name__)
    finally:
        # Flush remaining batch
        if batch:
            logger.info("Flushing final batch", count=len(batch))
            await _flush_batch(batch, _consumer)
        
        # Close consumer
        if _consumer:
            _consumer.close()
        
        # Close writer
        if _writer:
            _writer.close()
        
        logger.info("Consumer stopped")


async def _flush_batch(batch: List[Dict[str, Any]], consumer: Consumer):
    """Flush a batch to ClickHouse."""
    if not batch:
        return
    
    logger.info("Flushing batch", count=len(batch))
    
    try:
        # Insert batch
        await _writer.insert_batch(batch)
        
        # Commit offsets
        consumer.commit(asynchronous=False)
        
        logger.info("Batch flushed successfully", count=len(batch))
        
    except Exception as e:
        logger.error(
            "Failed to flush batch",
            error=str(e),
            error_type=type(e).__name__,
            count=len(batch),
        )
        
        # Send failed events to errors topic
        for event in batch:
            _send_to_errors_topic(consumer, event, str(e))


def main():
    """Entry point."""
    # Setup signal handlers
    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)
    
    # Run consumer
    import asyncio
    asyncio.run(_run_consumer())


if __name__ == "__main__":
    main()

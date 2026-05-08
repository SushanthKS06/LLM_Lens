# services/ingestion/kafka_producer.py
# Kafka producer for publishing LLM events
# Dependencies: confluent-kafka, structlog

import os
import logging
from typing import Optional, Dict, Any
import json

from confluent_kafka import Producer, KafkaError
import structlog

logger = structlog.get_logger()

# Global producer instance
_producer: Optional[Producer] = None
_bootstrap_servers: str = ""


def _get_bootstrap_servers() -> str:
    """Get Kafka bootstrap servers from environment."""
    return os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:29092")


def _delivery_callback(err, msg):
    """Callback for message delivery reports."""
    if err is not None:
        logger.error(
            "Message delivery failed",
            error=str(err),
            topic=msg.topic(),
            partition=msg.partition(),
        )
    else:
        logger.debug(
            "Message delivered",
            topic=msg.topic(),
            partition=msg.partition(),
            offset=msg.offset(),
        )


def get_kafka_producer() -> Optional[Producer]:
    """Get or create the Kafka producer instance."""
    global _producer, _bootstrap_servers
    
    if _producer is None:
        _bootstrap_servers = _get_bootstrap_servers()
        
        config = {
            "bootstrap.servers": _bootstrap_servers,
            "client.id": "llm-lens-ingestion",
            "acks": "all",
            "retries": 3,
            "retry.backoff.ms": 1000,
            "linger.ms": 5,
            "batch.size": 16384,
            "compression.type": "lz4",
            "socket.timeout.ms": 30000,
            "request.timeout.ms": 30000,
        }
        
        try:
            _producer = Producer(config)
            logger.info("Kafka producer created", bootstrap_servers=_bootstrap_servers)
        except Exception as e:
            logger.error("Failed to create Kafka producer", error=str(e))
            raise
    
    return _producer


def close_producer():
    """Close the Kafka producer."""
    global _producer
    
    if _producer is not None:
        logger.info("Flushing and closing Kafka producer")
        _producer.flush(10000)
        _producer = None
        logger.info("Kafka producer closed")


async def send_event(topic: str, event: Dict[str, Any]) -> bool:
    """
    Send an event to a Kafka topic.
    
    Args:
        topic: Kafka topic name
        event: Event dictionary to send
    
    Returns:
        True if successful, False otherwise
    """
    producer = get_kafka_producer()
    
    if producer is None:
        logger.error("Kafka producer not available")
        return False
    
    try:
        # Serialize event to JSON
        value = json.dumps(event).encode("utf-8")
        
        # Use event_id as key for partitioning (ensures ordering per event)
        key = event.get("event_id", "").encode("utf-8")
        
        # Produce message
        producer.produce(
            topic=topic,
            key=key,
            value=value,
            callback=_delivery_callback,
        )
        
        # Trigger delivery callbacks
        producer.poll(0)
        
        logger.debug("Event sent to Kafka", topic=topic, event_id=event.get("event_id"))
        return True
        
    except Exception as e:
        logger.error(
            "Failed to send event to Kafka",
            topic=topic,
            error=str(e),
            error_type=type(e).__name__,
        )
        return False


async def send_batch(topic: str, events: list[Dict[str, Any]]) -> int:
    """
    Send a batch of events to a Kafka topic.
    
    Args:
        topic: Kafka topic name
        events: List of event dictionaries
    
    Returns:
        Number of events successfully queued
    """
    producer = get_kafka_producer()
    
    if producer is None:
        logger.error("Kafka producer not available")
        return 0
    
    sent_count = 0
    
    try:
        for event in events:
            value = json.dumps(event).encode("utf-8")
            key = event.get("event_id", "").encode("utf-8")
            
            producer.produce(
                topic=topic,
                key=key,
                value=value,
                callback=_delivery_callback,
            )
            sent_count += 1
        
        # Trigger delivery callbacks
        producer.poll(0)
        
        logger.info("Batch sent to Kafka", topic=topic, count=sent_count)
        return sent_count
        
    except Exception as e:
        logger.error(
            "Failed to send batch to Kafka",
            topic=topic,
            error=str(e),
            error_type=type(e).__name__,
        )
        return sent_count


def ensure_topics():
    """Ensure required Kafka topics exist."""
    from confluent_kafka.admin import AdminClient, NewTopic
    
    admin = AdminClient({"bootstrap.servers": _get_bootstrap_servers()})
    
    topics = [
        NewTopic("llm.calls", num_partitions=6, replication_factor=1),
        NewTopic("llm.errors", num_partitions=3, replication_factor=1),
        NewTopic("llm.feedback", num_partitions=3, replication_factor=1),
    ]
    
    try:
        fs = admin.create_topics(topics)
        for topic, f in fs.items():
            try:
                f.result()
                logger.info("Topic created", topic=topic)
            except Exception as e:
                if "already exists" in str(e):
                    logger.debug("Topic already exists", topic=topic)
                else:
                    logger.warning("Failed to create topic", topic=topic, error=str(e))
    except Exception as e:
        logger.warning("Failed to ensure topics", error=str(e))

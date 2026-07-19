import json
from kafka import KafkaProducer

_producer = None


def get_producer():
    global _producer
    if _producer is None:
        _producer = KafkaProducer(
            bootstrap_servers='localhost:9092',
            value_serializer=lambda v: json.dumps(v).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8'),
            acks='all',        # wait for broker confirmation — no silent event loss
            retries=5,
        )
    return _producer


def publish_notification_event(event_id, user_id, channel, payload):
    producer = get_producer()
    producer.send(
        topic='notification-events',
        key=str(user_id),          # ensures same-user events stay ordered (see design doc)
        value={
            'event_id': str(event_id),
            'channel': channel,
            'payload': payload,
        }
    )
    producer.flush()
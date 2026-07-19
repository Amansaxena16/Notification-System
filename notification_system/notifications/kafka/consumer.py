import json
from kafka import KafkaConsumer
from notifications.tasks import send_email_task, send_sms_task, send_push_task

TASK_MAP = {
    'email': send_email_task,
    'sms': send_sms_task,
    'push': send_push_task,
}


def run_consumer():
    consumer = KafkaConsumer(
        'notification-events',
        bootstrap_servers='localhost:9092',
        value_deserializer=lambda v: json.loads(v.decode('utf-8')),
        group_id='notification-workers',   # single group for now; split per-channel later if needed
        auto_offset_reset='earliest',
    )

    for message in consumer:
        data = message.value
        channel = data['channel']
        task = TASK_MAP.get(channel)
        if task:
            task.delay(
                event_id=data['event_id'],
                channel=channel,
                payload=data['payload'],
            )


if __name__ == '__main__':
    run_consumer()
import logging
import random

import redis
from celery import shared_task
from django.conf import settings

from notifications.models import NotificationDelivery

logger = logging.getLogger(__name__)

redis_client = redis.from_url(settings.REDIS_URL)


class ProviderError(Exception):
    pass


def fake_provider_send(channel, payload):
    """Pretend to call a 3rd-party provider. Fails ~30% of the time."""
    if random.random() < 0.3:
        raise ProviderError(f"{channel} provider timed out")
    return f"{channel}-provider-ref-{random.randint(1000, 9999)}"


def process_delivery(event_id, channel, payload):
    idempotency_key = f"{event_id}:{channel}"

    lock_key = f"lock:{idempotency_key}"
    lock_acquired = redis_client.set(lock_key, "processing", nx=True, ex=300)
    if not lock_acquired:
        logger.info(f"[{channel.upper()}] skipped event={event_id} — already being processed")
        return

    try:
        delivery = NotificationDelivery.objects.get(idempotency_key=idempotency_key)

        if delivery.status == 'delivered':
            logger.info(f"[{channel.upper()}] skipped event={event_id} — already delivered")
            return

        try:
            provider_ref_id = fake_provider_send(channel, payload)
            delivery.status = 'sent'
            delivery.provider_ref_id = provider_ref_id
            delivery.attempt_count += 1
            delivery.save()
            logger.info(f"[{channel.upper()}] sent event={event_id} ref={provider_ref_id}")
        except ProviderError as exc:
            delivery.status = 'failed'
            delivery.last_error = str(exc)
            delivery.attempt_count += 1
            delivery.save()
            logger.warning(f"[{channel.upper()}] failed event={event_id} error={exc}")
    finally:
        redis_client.delete(lock_key)


@shared_task
def send_email_task(event_id, channel, payload):
    process_delivery(event_id, channel, payload)


@shared_task
def send_sms_task(event_id, channel, payload):
    process_delivery(event_id, channel, payload)


@shared_task
def send_push_task(event_id, channel, payload):
    process_delivery(event_id, channel, payload)

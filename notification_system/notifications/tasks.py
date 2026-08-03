import logging
import random
import time

import redis
from celery import shared_task
from django.conf import settings

from notifications.models import NotificationDelivery

logger = logging.getLogger(__name__)

redis_client = redis.from_url(settings.REDIS_URL)

MAX_PER_SECOND = {
    'email': 10,
    'sms': 5,
    'push': 20,
}


class ProviderError(Exception):
    pass


def fake_provider_send(channel, payload):
    """Pretend to call a 3rd-party provider. Fails ~30% of the time."""
    if random.random() < 0.3:
        raise ProviderError(f"{channel} provider timed out")
    return f"{channel}-provider-ref-{random.randint(1000, 9999)}"


def check_rate_limit(channel):
    """Redis sliding window: only MAX_PER_SECOND[channel] sends allowed per second.
    If the limit is hit, wait for the window to reset instead of failing the task.
    """
    key = f"ratelimit:{channel}"
    limit = MAX_PER_SECOND.get(channel, 10)

    current = redis_client.incr(key)
    if current == 1:
        redis_client.expire(key, 1)

    if current > limit:
        logger.info(f"[{channel.upper()}] rate limit hit ({current}/{limit} per second) — waiting 1s")
        time.sleep(1)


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

        check_rate_limit(channel)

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
            raise  # let the calling task decide whether to retry
    finally:
        redis_client.delete(lock_key)


def mark_dead_letter(event_id, channel, exc):
    idempotency_key = f"{event_id}:{channel}"
    NotificationDelivery.objects.filter(idempotency_key=idempotency_key).update(
        status='dead_letter',
        last_error=str(exc),
    )
    logger.error(f"[{channel.upper()}] DEAD LETTER event={event_id} — gave up after all retries, "
                 f"needs manual investigation. error={exc}")


def _send_with_retry(task, event_id, channel, payload):
    try:
        process_delivery(event_id, channel, payload)
    except ProviderError as exc:
        if task.request.retries >= task.max_retries:
            mark_dead_letter(event_id, channel, exc)
            return
        backoff = min(2 ** task.request.retries * 10, 300)  # exponential, capped at 5 min
        logger.info(f"[{channel.upper()}] retrying event={event_id} in {backoff}s "
                    f"(attempt {task.request.retries + 1}/{task.max_retries})")
        raise task.retry(exc=exc, countdown=backoff)


@shared_task(bind=True, max_retries=5)
def send_email_task(self, event_id, channel, payload):
    _send_with_retry(self, event_id, channel, payload)


@shared_task(bind=True, max_retries=5)
def send_sms_task(self, event_id, channel, payload):
    _send_with_retry(self, event_id, channel, payload)


@shared_task(bind=True, max_retries=5)
def send_push_task(self, event_id, channel, payload):
    _send_with_retry(self, event_id, channel, payload)

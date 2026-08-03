import uuid

from django.db import IntegrityError, transaction
from django.test import TestCase

from notification_system.celery import app as celery_app

from . import tasks
from .models import NotificationDelivery, NotificationEvent


class IdempotencyTests(TestCase):
    def test_duplicate_delivery_for_same_event_and_channel_is_rejected(self):
        event = NotificationEvent.objects.create(
            event_type='order_shipped', user_id=uuid.uuid4(), payload={}
        )
        idempotency_key = f'{event.event_id}:email'
        NotificationDelivery.objects.create(
            event=event, channel='email', idempotency_key=idempotency_key
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NotificationDelivery.objects.create(
                    event=event, channel='email', idempotency_key=idempotency_key
                )

        self.assertEqual(
            NotificationDelivery.objects.filter(idempotency_key=idempotency_key).count(), 1
        )


class RetryAndDeadLetterTests(TestCase):
    def setUp(self):
        celery_app.conf.task_always_eager = True
        celery_app.conf.task_eager_propagates = False

    def test_failed_send_retries_then_goes_to_dead_letter(self):
        event = NotificationEvent.objects.create(
            event_type='order_shipped', user_id=uuid.uuid4(), payload={}
        )
        delivery = NotificationDelivery.objects.create(
            event=event, channel='sms', idempotency_key=f'{event.event_id}:sms'
        )

        original_send = tasks.fake_provider_send
        tasks.fake_provider_send = lambda channel, payload: (_ for _ in ()).throw(
            tasks.ProviderError('forced failure for test')
        )
        try:
            tasks.send_sms_task.delay(str(event.event_id), 'sms', event.payload)
        finally:
            tasks.fake_provider_send = original_send

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, 'dead_letter')
        self.assertEqual(delivery.attempt_count, 6)  # 1 initial attempt + 5 retries

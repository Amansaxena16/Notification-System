# notifications/management/commands/run_kafka_consumer.py
from django.core.management.base import BaseCommand
from notifications.kafka.consumer import run_consumer


class Command(BaseCommand):
    help = 'Runs the Kafka consumer that dispatches events to Celery tasks'

    def handle(self, *args, **options):
        self.stdout.write('Starting Kafka consumer...')
        run_consumer()
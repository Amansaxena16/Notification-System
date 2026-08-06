from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework import status
from django.db.models import Count
from django.shortcuts import get_object_or_404

from .models import NotificationEvent, NotificationDelivery
from .serializers import NotificationEventCreateSerializer, EventStatusSerializer
from .kafka.producer import publish_notification_event


class EventListPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class EventIngestView(ListAPIView):
    """GET: most recent events first, each with its per-channel delivery status.
    POST: ingest a new event and fan it out to the requested channels.
    """

    serializer_class = EventStatusSerializer
    pagination_class = EventListPagination

    def get_queryset(self):
        return (
            NotificationEvent.objects
            .prefetch_related('deliveries')
            .order_by('-created_at')
        )

    def post(self, request):
        serializer = NotificationEventCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        event = NotificationEvent.objects.create(
            event_type=data['event_type'],
            user_id=data['user_id'],
            payload=data['payload'],
        )

        for channel in data['channels']:
            idempotency_key = f"{event.event_id}:{channel}"
            NotificationDelivery.objects.create(
                event=event,
                channel=channel,
                idempotency_key=idempotency_key,
            )
            publish_notification_event(
                event_id=event.event_id,
                user_id=event.user_id,
                channel=channel,
                payload=event.payload,
            )

        return Response(
            {'event_id': str(event.event_id), 'status': 'queued'},
            status=status.HTTP_202_ACCEPTED
        )


class EventStatusView(APIView):
    def get(self, request, event_id):
        event = get_object_or_404(NotificationEvent, event_id=event_id)
        serializer = EventStatusSerializer(event)
        return Response(serializer.data)


class DeliveryStatsView(APIView):
    """Count of deliveries per channel, broken down by status."""

    def get(self, request):
        rows = (
            NotificationDelivery.objects
            .values('channel', 'status')
            .annotate(count=Count('delivery_id'))
        )

        stats = {}
        for row in rows:
            channel_stats = stats.setdefault(row['channel'], {})
            channel_stats[row['status']] = row['count']

        return Response(stats)
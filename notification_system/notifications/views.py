from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404

from .models import NotificationEvent, NotificationDelivery
from .serializers import NotificationEventCreateSerializer, EventStatusSerializer
from .kafka.producer import publish_notification_event


class EventIngestView(APIView):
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
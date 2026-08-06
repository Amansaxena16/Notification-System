from rest_framework import serializers
from .models import NotificationEvent, NotificationDelivery


class NotificationEventCreateSerializer(serializers.Serializer):
    event_type = serializers.CharField(max_length=100)
    user_id = serializers.UUIDField()
    channels = serializers.ListField(
        child=serializers.ChoiceField(choices=['email', 'sms', 'push'])
    )
    payload = serializers.JSONField()


class DeliveryStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationDelivery
        fields = ['channel', 'status', 'attempt_count']


class EventStatusSerializer(serializers.ModelSerializer):
    deliveries = DeliveryStatusSerializer(many=True, read_only=True)

    class Meta:
        model = NotificationEvent
        fields = ['event_id', 'event_type', 'user_id', 'created_at', 'deliveries']
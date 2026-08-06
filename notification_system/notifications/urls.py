# notifications/urls.py
from django.urls import path
from .views import EventIngestView, EventStatusView, DeliveryStatsView

urlpatterns = [
    path('events/', EventIngestView.as_view(), name='events'),
    path('events/<uuid:event_id>/', EventStatusView.as_view(), name='event-status'),
    path('stats/', DeliveryStatsView.as_view(), name='delivery-stats'),
]
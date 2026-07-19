# notification_system/urls.py
from django.urls import path, include

urlpatterns = [
    path('api/v1/', include('notifications.urls')),
]
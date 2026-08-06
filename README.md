# Multi-Channel Notification Fan-Out System

A backend service that accepts one business event (e.g. "order shipped") and reliably
delivers it across Email, SMS, and Push — even if a provider fails — without duplicate
sends, and with a full audit trail. See [`System_Design_Doc.md`](System_Design_Doc.md)
for the full design writeup and reasoning behind each decision.

## Architecture

```
Event Source (Order Service)
        │
        ▼
   Kafka Topic: notification-events
        │
   ┌────┼────┐
   ▼    ▼    ▼
 Email  SMS  Push        <- independent Celery workers
 Worker Worker Worker
   │    │    │
   ▼    ▼    ▼
 Email  SMS  Push
 Provider Provider Provider   <- 3rd-party APIs (SES/SMTP, Twilio/MSG91, FCM/APNs)
   │    │    │
   └────┼────┘
        ▼
  PostgreSQL: delivery_log
        │
        ▼
  Redis: dedup keys + rate limits + DLQ tracking
```

- **Kafka** decouples the API from the channel workers — if workers go down, events
  wait in Kafka instead of being lost.
- **Redis** holds the idempotency lock and rate-limit counters (fast, short-lived data).
- **Postgres** is the durable record of what was actually sent, to whom, and its status.

## Requirements

- Python 3.12+
- PostgreSQL (running locally, database `notification_db`)
- Redis (running locally on the default port)
- Kafka (running locally on the default port)

## Setup

1. Create and activate a virtual environment, then install dependencies:
   ```
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Start Postgres, Redis, and Kafka (however you normally run them locally —
   e.g. `docker run` per service, or your OS package manager).

3. Create the database and run migrations:
   ```
   createdb notification_db
   cd notification_system
   python manage.py migrate
   ```

4. Update `notification_system/settings.py` if your Postgres user/password differ
   from the defaults.

## Running the system

You need three processes running at the same time, each in its own terminal
(from inside `notification_system/`):

1. **Django API server**
   ```
   python manage.py runserver
   ```

2. **Celery worker** (sends the fake email/SMS/push and applies retries)
   ```
   celery -A notification_system worker --loglevel=info
   ```

3. **Kafka consumer** (reads events off Kafka and hands them to Celery)
   ```
   python manage.py run_kafka_consumer
   ```

## API

**Ingest an event**
```
POST /api/v1/events/
{
  "event_type": "order_shipped",
  "user_id": "uuid",
  "channels": ["email", "sms", "push"],
  "payload": { "order_id": "ORD1234" }
}
→ 202 { "event_id": "uuid", "status": "queued" }
```

**List recent events** (paginated, newest first, with nested per-channel delivery status)
```
GET /api/v1/events/?page=1&page_size=20
```

**Check delivery status for an event**
```
GET /api/v1/events/{event_id}/
```

**Delivery stats per channel**
```
GET /api/v1/stats/
→ { "email": { "sent": 12, "failed": 2 }, "sms": { "dead_letter": 1 }, ... }
```

## Tests

```
cd notification_system
python manage.py test notifications
```

## Status

See [`NEXT_STEPS.md`](NEXT_STEPS.md) for the build checklist and what's done so far.

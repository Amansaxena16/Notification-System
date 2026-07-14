# Multi-Channel Notification Fan-Out System
### System Design Document

---

## 1. Problem Statement

Build a backend service that accepts a single business event (e.g., "order shipped") and reliably delivers it across multiple notification channels — Email, SMS, and Push — even when individual channels fail, without duplicate sends, and with full delivery visibility.

**Core guarantees the system must provide:**
- At-least-once delivery per channel (never silently drop a notification)
- No duplicate sends on retry (idempotency)
- One channel's failure does not block or delay other channels
- Full audit trail of what was sent, to whom, when, and its final status

---

## 2. High-Level Architecture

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

**Why this shape:**
- **Kafka decouples** the event producer (Order Service) from consumers (channel workers). If all 3 channel workers go down, events aren't lost — they sit in Kafka until workers recover.
- **Per-channel workers** mean SMS provider downtime never delays email or push — this is the "fan-out" property.
- **Redis** handles fast, ephemeral concerns (dedup, rate limiting) that don't need to hit Postgres on every request.
- **Postgres** is the durable source of truth for "what actually happened," used for audits, customer support, and analytics.

---

## 3. Database Schema (PostgreSQL)

```sql
-- Core event table: one row per business event received
CREATE TABLE notification_events (
    event_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type      VARCHAR(100) NOT NULL,        -- e.g. 'order_shipped'
    user_id         UUID NOT NULL,
    payload         JSONB NOT NULL,                -- order_id, tracking_link, etc.
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per (event, channel) — this is what actually gets sent
CREATE TABLE notification_deliveries (
    delivery_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id        UUID NOT NULL REFERENCES notification_events(event_id),
    channel         VARCHAR(20) NOT NULL,          -- 'email' | 'sms' | 'push'
    idempotency_key VARCHAR(150) NOT NULL UNIQUE,  -- event_id + channel, enforced unique
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
                    -- pending -> sent -> delivered / failed -> dead_letter
    attempt_count   INT NOT NULL DEFAULT 0,
    last_error      TEXT,
    provider_ref_id VARCHAR(150),                  -- ID returned by SES/Twilio/FCM
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_deliveries_status ON notification_deliveries(status);
CREATE INDEX idx_deliveries_event  ON notification_deliveries(event_id);

-- Materialized view: per-channel delivery success rate (for an ops dashboard)
CREATE MATERIALIZED VIEW channel_delivery_stats AS
SELECT
    channel,
    date_trunc('hour', created_at) AS hour_bucket,
    COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_count,
    COUNT(*) FILTER (WHERE status = 'dead_letter') AS failed_count,
    COUNT(*) AS total_count
FROM notification_deliveries
GROUP BY channel, date_trunc('hour', created_at);
```

**Design decisions to defend in an interview:**
- `idempotency_key` has a **unique constraint** — this is what physically prevents double-sends at the database level, not just application logic.
- Splitting `notification_events` (the trigger) from `notification_deliveries` (the per-channel attempt) lets you add a 4th channel later without touching the event table.
- The materialized view exists so the ops dashboard doesn't run expensive aggregate queries on the live table on every page load — refreshed on a schedule (e.g., every 5 minutes via Celery Beat).

---

## 4. Kafka Topic Design

| Topic | Partitions | Key | Purpose |
|---|---|---|---|
| `notification-events` | 6 | `user_id` | Raw incoming events from Order Service |
| `notification-events-dlq` | 3 | `user_id` | Events that failed all retries, for manual inspection |

**Why partition by `user_id`:** Guarantees all events for the same user are processed in order (e.g., "order placed" is never processed after "order shipped" for the same user), while still allowing horizontal scaling across partitions for different users.

**Consumer groups:** One consumer group per channel (`email-workers`, `sms-workers`, `push-workers`) — this is what makes the fan-out work. Kafka delivers the same message to each consumer group independently, so each channel processes every event exactly once *from its own perspective*, regardless of what other channels do.

---

## 5. Idempotency & Retry Logic (the core interview topic)

This is the single most important part of the project to be able to explain clearly.

### The problem
A worker sends an SMS via Twilio, but the network times out *before* your server gets Twilio's success response. Your code sees this as "failed" and retries. Did the user just get 2 SMS messages?

### The solution: idempotency key
```python
idempotency_key = f"{event_id}:{channel}"  # e.g. "a1b2c3:sms"
```

Before attempting to send:
```python
# Step 1: Try to acquire the lock atomically in Redis
lock_acquired = redis.set(
    f"lock:{idempotency_key}",
    "processing",
    nx=True,       # only set if not already set
    ex=300         # auto-expire in 5 min in case worker crashes
)

if not lock_acquired:
    return  # another worker (or a retry) is already handling this

# Step 2: Check Postgres — has this actually already succeeded?
existing = db.query(
    "SELECT status FROM notification_deliveries WHERE idempotency_key = %s",
    [idempotency_key]
)
if existing and existing.status == "delivered":
    return  # already done, skip silently

# Step 3: Attempt the send
try:
    response = sms_provider.send(...)
    db.update_status(idempotency_key, "delivered", provider_ref_id=response.id)
except ProviderError as e:
    db.increment_attempt(idempotency_key, error=str(e))
    raise  # let Celery's retry mechanism handle it
```

### Retry strategy
```python
@celery_app.task(
    bind=True,
    max_retries=5,
    default_retry_delay=None
)
def send_sms_task(self, delivery_id):
    try:
        ...
    except ProviderError as exc:
        backoff = min(2 ** self.request.retries * 10, 300)  # exponential, capped at 5 min
        raise self.retry(exc=exc, countdown=backoff)
```

After **5 failed attempts**, the task is routed to the `notification-events-dlq` Kafka topic instead of retrying forever. A separate low-priority worker periodically inspects the DLQ so a human can investigate systemic provider issues (e.g., Twilio account suspended) rather than retrying against a dead provider indefinitely.

### Why this matters for interviews
This exact pattern — **lock in Redis + durable status in Postgres + capped exponential backoff + DLQ** — is the textbook answer to "how do you handle retries safely in a distributed system," which is one of the most common system design interview questions at the 2-4 year experience level.

---

## 6. API Contracts

### Ingest an event (called internally by other services, e.g. Order Service)
```
POST /api/v1/events

Request:
{
  "event_type": "order_shipped",
  "user_id": "uuid",
  "channels": ["email", "sms", "push"],
  "payload": {
    "order_id": "ORD1234",
    "tracking_link": "https://..."
  }
}

Response: 202 Accepted
{
  "event_id": "uuid",
  "status": "queued"
}
```
Returns `202` (not `200`) because the event is queued for async processing — the caller isn't waiting for actual delivery.

### Check delivery status (for customer support / debugging)
```
GET /api/v1/events/{event_id}/deliveries

Response: 200 OK
{
  "event_id": "uuid",
  "deliveries": [
    { "channel": "email", "status": "delivered", "attempt_count": 1 },
    { "channel": "sms",   "status": "dead_letter", "attempt_count": 5 },
    { "channel": "push",  "status": "delivered", "attempt_count": 1 }
  ]
}
```

### Rate limit check (internal, called by each worker before hitting a provider)
Uses Redis sliding window:
```python
key = f"ratelimit:{channel}:{provider_account_id}"
current = redis.incr(key)
if current == 1:
    redis.expire(key, 1)  # 1-second window
if current > MAX_PER_SECOND[channel]:
    raise RateLimitExceeded()
```

---

## 7. Failure Scenarios & How the System Handles Them

| Scenario | System behavior |
|---|---|
| SMS provider is down for 10 minutes | SMS tasks retry with backoff; email/push unaffected; after 5 attempts, moved to DLQ |
| Worker process crashes mid-send | Redis lock auto-expires after 5 min (`ex=300`); task is safely retried, idempotency check prevents duplicate |
| Same event published twice to Kafka (at-least-once delivery) | Unique constraint on `idempotency_key` in Postgres rejects the duplicate insert |
| Sudden spike: 50,000 events in 1 minute | Kafka buffers the backlog; workers scale horizontally by adding more consumers to the consumer group; rate limiter protects provider accounts from being banned for abuse |
| Provider returns success but response is lost before reaching worker | `provider_ref_id` stored on send lets you reconcile against the provider's own delivery logs later |

---

## 8. What This Project Demonstrates (Interview Talking Points)

When asked "walk me through a project," this is the structure to use:

1. **The problem**: "Naive notification code call breaks in production because providers fail, retries cause duplicates, and one slow channel shouldn't block others."
2. **The architecture decision**: "I used Kafka to decouple ingestion from delivery, with one consumer group per channel so failures are isolated."
3. **The hardest part you solved**: "Making retries safe — I used a Redis lock plus a database-level unique constraint on an idempotency key, so even if the same task runs twice, only one delivery happens."
4. **Scale reasoning**: "Partitioned Kafka by user_id to preserve per-user ordering while still scaling horizontally."
5. **Observability**: "Built a materialized view for delivery success rate per channel, so failures are visible before customers complain."

This lets you speak fluently about: **event-driven architecture, idempotency, exponential backoff, dead-letter queues, rate limiting, consumer groups, and database indexing/materialized views** — all core backend and system design topics at the 6-10 LPA range in India.

---

## 9. Suggested Build Order (2-3 week timeline)

1. **Week 1**: Postgres schema + FastAPI/Django ingest endpoint + basic Kafka producer
2. **Week 2**: Celery workers per channel + Redis idempotency lock + retry logic + DLQ handling
3. **Week 3**: Rate limiting + delivery status API + minimal dashboard (status table) + materialized view + README with architecture diagram

---

## 10. Tech Stack Summary

| Layer | Technology | Why |
|---|---|---|
| Event bus | Apache Kafka | Durable, ordered, decoupled fan-out |
| Task execution | Celery | You already know it; handles retries natively |
| Locking / rate limiting | Redis | Fast, atomic operations (`SETNX`, `INCR`) |
| Durable storage | PostgreSQL | ACID guarantees for idempotency + audit trail |
| API framework | FastAPI or Django REST | Your existing stack |
| Providers (mock for demo) | Fake/sandbox Email, SMS, Push APIs | No real cost, simulate failures on demand |

# Next Steps

Small steps, do them in order. Check one off, then move to the next.

## Step 1 — Create `notifications/tasks.py` ✅ done
- [x] Make the file `notification_system/notifications/tasks.py`
- [x] Add three Celery tasks: `send_email_task`, `send_sms_task`, `send_push_task`
- [x] For now, each task just prints/logs the payload (fake send) — no real provider yet
- [x] Run the consumer and confirm it no longer crashes on import

## Step 2 — Fake providers ✅ done
- [x] In each task, simulate a provider call (a function that randomly succeeds/fails)
- [x] On success: update the matching `NotificationDelivery` row to `sent`
- [x] On failure: update it to `failed` and save the error message

## Step 3 — Idempotency lock (Redis) ✅ done
- [x] Before sending, try `redis.set(lock_key, "processing", nx=True, ex=300)`
- [x] If lock not acquired, skip the send (someone else is already handling it)
- [x] Before sending, check Postgres: if status is already `delivered`, skip

## Step 4 — Retry with backoff ✅ done
- [x] Add `bind=True, max_retries=5` to each task
- [x] On failure, call `self.retry(exc=exc, countdown=backoff)` with exponential backoff
- [x] Test by making the fake provider fail on purpose and watch retries happen

## Step 5 — Dead letter handling ✅ done
- [x] After 5 failed attempts, set delivery status to `dead_letter`
- [x] Log it clearly so you can find dead-lettered deliveries later

## Step 6 — Rate limiting ✅ done
- [x] Before each provider call, check a Redis counter (`INCR` + `EXPIRE`)
- [x] If over the per-second limit, delay or reject the send

## Step 7 — Delivery stats view ✅ done
- [x] Add a simple endpoint or admin view showing count of delivered/failed per channel
- [ ] (Optional) turn it into the materialized view from the design doc later

## Step 8 — Tests ✅ done
- [x] Write one test: sending the same event twice does not create duplicate deliveries
- [x] Write one test: a failed send retries and eventually goes to `dead_letter`

## Step 9 — README ✅ done
- [x] Add setup instructions (how to run Kafka, Redis, Celery worker, Django server)
- [x] Paste in the architecture diagram from `System_Design_Doc.md`

---
Tip: after each step, run the consumer + a test event through the API and check the
`NotificationDelivery` rows in the DB (or `/api/v1/events/<id>/`) to see if it behaved
the way you expect, before moving to the next step.

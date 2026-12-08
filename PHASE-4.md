# Phase 4 — Notification Service

Extract into the existing repository. No schema or volume changes required.

```powershell
docker compose up -d --build --no-deps notification-service customer-service
docker compose restart nginx
Invoke-RestMethod http://localhost:8080/api/v1/health/notification | ConvertTo-Json -Depth 4
powershell -ExecutionPolicy Bypass -File .\scripts\test-notifications.ps1
```

The customer service rebuild adds the optional operator service issue command. Existing accounts, bills and queues remain intact. All three workers should show `connected`. The test expects events from earlier successful Phase 2 and Phase 3 tests for customer 1. The queue totals should decrease; check RabbitMQ Consumers and Mailpit. Email is delivered to the test SMTP server, SMS and push are simulated in the notification database; OTP still uses the separate Mailpit simulation.

```powershell
docker compose exec customer-service python -m app.notify_issue --customer 1 --description "Scheduled network maintenance may temporarily affect data services."
docker compose logs --tail 80 notification-service
```

## Demonstrate asynchronous isolation

```powershell
docker compose stop notification-service
docker compose exec customer-service python -m app.notify_issue --customer 1 --description "Demo: notification workers temporarily offline."
# Open RabbitMQ dashboard: each of the three queues should accumulate one new message.
# Verify billing and customer APIs still work; the notification API is temporarily unavailable.
docker compose start notification-service
# Queues should drain; verify Mailpit and GET /api/v1/notifications.
```

If NGINX returns 502 after container recreation, restart it to refresh upstream DNS. Never run `docker compose down -v` unless intentionally deleting the databases and broker data.

## Limitations

One process per service, one worker per queue. Mailpit is test SMTP, not public email delivery; SMS and push are persisted simulations. Three attempts per channel delivery are recorded; exhausted events go to the dead-letter queue. DB outages lead to reconnect/requeue, rather than discarding messages. Deduplication is best-effort and does not guarantee exactly-once email delivery across a crash or concurrent duplicate messages in a scaled deployment. Preferences, push tokens, transactional outbox, stale-reminder cancellation and production high availability are not implemented. API history does not expose recipients. Invalid payloads are dead-lettered without a history row. The existing table stores no per-event delivery error detail. 

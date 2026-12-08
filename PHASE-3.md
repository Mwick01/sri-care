# Phase 3: Billing and mock hosted checkout

Extract the update at the repository root. Keep `.env` and all existing volumes. Rebuild only the two changed services:

```powershell
docker compose up -d --build --no-deps billing-service mock-payment-gateway
docker compose restart nginx
docker compose ps -a
Invoke-RestMethod http://localhost:8080/api/v1/health/billing
```

Run `powershell -ExecutionPolicy Bypass -File .\scripts\test-billing.ps1`. This pays one outstanding demo bill after testing failure and cancellation. It uses the existing registered demo customer. The test calls the same hosted checkout POST routes as a browser, not a shortcut around transaction verification. To try manually, login and initiate using the API, open the returned checkout URL, and select a result. No card details or actual funds are used.

## Bill generation and reminders

Generate a bill for a new billing period (the customer must be active):

```powershell
docker compose exec billing-service python -m app.jobs generate --customer 1 --period 2026-12 --amount 1250.00 --due-days 3
docker compose exec billing-service python -m app.jobs reminders
```

If that period exists, choose another fictional period. Repeating the generation command does not duplicate the bill. To simulate a later date for a demonstration, use `reminders --offset-days 4`. This changes demo bill statuses and produces actual events, so use deliberately. The background scheduler checks every five minutes and at startup; on the first day of the month it generates a fictional bill for active customers already represented in billing records. The demo billing population is deliberately limited. It checks unpaid bills for reminders three days before the due date, on the due date (`bill.overdue` is the agreed routing key for the due-today alert), and from one day after the due date (disconnection warning). Missed reminders are not all replayed: only the currently applicable stage is produced. No real disconnection is performed. An already overdue seeded bill can produce a warning automatically at startup.

## Limits

- Mock gateway stores transactions in memory; do not recreate it while a checkout is pending. A pending payment whose gateway record is lost needs manual reconciliation in this prototype.
- Payment initiation and completion lock the bill row; the existing unique constraint prevents multiple active payments. Callback authentication uses the internal API key and the gateway is queried server-side before updating bill and payment in one database transaction.
- Business events are published after commit on a best-effort basis; no outbox/replay guarantee. Notification consumers are not implemented yet.
- Simulated bill amounts and due dates are not based on real usage; no actual card processing.
- The scheduler runs in the single Billing Service instance; a distributed scheduler would be needed for a scaled production deployment.

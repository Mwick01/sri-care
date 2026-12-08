# Phase 2 upgrade: Customer Service and mock provisioning

Extract this patch directly into the Phase 1 repository, allowing replacement of matching files. No schema migration or volume removal is needed. Existing .env and database credentials are not replaced.

Before using authentication, replace the default JWT_SECRET and INTERNAL_API_KEY in your existing .env with distinct random values. Leave MySQL and RabbitMQ credentials unchanged. If secrets were changed, recreate the other services as well so their environment matches (they remain infrastructure-only in Phase 2).

```powershell
docker compose up -d --build --no-deps customer-service mock-provisioning
docker compose restart nginx
docker compose ps -a
```

If secrets were changed: `docker compose up -d --no-build --no-deps billing-service notification-service mock-payment-gateway` followed by `docker compose restart nginx`.

Verify health: `Invoke-RestMethod http://localhost:8080/api/v1/health/customer`.

Run the interactive smoke test with a not-yet-registered seeded number:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test-customer.ps1
```

The script uses fictional demo credentials, changes the account password, and leaves it registered. If rerunning, use a different unregistered seeded number (`-Mobile 0770000002`) or log in directly. Use the latest Mailpit messages for the requested purpose. OTPs are sent only to the local Mailpit server, not a real mobile number.

## Current limitations
- Provisioning mock keeps state in process memory; restart clears its operation history. Unknown operations can be reconciled while the mock's history is available. The prototype does not charge actual service fees or allocate actual data/voice units. Repeat top-ups are treated as independent demo activations.
- Business-event publishing is best effort after database commit; a process/broker outage can lose an event. Notification workers are not implemented yet. Queues can accumulate events until the next phase.
- OTP request limits and attempt limits are implemented per existing customer and purpose; distributed IP/login throttling, real SMS and production TLS are not implemented. JWTs use a shared secret; customer token versions are checked on protected Customer endpoints. Other service checks will be added when those services are implemented.
- Local smoke tests covered authentication primitives, provisioning HTTP endpoints, and customer routes using a SQLite compatibility adapter and mocked SMTP/AMQP/REST. The actual MySQL/RabbitMQ/Docker integration still needs verification on your machine.

# Planned API and messaging contracts

Public API prefix: `/api/v1`. NGINX removes the prefix. Protected routes will use bearer JWTs and resource ownership checks.

| Service | Planned methods and routes |
|---|---|
| Customer | POST /auth/register/request-otp, /auth/register/verify-otp, /auth/register, /auth/login, /auth/password/forgot, /auth/password/reset, /auth/password/change |
| Customer | GET /customers/me, /services, /subscriptions; POST /services/{id}/activate, /services/{id}/deactivate |
| Billing | GET /bills/current, /bills/history, /bills/{id}, /payments/history, /payments/{id}; POST /payments/initiate, /payments/callback |
| Notification | GET /notifications |
| Provisioning (internal) | POST /provisioning/activate, /provisioning/deactivate; GET /provisioning/status/{id} |
| Payment mock | POST /gateway/transactions (internal); GET /gateway/transactions/{ref} (internal); GET and POST /gateway/checkout/{ref} (public via NGINX) |

Phase 2 implements the Customer and Provisioning business routes. Billing, payment and notification business routes remain planned.

Event envelope: `event_id` (UUID), `event_type`, `version` (1), `source`, `timestamp` (UTC ISO-8601), `customer_id` and `data` (object). RabbitMQ topic exchange `sricare.events`. Queues `email.queue`, `sms.queue`, `push.queue`; email excludes activation/deactivation events. Dead-letter exchange `sricare.dlx` routes to `notifications.dead`. OTPs are not published to the shared business exchange. Customer service publishes persistent messages with publisher confirms and bounded connection timeouts after committing service changes. Consumer implementation and retry behavior remain planned.

## Phase 2 payloads

- OTP request: `mobile_number`. OTP verification: `mobile_number`, `otp` (six-character string). Registration verification returns `verification_token`.
- Registration: `mobile_number`, `verification_token`, `password`. Login: `mobile_number`, `password`. Password reset: `mobile_number`, `otp`, `new_password`. Password change: `current_password`, `new_password` (authenticated).
- JWT: HS256, issuer `sri-care`, audience `sri-care-api`, customer ID as string `sub`, session version `ver`, `iat`, `exp`. Other services must validate the token and check session version via the private Customer API.
- Internal `GET /internal/customers/{cid}` requires `X-Internal-API-Key`. Internal `GET /internal/session` requires that header plus bearer JWT. Neither is exposed by NGINX.
- `POST /subscriptions/{subscription_id}/reconcile` checks an unconfirmed provisioning request.
- OTP simulated SMS is sent directly to Mailpit using a fictional `@sms.example.test` address, never via shared events.

## Phase 3 billing and payment payloads

- Billing routes now implemented. `GET /bills/current` returns latest bill or null; history returns all owned bills, latest first. Monetary values may be serialized as decimal strings.
- `POST /payments/initiate` accepts `{ "bill_id": 3 }`; returns `payment_id`, `transaction_ref`, `status`, `amount`, `checkout_url`. A pending attempt is reused. Paid bills return 409.
- Mock gateway transaction creation accepts `transaction_ref`, `amount` (decimal string), `currency` (`LKR`). Creation and verification require `X-Internal-API-Key`.
- Hosted checkout GET and POST use `/gateway/checkout/{gateway_ref}`. POST takes query parameter `outcome=SUCCESS|FAILED|CANCELLED`. Terminal results cannot change. Checkout is fictional and collects no card data.
- Callback accepts `gateway_ref`, requires the internal key, and independently queries the mock gateway. Status lookup reconciles a pending transaction if callback delivery was interrupted. All customer billing/payment reads validate the JWT and current session via the Customer Service.
- Payment success event data includes `bill_id`, `amount`, `currency`, `transaction_ref`. Bill generation and reminder data include `bill_id`, `amount`, `currency`, `due_date`. Reminder data also has `days_past_due` (negative before due date).
- Operator-only billing jobs run using `python -m app.jobs` inside the billing container; no public administrative endpoint. See PHASE-3.md.

## Phase 4 notifications

- `GET /notifications?limit=100` (1–500) returns a JSON list of owned notification records: `notification_id`, `event_id`, `event_type`, `channel`, `message`, `status`, `attempts`, `created_at`, `sent_at`. The service verifies JWT and session using the same mechanism as Billing. Recipient addresses are not returned to clients.
- Three separate consumer threads and AMQP connections (one per queue) use manual acknowledgements and prefetch 1. Transient delivery errors are retried up to three attempts, persisted in the service database. Exhausted or malformed messages are rejected to the configured dead-letter queue. On database failure the connection closes and unacknowledged messages are requeued; workers reconnect.
- The unique `(event_id, channel)` constraint and terminal-status checks suppress normal redeliveries in the single-instance prototype. SMTP and database commit are not atomic; a crash after sending but before recording success can result in duplicate email. No exactly-once guarantee or production multi-instance delivery claim is made.
- Email uses Mailpit SMTP. SMS and push are simulated by successful persisted delivery records; history is the local push inbox. Missing email/mobile or unknown customer records are SKIPPED. Channel preferences and external push tokens are not modeled.
- `python -m app.notify_issue --customer 1 --description "Demo network maintenance"` inside Customer Service publishes a `service.issue` event with `data.description`. Not a public API.
- Health endpoint reports each worker's connection status separately from DB health. Best-effort messages can be lost during publisher failures; queued reminders may become stale after payment, so wording directs customers to check current status.

## Phase 5 web client

React uses same-origin `/api/v1` requests through NGINX, with JWT bearer authentication. The tab's sessionStorage retains the JWT and selected screen across the hosted checkout navigation; logout clears both. The checkout route stays on the NGINX gateway, and returning from checkout reloads owned bills and payments. Pending payment status and unconfirmed provisioning operations can be reconciled via the existing endpoints. No new service endpoints were added.

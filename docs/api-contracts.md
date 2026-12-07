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

Phase 1 exposes only health checks. All business routes are planned, not functional yet.

Event envelope: `event_id` (UUID), `event_type`, `version` (1), `source`, `timestamp` (UTC ISO-8601), `customer_id` and `data` (object). RabbitMQ topic exchange `sricare.events`. Queues `email.queue`, `sms.queue`, `push.queue`; email excludes activation/deactivation events. Dead-letter exchange `sricare.dlx` routes to `notifications.dead`. OTPs are not published to the shared business exchange. Consumer implementation, acknowledgements, persistent messages and bounded retry behavior will be implemented in a later phase.

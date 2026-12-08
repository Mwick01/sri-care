# Sri-Care: agreed prototype assumptions

- Existing customers are seeded; one portal account per mobile subscription. Mobile OTP is simulated and will expire after five minutes, with attempt and resend limits.
- Monthly bills have due dates (the assignment mentions pre-paid billing; this prototype interprets the payment/disconnection scenario as monthly due-date billing). Bills use LKR; full payment only.
- The external provisioning and hosted payment gateway are independent REST mocks. The payment mock models a hosted checkout, not a real OnePay API integration.
- Telecom subscriptions support activation/deactivation; data top-ups are consumable one-time operations. Catalogue prices are fictional.
- Email uses local Mailpit; SMS and push will be simulated. Notifications are best effort and independent of primary operations.
- Reminders at three days before, on the due date, and a disconnection warning one day after; no automatic network disconnection in prototype.
- WebSocket chat and native mobile clients are architectural proposals only.
- Local Docker Compose deployment uses one MySQL server with separate schemas and users; production HTTPS, replication and high availability are future work.

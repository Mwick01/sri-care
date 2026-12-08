# Phase 5 — React web portal

This patch adds a React frontend, not a new backend. The existing NGINX service mounts the compiled frontend assets from `frontend/dist`. Extract over Phase 4. No `.env` or database changes. The mount change requires recreating only NGINX (not simply restarting it).

## Start (PowerShell, repository root)

```powershell
node --version
npm.cmd --version
cd frontend
npm.cmd install
npm.cmd run build
cd ..
docker compose config --quiet
docker compose up -d --no-deps --force-recreate nginx
```

Open http://localhost:8080. Use existing demo user `0770000001` and the demo password established in Phase 2. If you need a new account, use the unregistered second active customer `0770000002` (if not already registered). OTPs are sent to Mailpit at http://localhost:8025. Keep test credentials local.

## Manual acceptance test

1. Open portal in a fresh tab. Sign in with the existing demo account. Check name, latest bill, mobile number and recent notifications.
2. Open Services. Activate International Roaming and verify ACTIVE. Deactivate and verify INACTIVE. Open Notifications and refresh until SMS/PUSH events appear.
3. Open Bills & payments. Choose the unpaid December bill (created in Phase 3). Simulate failed payment, return to Sri-Care, verify unpaid bill and FAILED history. Repeat for cancellation, then success. Verify PAID and SUCCESS. If a callback was interrupted, use Check status in payment history to reconcile.
4. Open Notifications and filter by channel. Check Mailpit for payment confirmation. SMS and push are only simulated delivery records.
5. Open My account. Change password, sign in with the new password, then optionally restore the demo password. Use the forgot-password flow to test OTP recovery. Test registration with a different unregistered customer.
6. Resize to a narrow viewport and check navigation, forms and scrollable tables. Sign out, ensure protected content is no longer visible.
7. Verify the RabbitMQ queues drain after worker restart. Take screenshots of the portal and both queue states for the report.

If no unpaid bill remains, generate a bill for a different unused period using the existing `app.jobs generate` command (see PHASE-3.md). The latest month is determined by the backend, not by the UI. No automatic database resets.

## Notes

- The frontend only uses existing public routes. No access to internal APIs, RabbitMQ or databases.
- Session storage persists within the tab across checkout navigation; sign-out removes the token. Password changes revoke existing tokens via the backend.
- Service top-ups are simulated activations. Actual usage rating/charges are not calculated.
- Chat remains architecture-only. No native mobile app is implemented.
- Validation in the authoring environment: JSX and JavaScript transpilation syntax checks and Compose YAML parsing. npm registry access and Docker runtime were unavailable, so actual npm build, browser rendering and full integration must be checked on the local machine.

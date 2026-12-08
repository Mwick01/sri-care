# Sri-Care customer portal

React 18 + Vite, plain responsive CSS, same-origin JSON REST requests via NGINX. Node.js 22 LTS recommended (Vite 6 also supports suitable Node 18/20 versions).

From the repository root in PowerShell:

```powershell
cd frontend
npm.cmd install
npm.cmd run build
cd ..
docker compose config --quiet
docker compose up -d --no-deps --force-recreate nginx
```

Open http://localhost:8080. The existing NGINX image serves `frontend/dist` and continues routing `/api/v1` and `/gateway/checkout/` as before. Rebuild the frontend after source edits. No backend image rebuild or database reset is needed. Commit the npm-generated `package-lock.json` but not `node_modules` or `dist`.

Development only: `npm.cmd run dev` proxies `/api` and `/gateway` to port 8080. Use the NGINX-served build for the full payment checkout and return flow. If using a custom gateway port, adjust the development proxy target and open the configured gateway port instead.

JWT access tokens are stored in sessionStorage (per browser tab) so the customer stays signed in when returning from mock checkout. This is a local prototype; production should use HTTPS and hardened token storage/session design. No JWT or payment details are stored in the source.

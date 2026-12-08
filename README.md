# Sri-Care — Phase 1 infrastructure starter

This is the first implementation phase of the CSC 4222 prototype. It is **not** a complete customer-care application yet.

## Prerequisites

Docker Desktop or Docker Engine with the Docker Compose v2 plugin. Start Docker before running the commands. No local Python, Node.js or MySQL installation is required for this phase.

## Start

Copy these files into the root of the cloned repository (including dotfiles). If you have an existing README or .gitignore, merge it rather than overwriting your changes.

Windows PowerShell: `Copy-Item .env.example .env`

macOS/Linux/Git Bash: `cp .env.example .env`

Use the example credentials only on a local machine, or replace them in `.env`. Database app passwords must satisfy the restrictions in `database/03-users.sh`. Never commit `.env`.

```sh
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
docker compose logs rabbitmq-init
```

The `rabbitmq-init` one-shot container is expected to exit with code 0. MySQL and the five FastAPI containers should become healthy. NGINX and Mailpit should be running.

## Verify

Open http://localhost:8080/ for the local gateway health page (or your configured port). Use its five health links; the three database-backed services report `database: connected`. Business endpoints are intentionally not implemented.

Open http://localhost:15672/ for RabbitMQ management (credentials from `.env`). Under Queues and Streams, verify `email.queue`, `sms.queue`, `push.queue`, and `notifications.dead` exist. Exchange `sricare.events` is a topic exchange. No consumers yet.

Open http://localhost:8025/ for Mailpit; the mailbox should initially be empty.

Inspect database seed records (password prompted; use CUSTOMER_DB_PASSWORD):

```sh
docker compose exec mysql mysql -u customer_app -p customer_db -e "SELECT customer_id, full_name, mobile_number FROM customers;"
```

Check billing seed records (use BILLING_DB_PASSWORD):

```sh
docker compose exec mysql mysql -u billing_app -p billing_db -e "SELECT bill_id, customer_id, amount, status FROM bills;"
```

The three mobile numbers and emails are fictional local test identifiers. No portal accounts exist yet.

## Stop and troubleshoot

`docker compose down` stops containers and preserves data. `docker compose logs --tail=100 mysql rabbitmq nginx` shows infrastructure logs. MySQL initialization scripts only execute when the data volume is empty. If you change a database password or schema during early development, `docker compose down -v` followed by `docker compose up -d --build` reinitializes **and permanently deletes all existing local database and broker data**. Never use this reset on data you need to keep.

Only gateway, RabbitMQ dashboard and Mailpit dashboard ports are published and bind to localhost. A development React frontend is not included yet. NGINX uses static upstream names resolved via Docker DNS at startup; restart it if an upstream container IP changes. Service health checks verify DB connectivity, not complete business readiness. Image tags are major/stable/latest rather than digest-pinned for local development. Docker runtime verification is required on your machine.

Next phase: implement Customer Service registration/login/password flows, including separate OTP delivery simulation and authorization.

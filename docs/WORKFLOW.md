# CRM Multi-Stack Workflow & Verification Log

Workspace: `/home/manju/Downloads/VINTEN PROJECT/CRM/`

Last updated: **30 December 2026**

---

## 1. Short Workflow Summary (All 5 Stacks)

**Pre-flight:** Cleared all 30 pre-existing Docker containers, 11 unused networks, and 27 volumes (`3.308GB` reclaimed) and confirmed an empty state (`docker ps -a`, `docker volume ls`, only built-in `bridge`/`host`/`none` networks). Checked host listening ports (`53`, `631`, `3306`, `6379`, `6463`, `8080`, `18084`, `41841`), cloned all 5 repositories (`--depth 1`), assigned non-overlapping host ports (`8100`–`8500`), and brought up **one stack at a time** (stopping each with `down` without `-v` before starting the next so memory stayed safe on 14 GiB RAM).

1. **`activepieces`** (`-p activepieces`, `http://localhost:8100`)
   - Configured `activepieces/.env` and `activepieces/docker-compose.override.yml` (`8100:80`, worker `replicas: 1`).
   - Started `postgres`, `redis`, `app`, `worker`; verified `/` (`200`) and `/api/v1/health` (`200`); signed up `admin@vinten-demo.com` and seeded 10 flows via `POST /api/v1/flows`; stopped stack.
2. **`chatwoot`** (`-p chatwoot`, `http://127.0.0.1:8200`)
   - Configured `chatwoot/.env` and `chatwoot/docker-compose.production.override.yml` (`127.0.0.1:8200:3000`, cleared DB/Redis host ports, disabled `base` anchor service).
   - Started `postgres` + `redis`, ran `bundle exec rails db:chatwoot_prepare`, started `rails` + `sidekiq`; verified `/api` (`200`) and `/` (`302`); bootstrapped account `1` + SuperAdmin + API token via `rails runner`, seeded 10 contacts via `POST /api/v1/accounts/1/contacts`; stopped stack.
3. **`InvenTree`** (`-p inventree`, `http://localhost:8300`, HTTPS `8343`)
   - Configured `InvenTree/contrib/container/.env` (`INVENTREE_HTTP_PORT=8300`, `INVENTREE_SITE_URL="http://localhost:8300"`, `INVENTREE_TRUSTED_ORIGINS`, admin account) and `InvenTree/contrib/container/docker-compose.override.yml` (`8300:8300`, `8343:443`).
   - Started all 5 containers (`inventree-db`, `inventree-cache`, `inventree-server`, `inventree-worker`, `inventree-proxy`); verified `/api/system/health/` (`200`) and `/` (`302`); fetched API token, created category `Electronic Components` (`id=1`), seeded 10 parts via `POST /api/part/`; stopped stack.
4. **`invoiceninja`** (`-p invoiceninja`, `http://localhost:8400`)
   - Added `invoiceninja/.env`, `invoiceninja/nginx.conf`, and `invoiceninja/docker-compose.yml` (`mariadb:11`, `redis:7-alpine`, `invoiceninja/invoiceninja:5`, `nginx:alpine`).
   - Started stack; verified `/` (`200`); logged in via `POST /api/v1/login` and seeded 10 clients via `POST /api/v1/clients`; stopped stack.
5. **`twenty`** (`-p twenty`, `http://localhost:8500`)
   - Configured `twenty/packages/twenty-docker/.env` and `twenty/packages/twenty-docker/docker-compose.override.yml` (`8500:3000`).
   - Started `db`, `redis`, `server`, and (after `server` completed first-boot migrations) `worker`; verified `/healthz` (`200`) and `/` (`200`); ran GraphQL signup + workspace creation/activation on `/metadata`, seeded 10 companies via `POST /rest/companies`; stopped stack.

---

## 2. Exact Test & Seed Outputs

| Stack | Endpoint Checks | Exact Script Summary Output | Seeded | Total in App |
|---|---|---|---|---|
| **activepieces** (`0.95.0`) | `GET /` -> `200`<br>`GET /api/v1/health` -> `200 {"status":"Healthy"}` | `Health: HTTP 200 -> {'status': 'Healthy'}`<br>`Authenticated: email=admin@vinten-demo.com, projectId=H4mwWlIcJ9mEYNhihkrDX`<br>`Existing flows: 0`<br>`Summary: created=10, total_flows=10` | 10 flows | **10** |
| **chatwoot** (`4.21.0`) | `GET /` -> `302`<br>`GET /api` -> `200 {'version': '4.21.0', 'queue_services': 'ok', 'data_services': 'ok', ...}` | `Health /api: HTTP 200 -> {'version': '4.21.0', 'timestamp': '2026-12-29 09:27:40', 'queue_services': 'ok', 'data_services': 'ok', 'mobile_app': {'min_version': {'ios': None, 'android': None}}}`<br>`Authenticated: account_id=1, email=admin@vinten-demo.com`<br>`Existing contacts: 0`<br>`Summary: created=10, total_contacts=10` | 10 contacts | **10** |
| **InvenTree** (`stable`) | `GET /` -> `302`<br>`GET /api/system/health/` -> `200 {'status': 'ok'}` | `Health: HTTP 200 -> {'status': 'ok'}`<br>`Authenticated: user=admin`<br>`Using category id=1`<br>`Existing parts: 0`<br>`Summary: created=10, total_parts=10` | 10 parts | **10** |
| **invoiceninja** (`5` / `5.14.2`) | `GET /` -> `502`, `502`, then `200` | `Authenticated: email=admin@example.com`<br>`Existing clients: 0`<br>`Summary: created=10, total_clients=10` | 10 clients | **10** |
| **twenty** (`v2.75.3`) | `GET /` -> `200`<br>`GET /healthz` -> `200 {"status":"ok","info":{},"error":{},"details":{}}` | `Health /healthz: HTTP 200 -> {'status': 'ok', 'info': {}, 'error': {}, 'details': {}}`<br>`Workspace status: {'id': '84fb9e75-4db0-4c5b-8397-b7b5060fe55a', 'activationStatus': 'ACTIVE'}`<br>`Existing companies: 5`<br>`Summary: created=10, total_companies=15` | 10 companies | **15** (10 + 5 built-in demo) |

*(Note: Upstream repository unit/e2e test suites were not run; verification covered container health, HTTP endpoints, API record creation, and GET count read-backs.)*

---

## 3. Errors Hit & How They Were Fixed

1. **Host port & resource conflicts in upstream Compose files**
   - *Issue:* Activepieces defaulted to host port `8080` (already bound by host `rust-invoicing`) and `worker` `replicas: 5` (excessive for 14 GiB RAM). Chatwoot exposed `127.0.0.1:6379:6379` (colliding with host Redis) and `5432:5432`, plus defined an unprofiled `base` service.
   - *Fix:* Added `activepieces/docker-compose.override.yml` (`ports: !override ["8100:80"]`, `replicas: 1`) and `chatwoot/docker-compose.production.override.yml` (`base` set to `profiles: ["disabled"]`, `rails` `127.0.0.1:8200:3000`, `postgres`/`redis` `ports: !override []`).
2. **InvenTree Caddy non-standard port mismatch**
   - *Issue:* Setting `INVENTREE_SITE_URL="http://localhost:8300"` causes upstream `Caddyfile` to listen on container port `8300` instead of `80`.
   - *Fix:* Added `InvenTree/contrib/container/docker-compose.override.yml` mapping `${INVENTREE_HTTP_PORT:-8300}:8300` (and `${INVENTREE_HTTPS_PORT:-8343}:443`) and added `INVENTREE_TRUSTED_ORIGINS` to `.env`.
3. **Invoice Ninja missing top-level Compose file & initial `502`**
   - *Issue:* The cloned `invoiceninja/invoiceninja` repository has no top-level `docker-compose.yml`. Additionally, the first two HTTP probes (`/` -> `502`) hit Nginx before `php-fpm` and initial account creation finished.
   - *Fix:* Created `invoiceninja/docker-compose.yml` (`mariadb:11`, `redis:7-alpine`, `invoiceninja/invoiceninja:5`, `nginx:alpine`) and `invoiceninja/nginx.conf`, and polled until attempt 3 returned `200`.
4. **Chatwoot `db:chatwoot_prepare` pre-migration log error**
   - *Issue:* `db:chatwoot_prepare` logged `PG::UndefinedTable: ERROR: relation "installation_configs" does not exist` during boot before migrations ran.
   - *Fix:* Benign first-run boot message; the command continued running migrations and exited `0`.
5. **Twenty initial boot healthcheck timeout (`108.5s`)**
   - *Issue:* `docker compose up -d` exited `1` with `dependency failed to start: container twenty-server-1 is unhealthy` (`twenty-worker-1` skipped) because initial DB migrations took ~112s (just past the 20×5s healthcheck window).
   - *Fix:* Confirmed `twenty-server-1` reached `(healthy)` seconds later in `docker ps -a`, then ran `docker compose ... up -d worker`.
6. **Twenty GraphQL introspection disabled & `company` schema mismatch (`v2.75.3`)**
   - *Issue 1:* Introspecting `/metadata` returned no `data` field (`KeyError: 'data'`) because introspection is disabled in production; an inline `python3 -c` snippet also hit a `SyntaxError` from backslashes inside an f-string.
   - *Fix 1:* Inspected `twenty/packages/twenty-server/src/engine/core-modules/auth/` DTOs/resolvers directly in source to build the GraphQL auth/workspace bootstrap flow.
   - *Issue 2:* First `seed_twenty.py` run failed with `HTTP 400` (`Object company doesn't have any "employees" field.`).
   - *Fix 2:* Queried `GET /rest/companies?limit=1` to verify the live schema (`annualRevenue` instead of `annualRecurringRevenue`, no `employees` field), updated `scripts/payloads/twenty_companies.json`, and re-ran `scripts/seed_twenty.py` (`created=10, total_companies=15`).

---

## 4. Start / Stop Commands (Without `-v`) & Seed Commands

Run from `/home/manju/Downloads/VINTEN PROJECT/CRM/` (start **one stack at a time**; stopping with `down` **without `-v`** preserves all seeded DB/storage volumes):

### Activepieces (`http://localhost:8100`)
```bash
docker compose -p activepieces -f activepieces/docker-compose.yml -f activepieces/docker-compose.override.yml --env-file activepieces/.env up -d
python3 scripts/seed_activepieces.py
docker compose -p activepieces -f activepieces/docker-compose.yml -f activepieces/docker-compose.override.yml --env-file activepieces/.env down
```

### Chatwoot (`http://127.0.0.1:8200`)
```bash
docker compose -p chatwoot -f chatwoot/docker-compose.production.yaml -f chatwoot/docker-compose.production.override.yml --env-file chatwoot/.env up -d
python3 scripts/seed_chatwoot.py
docker compose -p chatwoot -f chatwoot/docker-compose.production.yaml -f chatwoot/docker-compose.production.override.yml --env-file chatwoot/.env down
```

### InvenTree (`http://localhost:8300`)
```bash
docker compose -p inventree -f InvenTree/contrib/container/docker-compose.yml -f InvenTree/contrib/container/docker-compose.override.yml --env-file InvenTree/contrib/container/.env up -d
python3 scripts/seed_inventree.py
docker compose -p inventree -f InvenTree/contrib/container/docker-compose.yml -f InvenTree/contrib/container/docker-compose.override.yml --env-file InvenTree/contrib/container/.env down
```

### Invoice Ninja (`http://localhost:8400`)
```bash
docker compose -p invoiceninja -f invoiceninja/docker-compose.yml --env-file invoiceninja/.env up -d
python3 scripts/seed_invoiceninja.py
docker compose -p invoiceninja -f invoiceninja/docker-compose.yml --env-file invoiceninja/.env down
```

### Twenty (`http://localhost:8500`)
```bash
docker compose -p twenty -f twenty/packages/twenty-docker/docker-compose.yml -f twenty/packages/twenty-docker/docker-compose.override.yml --env-file twenty/packages/twenty-docker/.env up -d
python3 scripts/seed_twenty.py
docker compose -p twenty -f twenty/packages/twenty-docker/docker-compose.yml -f twenty/packages/twenty-docker/docker-compose.override.yml --env-file twenty/packages/twenty-docker/.env down
```

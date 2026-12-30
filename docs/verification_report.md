# Multi-Stack Verification Report

Workspace: `/home/manju/Downloads/VINTEN PROJECT/CRM/`
Date: `2026-12-30`
Host: Linux (`14 GiB` RAM, `4.0 GiB` swap, `12` CPUs, `61G` disk free after pulls)

---

## 0. Phase 2 — Swiggy dataset re-seed + end-to-end workflow (current state)

> Full details of the original 10-record bootstrap are in Sections 1–7 below (Phase 1).
> Phase 2 wiped every demo/seeded record (volumes kept), loaded the Swiggy dataset, and
> proved the cross-stack Activepieces workflow end to end.

### 0.1 Dataset (`scripts/generate_swiggy_dataset.py` → `scripts/swiggy_data/swiggy_master.json`)

| Entity | Count | Cross-stack IDs |
|---|---|---|
| Restaurants / merchants | 40 | `SWG-REST-001..040` |
| Customers | 40 | `SWG-CUST-001..040` |
| Delivery partners | 30 | `SWG-DP-001..030` |
| Food / packaging items | 40 | `SWG-ITEM-001..040` |
| Suppliers | 5 | `SWG-SUP-001..005` |
| Orders | 50 | `SWG-ORD-001..050` |
| Support tickets | 60 | `SWG-TKT-001..060` |
| Invoices | 60 | `SWG-INV-001..060` |
| Onboarding opportunities | 20 | `SWG-ONB-001..020` |

Every order carries `merchant_id` + `customer_id` + `delivery_partner_id` + `item_id`,
every ticket carries `order_id`/`merchant_id`, and every invoice carries
`order_id`/`merchant_id`/`ticket_id`/`item_id` — the same IDs are written into
Twenty, Chatwoot, InvenTree, Invoice Ninja and Activepieces.

### 0.2 Seeded record counts (target 100–200 per stack) — all PASS

| Stack | Composition | Total | Health |
|---|---|---|---|
| **Twenty** | 41 companies (40 merchants + 1 E2E) + 70 people (40 customers + 30 riders) + 21 opportunities | **132** | `200` |
| **Activepieces** | 131 table rows (40 merchants, 30 riders, 50 orders, 11 automation events) + 11 flows | **142** | `200` |
| **Chatwoot** | 81 contacts (40 customers + 40 merchants + 1 E2E) + 61 conversations/tickets | **142** | `200` |
| **InvenTree** | 20 companies + 40 parts + 40 stock items + 30 sales orders | **130** | `200` |
| **Invoice Ninja** | 41 clients + 40 products + 61 invoices | **142** | `200` |

Seeded-only numbers (before the E2E run added its own records): Twenty 130,
Activepieces 140, Chatwoot 140, InvenTree 130, Invoice Ninja 140.

Re-check at any time with every stack up:

```bash
python3 scripts/verify_counts.py     # prints per-stack counts + cross-stack FK checks, exits 0 on ALL PASS
```

### 0.3 End-to-end Activepieces workflow — PASS (10/10 steps)

`python3 scripts/build_and_run_e2e.py` builds, publishes and triggers
**"Swiggy E2E Onboarding to Fulfillment"** (`run 2a1M5NAIursdvIGVwlA7P`, `SUCCEEDED`):

| # | Step | Result |
|---|---|---|
| trigger | Catch Webhook (`SWG-AUTO-E2E-55991`) | SUCCEEDED |
| 1 | Twenty → create restaurant lead | SUCCEEDED (`8326c209-0fcf-4695-a287-3f412ece2712`) |
| 2 | Twenty → create onboarding deal | SUCCEEDED (`afd5aeb8-8cb1-4449-bca0-c38287e264bc`) |
| 3 | Chatwoot → merchant contact | SUCCEEDED (contact `242`) |
| 4 | Chatwoot → onboarding support ticket | SUCCEEDED (conversation `154`) |
| 5 | InvenTree → query packaging stock (`IPN=SWG-ITEM-001`) | SUCCEEDED (pk `11`, 650 in stock) |
| 6 | Code → validate stock & compute kit total | SUCCEEDED (`total_inr=450`) |
| 7 | Invoice Ninja → merchant client | SUCCEEDED (`k8mepY2aMy`) |
| 8 | Invoice Ninja → packaging kit invoice | SUCCEEDED (`SWG-INV-E2E-55991` / `oBDbDkxal2`) |
| 9 | Activepieces → log automation record | SUCCEEDED (`E2E_COMPLETED` in *Swiggy Automation Events*) |

The run artifact (per-step outputs, statuses and created IDs) is stored in
`scripts/swiggy_data/e2e_run_result.json`. Every created record was re-read from its
own stack afterwards (HTTP 200), and the automation row links the Twenty company id,
Chatwoot ticket `CW-154`, InvenTree stock and Invoice Ninja invoice number.

### 0.4 Bugs found & fixed in this phase

1. **`swiggy_seed_inventree.py` — token reuse** (`400 "Token is not newly created"`): InvenTree rejects a
   token name that already exists. Now requests a timestamped name (same fix applied to
   `build_and_run_e2e.py`).
2. **`swiggy_seed_inventree.py` — category delete** (`400 delete_child_categories/delete_parts required`):
   DELETE now sends the cascade flags, so leftover demo categories are removed instead of
   silently failing and colliding on re-create.
3. **`swiggy_seed_inventree.py` — `INR` not an allowed currency** (`400 "INR" is not a valid choice`):
   the script now adds `INR` to the `CURRENCY_CODES` global setting
   (`PATCH /api/settings/global/CURRENCY_CODES/` — note the lookup key, not the numeric pk).
4. **Invoice Ninja admin password drift** (`400 "These credentials do not match our records"`):
   `seed_invoiceninja.login()` now resets the stored hash to the `invoiceninja/.env` value via
   `php artisan tinker` and retries, so the seed and the E2E script share one login path.
5. **`build_and_run_e2e.py` — wrong variable syntax (the run-killer):** Activepieces resolves a step
   reference against a `{output, error}` view, so `{{trigger['body']['x']}}` /
   `{{step_1['body']...}}` silently resolved to `""` (Twenty got `"[] "` as a company name and then
   failed on `companyId`). All 54 templates were rewritten to
   `{{trigger['output']['body']['x']}}` / `{{step_N['output'][...]}}`.
6. **`build_and_run_e2e.py` — duplicate Twenty company** (unique index on the company domain): the
   E2E domain is now per-run (`swg-e2e-<ts>.swiggy-partner.in`) and a cleanup pass deletes records
   from earlier E2E runs (Twenty company/opportunity, Chatwoot contact/conversation, Invoice Ninja
   client) so re-runs are idempotent.
7. **Chatwoot unreachable from the Activepieces worker** (`ECONNREFUSED 172.17.0.1:8200`): the rails
   port was bound to `127.0.0.1`, which containers cannot reach. `chatwoot/docker-compose.production.override.yml`
   now publishes `8200:3000`.
8. **InvenTree dropped container-side requests**: Caddy's site is `http://localhost:8300`, so any
   request with another `Host` header returned an empty `200` before reaching Django. The `Caddyfile`
   site block now also listens on `:8300`, and `INVENTREE_ALLOWED_HOSTS` includes
   `host.docker.internal`.
9. **Silent step failures**: `failureMode: continue_none` can hide a failed step behind a SUCCEEDED
   run, so `build_and_run_e2e.py` now asserts every step status and the presence of each
   cross-stack ID before printing `E2E PASSED`.

### 0.5 Final state

All five stacks are **running** simultaneously (4.7 GiB RAM free, 891 MiB swap used — the E2E needs
all five up). Stop them any time with the commands in Section 6 — **never** pass `-v`; all 13 volumes
are intact.

---

## 1. Initial Docker Cleanup

Before cloning/deploying, all pre-existing Docker containers, unused networks, and volumes were removed and confirmed empty:

- **Removed containers:** 30 (`arivien-*`, `frigate`, `inbox-zero-services-*`, `inventree-*`)
- **Removed networks:** 11 (`arivien_*`, `inbox-zero-services_*`, `inventree_default`, `rust-frigate_default`); only built-in `bridge`, `host`, and `none` remained
- **Removed volumes:** 27 (3.308 GB reclaimed); `docker volume ls` confirmed empty
- **Images:** Not pruned (per request)

Pre-existing host listeners avoided when assigning ports: `53`, `631`, `3306`, `6379`, `6463`, `8080` (`rust-invoicing`), `18084` (`rust-crm`), `41841`.

---

## 2. Port Mappings & Stack Summary

Each repository was cloned with `--depth 1` into its own subfolder and configured as a separate Docker Compose project (`-p`) with non-overlapping host ports and no exposed database/Redis host ports.

| App | Subfolder | Compose Project (`-p`) | Image / App Version | Host Port(s) | Container Port | Primary URL | Health Check | Frontend HTTP | Records Seeded | Total Records |
|---|---|---|---|---|---|---|---|---|---|---|
| **Activepieces** | `activepieces/` | `activepieces` | `ghcr.io/activepieces/activepieces:0.95.0` | `8100` | `80` | `http://localhost:8100` | `GET /api/v1/health` -> `200 {"status":"Healthy"}` | `200` | **10** flows | `10` |
| **Chatwoot** | `chatwoot/` | `chatwoot` | `chatwoot/chatwoot:latest` (`4.21.0`) | `127.0.0.1:8200` | `3000` | `http://127.0.0.1:8200` | `GET /api` -> `200` (`queue_services: ok`, `data_services: ok`) | `302` (login redirect) | **10** contacts | `10` |
| **InvenTree** | `InvenTree/` | `inventree` | `inventree/inventree:stable` | `8300` (HTTP), `8343` (HTTPS) | `8300`, `443` | `http://localhost:8300` | `GET /api/system/health/` -> `200 {"status":"ok"}` | `302` (redirect) | **10** parts | `10` |
| **Invoice Ninja** | `invoiceninja/` | `invoiceninja` | `invoiceninja/invoiceninja:5` (repo `5.14.2`) | `8400` | `80` (nginx -> php-fpm `9000`) | `http://localhost:8400` | `GET /` -> `200` | `200` | **10** clients | `10` |
| **Twenty** | `twenty/` | `twenty` | `twentycrm/twenty:latest` (`v2.75.3`) | `8500` | `3000` | `http://localhost:8500` | `GET /healthz` -> `200 {"status":"ok",...}` | `200` | **10** companies | `15` (10 seeded + 5 built-in demo) |

---

## 3. Environment & Compose Notes

All secrets (DB passwords, encryption keys, JWT/app keys, admin passwords) were generated locally via `openssl rand` and stored only in each stack's `.env` file (not repeated in this report).

### Activepieces
- Files: `activepieces/.env`, `activepieces/docker-compose.override.yml`
- Key settings: `AP_FRONTEND_URL=http://localhost:8100`, `AP_EXECUTION_MODE=UNSANDBOXED`, `AP_TELEMETRY_ENABLED=false`
- Overrides: Mapped `app` port to `8100:80`; reduced `worker` `deploy.replicas` from `5` to `1` to fit host RAM; prefixed DB/Redis container names (`activepieces-postgres`, `activepieces-redis`).
- Services: `app` (healthy), `worker` (healthy), `postgres`, `redis`.
- Seed auth: Signed up `admin@vinten-demo.com` via `POST /api/v1/authentication/sign-up`.
- Seeded volumes: `activepieces_postgres_data`, `activepieces_redis_data`.

### Chatwoot
- Files: `chatwoot/.env`, `chatwoot/docker-compose.production.override.yml`
- Key settings: `FRONTEND_URL=http://localhost:8200`, `RAILS_ENV=production`, `NODE_ENV=production`, `FORCE_SSL=false`, `ENABLE_ACCOUNT_SIGNUP=true`, `POSTGRES_DATABASE=chatwoot_production`
- Overrides: Disabled `base` YAML anchor service via `profiles: ["disabled"]`; mapped `rails` port to `127.0.0.1:8200:3000`; cleared host port bindings on `postgres` (`5432`) and `redis` (`6379`) to prevent collisions with host services.
- Initialization: Ran `bundle exec rails db:chatwoot_prepare` before starting `rails` and `sidekiq`.
- Note: Docker Compose warns that the `version` attribute in upstream `chatwoot/docker-compose.production.yaml` is obsolete (harmless).
- Seed auth: Bootstrapped `Vinten Demo` account (`account_id=1`), SuperAdmin `admin@vinten-demo.com`, and API access token via `rails runner`, then inserted 10 contacts over HTTP `POST /api/v1/accounts/1/contacts`.
- Seeded volumes: `chatwoot_postgres_data`, `chatwoot_redis_data`, `chatwoot_storage_data`.

### InvenTree
- Files: `InvenTree/contrib/container/.env`, `InvenTree/contrib/container/docker-compose.override.yml`
- Key settings: `COMPOSE_PROJECT_NAME=inventree`, `INVENTREE_TAG=stable`, `INVENTREE_SITE_URL="http://localhost:8300"`, `INVENTREE_HTTP_PORT=8300`, `INVENTREE_HTTPS_PORT=8343`, `INVENTREE_TRUSTED_ORIGINS="http://localhost:8300,http://127.0.0.1:8300"`, `INVENTREE_ADMIN_USER=admin`, `INVENTREE_ADMIN_EMAIL=admin@example.com` (password generated in `.env`).
- Overrides: Updated `inventree-proxy` port mapping to `${INVENTREE_HTTP_PORT:-8300}:8300` and `${INVENTREE_HTTPS_PORT:-8343}:443` to match Caddy listening on `:8300`.
- Services: `inventree-cache`, `inventree-db`, `inventree-server`, `inventree-worker`, `inventree-proxy` (all 5 healthy).
- Seed auth: Fetched token via `GET /api/user/token/?name=seed-script` (Basic auth), ensured category `Electronic Components` (`id=1`), created 10 parts via `POST /api/part/`.
- Data path: `InvenTree/contrib/container/inventree-data/` (bind mount used by upstream compose).

### Invoice Ninja
- Files: `invoiceninja/.env`, `invoiceninja/docker-compose.yml`, `invoiceninja/nginx.conf`
- Note: The cloned `invoiceninja/invoiceninja` app repo does not include a top-level Compose file, so a clean Compose stack was added using the official `invoiceninja/invoiceninja:5` image, `mariadb:11`, `redis:7-alpine`, and `nginx:alpine`.
- Key settings: `APP_URL=http://localhost:8400`, `REQUIRE_HTTPS=false`, `QUEUE_CONNECTION=sync`, `CACHE_DRIVER=file`, `SESSION_DRIVER=file`, `MAIL_MAILER=log`, `PDF_GENERATOR=hosted_ninja`, `IS_DOCKER=true`, `IN_USER_EMAIL=admin@example.com` (password generated in `.env`).
- Services: `db` (healthy), `redis` (healthy), `app` (supervisord: `php-fpm`, `queue-worker_00/01`, `scheduler`), `server` (`nginx` on `8400:80`).
- Seed auth: Logged in via `POST /api/v1/login` to obtain API token, then created 10 clients via `POST /api/v1/clients`.
- Seeded volumes: `invoiceninja_db_data`, `invoiceninja_app_public`, `invoiceninja_app_storage`.

### Twenty
- Files: `twenty/packages/twenty-docker/.env`, `twenty/packages/twenty-docker/docker-compose.override.yml`
- Key settings: `TAG=latest`, `SERVER_URL=http://localhost:8500`, `STORAGE_TYPE=local`, `DISABLE_DB_MIGRATIONS=false`, `DISABLE_CRON_JOBS_REGISTRATION=false`
- Overrides: Mapped `server` port to `8500:3000`.
- Startup note: Initial migration/boot exceeded the upstream `server` healthcheck retry window (`108s`), so `twenty-worker-1` waited on `service_healthy`; `twenty-server-1` reached `healthy` shortly after (`112s`) and `worker` started cleanly with `up -d worker`.
- Note: Optional S3/fallback env vars emit blank-string Compose warnings (harmless with `STORAGE_TYPE=local`).
- Schema note (v2.75.3): The `company` REST object uses `annualRevenue` (not `annualRecurringRevenue`) and has no `employees` field; `scripts/payloads/twenty_companies.json` was updated accordingly before seeding.
- Seed auth: Automated GraphQL flow on `/metadata` (`signUp` -> `signUpInNewWorkspace("Vinten Demo")` -> `getAuthTokensFromLoginToken` -> `activateWorkspace`), workspace ID `84fb9e75-4db0-4c5b-8397-b7b5060fe55a`. Created 10 companies via `POST /rest/companies` (plus 5 built-in sample companies = 15 total).
- Seeded volumes: `twenty_db-data`, `twenty_server-local-data`.

---

## 4. Seed Scripts & Payloads

All scripts are idempotent (they skip records that already exist) and use only Python 3 stdlib.

| App | Script | Payload | Record Type |
|---|---|---|---|
| Activepieces | `scripts/seed_activepieces.py` | `scripts/payloads/activepieces_flows.json` | Flows (10) |
| Chatwoot | `scripts/seed_chatwoot.py` | `scripts/payloads/chatwoot_contacts.json` | Contacts (10) |
| InvenTree | `scripts/seed_inventree.py` | `scripts/payloads/inventree_parts.json` | Parts (10) |
| Invoice Ninja | `scripts/seed_invoiceninja.py` | `scripts/payloads/invoiceninja_clients.json` | Clients (10) |
| Twenty | `scripts/seed_twenty.py` | `scripts/payloads/twenty_companies.json` | Companies (10) |

---

## 5. Verification Results (Sample Records Created)

### Activepieces (`total_flows=10`)
1. `Lead Intake Webhook to CRM` (`qPxfa5Qq6bHDVCQ0KiuAb`)
2. `New Invoice Notification Flow` (`AQWD1Rve0gI1R5hWac57r`)
3. `Customer Support Escalation` (`SNb0uKmY97CxaeC7TzLv2`)
4. `Daily Low Stock Alert` (`VL18hhF9WvTRkvaToFJb2`)
5. `Weekly Revenue Digest` (`EvNJDDF7B7O1omIqv51t2`)
6. `Onboarding Welcome Email Sequence` (`BEdhtXVLW8cyLLBghkf0O`)
7. `Quote Approved to Work Order` (`piWTKQm6V3vCGjZF4zkUI`)
8. `Overdue Payment Follow-Up` (`ztpK7r54Zn3wnsbAspud9`)
9. `Contact Sync Twenty to Chatwoot` (`14LVeCdq9mwdb0DxvmK9L`)
10. `Inventory Reorder Purchase Trigger` (`4VGHa79aGNdyc5xBdgd6T`)

### Chatwoot (`total_contacts=10`)
1. Aarav Mehta (`aarav.mehta@vinten-demo.com`) — id `1`
2. Sofia Alvarez (`sofia.alvarez@vinten-demo.com`) — id `2`
3. Liam O'Connor (`liam.oconnor@vinten-demo.com`) — id `3`
4. Priya Nair (`priya.nair@vinten-demo.com`) — id `4`
5. Noah Takahashi (`noah.takahashi@vinten-demo.com`) — id `5`
6. Elena Petrova (`elena.petrova@vinten-demo.com`) — id `6`
7. Marcus Chen (`marcus.chen@vinten-demo.com`) — id `7`
8. Amara Okafor (`amara.okafor@vinten-demo.com`) — id `8`
9. Lucas Weber (`lucas.weber@vinten-demo.com`) — id `9`
10. Maya Kapoor (`maya.kapoor@vinten-demo.com`) — id `10`

### InvenTree (`total_parts=10`, category `Electronic Components`)
1. `VNT-MCU-001` — ESP32-S3 Dev Module (pk `1`)
2. `VNT-MCU-002` — STM32H743 Core Board (pk `2`)
3. `VNT-MOT-001` — NEMA-17 Stepper Motor (pk `3`)
4. `VNT-PWR-001` — 24V 5A DIN Rail PSU (pk `4`)
5. `VNT-FST-001` — M3x10 Stainless Socket Cap (pk `5`)
6. `VNT-DSP-001` — OLED Display 1.3in I2C (pk `6`)
7. `VNT-COM-001` — CAN Bus Transceiver SN65HVD230 (pk `7`)
8. `VNT-ENC-001` — Aluminum Enclosure 160x100x55 (pk `8`)
9. `VNT-PWR-002` — LiFePO4 4S BMS Board (pk `9`)
10. `VNT-SNS-001` — Optical Rotary Encoder 600PPR (pk `10`)

### Invoice Ninja (`total_clients=10`)
1. Acme Robotics Inc. (`VolejRejNm`)
2. Northstar Logistics LLC (`Wpmbk5ezJn`)
3. Meridian Cloud Systems (`Opnel5aKBz`)
4. Kestrel Manufacturing (`wMvbmOeYAl`)
5. Vertex Photonics Ltd. (`4openRe7Az`)
6. Helios Energy Group (`WJxbojagwO`)
7. Cedar Hardware Corp. (`k8mep2bMyJ`)
8. Pulse Biotech Labs (`l4zbq2dprO`)
9. Alpine Precision GmbH (`yMYerEdOBQ`)
10. Orbit Retail Systems (`gl9avmeG1v`)

### Twenty (`total_companies=15`: 10 seeded + 5 built-in sample)
1. Acme Robotics (`2681985d-099e-46e5-a112-711ec8b8e9f0`)
2. Northstar Logistics (`52f4985d-394b-4123-8703-342e4e851c6c`)
3. Meridian Cloud (`7c707d6c-270d-481b-8824-d2bc837913a6`)
4. Kestrel Manufacturing (`c8f68607-3853-44b8-a3d4-01fab300863c`)
5. Vertex Photonics (`5c4c633a-f40b-467f-890d-b1e84995423f`)
6. Helios Energy (`f9451a0f-cbc7-4842-a8fe-b40b7d46e4cc`)
7. Cedar Hardware (`cd51e687-1251-4fed-b4f5-7dfd1848d8ca`)
8. Pulse Biotech (`be5e4ee7-ff7b-44a0-8c77-b761450ec569`)
9. Alpine Precision (`b8cd0acb-73cc-4b3d-8dd4-dc3643b5719f`)
10. Orbit Retail Systems (`9b59faa1-6d37-46c2-9d5c-7bab5b460cbb`)

---

## 6. Start / Stop Commands

All five stacks are currently **stopped** with all named volumes and `InvenTree/contrib/container/inventree-data` preserved (`6.4 GiB` RAM available). Run one stack at a time to keep memory headroom comfortable:

```bash
# Activepieces (http://localhost:8100)
docker compose -p activepieces -f activepieces/docker-compose.yml -f activepieces/docker-compose.override.yml --env-file activepieces/.env up -d
python3 scripts/seed_activepieces.py

# Chatwoot (http://127.0.0.1:8200)
docker compose -p chatwoot -f chatwoot/docker-compose.production.yaml -f chatwoot/docker-compose.production.override.yml --env-file chatwoot/.env up -d
python3 scripts/seed_chatwoot.py

# InvenTree (http://localhost:8300)
docker compose -p inventree -f InvenTree/contrib/container/docker-compose.yml -f InvenTree/contrib/container/docker-compose.override.yml --env-file InvenTree/contrib/container/.env up -d
python3 scripts/seed_inventree.py

# Invoice Ninja (http://localhost:8400)
docker compose -p invoiceninja -f invoiceninja/docker-compose.yml --env-file invoiceninja/.env up -d
python3 scripts/seed_invoiceninja.py

# Twenty (http://localhost:8500)
docker compose -p twenty -f twenty/packages/twenty-docker/docker-compose.yml -f twenty/packages/twenty-docker/docker-compose.override.yml --env-file twenty/packages/twenty-docker/.env up -d
python3 scripts/seed_twenty.py
```

Stop any stack without deleting seeded data using the same command with `down` (do **not** pass `-v`).

---

## 7. Memory Snapshots

| Phase | RAM Available | Swap Used |
|---|---|---|
| After Docker cleanup | `6.5 GiB` | `0.0 GiB` |
| Activepieces running | `4.3 GiB` | `0.0 GiB` |
| Chatwoot running | `5.6 GiB` | `2.2 GiB` |
| InvenTree running | `5.4 GiB` | `2.2 GiB` |
| Invoice Ninja running | `6.0 GiB` | `2.2 GiB` |
| Twenty running | `4.8 GiB` | `2.1 GiB` |
| All stacks stopped (final) | `6.4 GiB` | `2.1 GiB` |

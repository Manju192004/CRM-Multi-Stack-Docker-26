# Complete End-to-End Workflow — Simple English Guide

This file explains **everything**: how the five apps start, how the test data is
created, how every API is called, and how one webhook run moves a merchant from
lead → support → inventory → invoice → audit record.

Workspace: `/home/manju/Downloads/VINTEN PROJECT/CRM/`

Last updated: **30 December 2026**

---

## 1. The big picture (what this system does)

Imagine a Swiggy-style food delivery company onboarding a new restaurant
(merchant). One single incoming webhook should do **everything automatically**:

```
 One webhook arrives (a new restaurant signed up on Swiggy)
        │
        ▼
 ┌─────────────┐   1-2. Create sales lead + onboarding deal
 │ ACTIVEPIECES │──►──────────────────────────────► TWENTY CRM (port 8500)
 │  (the brain)│   3-4. Create support contact + ticket
 │  port 8100  │──►──────────────────────────────► CHATWOOT (port 8200)
 │             │   5-6. Check packaging stock + compute kit price
 │  runs the   │──►──────────────────────────────► INVENTREE (port 8300)
 │  workflow   │   7-8. Create billing client + invoice
 │             │──►──────────────────────────────► INVOICE NINJA (port 8400)
 │             │   9. Write "done" audit record back into itself
 └─────────────┘──►──────────────────────────────► ACTIVEPIECES datastore
        │
        ▼
 10/10 steps SUCCEEDED  →  every record re-read from its own app to prove it
```

**Activepieces is the orchestrator** (the brain). The other four apps are
called by it over plain HTTP/REST APIs. Nothing is hard-wired between the apps
— Activepieces calls each one through its published Docker port.

### The five apps

| App | Role in the workflow | URL (from your computer) |
|---|---|---|
| **Activepieces** | Builds, stores and runs the workflow; keeps the audit table | http://localhost:8100 |
| **Twenty CRM** | Stores the sales lead (company) and the onboarding deal (opportunity) | http://localhost:8500 |
| **Chatwoot** | Support desk: merchant contact + onboarding ticket (conversation) | http://localhost:8200 |
| **InvenTree** | Inventory: packaging part, stock quantity, price check | http://localhost:8300 |
| **Invoice Ninja** | Billing: merchant client + packaging-kit invoice | http://localhost:8400 |

---

## 2. Starting everything (one command)

```bash
cd "/home/manju/Downloads/VINTEN PROJECT/CRM"
docker compose up -d          # starts all 21 containers of all 5 apps
docker compose down            # stops all (NEVER use -v — it would delete data)
```

What happens inside:

- Each app gets its **own Docker network** (`crm_activepieces`, `crm_chatwoot`,
  `crm_inventree`, `crm_invoiceninja`, `crm_twenty`).
- Inside its own network, each app still uses the simple names it expects:
  `redis`, `postgres`, `db`, `app`. Docker DNS resolves those names to **that
  app's own** database/cache — that is why the apps never talk to the wrong
  database even though they all use the name "redis".
- All data lives in the **original volumes** (`activepieces_postgres_data`,
  `chatwoot_postgres_data`, `invoiceninja_db_data`, `twenty_db-data`,
  `inventree-data/…`), so restarting never loses anything.

### How the apps reach each other (important)

| Caller | Address used | Why it works |
|---|---|---|
| Activepieces **worker** → other 4 apps | `http://host.docker.internal:8500` (etc.) | The worker has `extra_hosts: host.docker.internal:host-gateway`, and the four apps publish their ports on all interfaces (8100/8200/8300/8400/8500) |
| Activepieces flow step 9 → Activepieces itself | `http://activepieces-app/api/v1/records` | Container name `activepieces-app` is pinned and resolves on the Activepieces network |
| Any app → its own DB/cache | `postgres` / `redis` / `db` / `app` | Per-network DNS aliases (see above) |
| Your scripts (Python) on the host | `http://localhost:8100` … `8500` | Published host ports |

---

## 3. Phase 1 — Create the raw dataset

**Script:** `scripts/generate_swiggy_dataset.py`
**Output file:** `scripts/swiggy_data/swiggy_master.json`

This script does **not** touch Docker. It invents a realistic fake dataset with
a timestamp-based unique suffix (so every run is unique):

| Data | Count | Example |
|---|---|---|
| Restaurants (merchants) | 40 | name, Swiggy ID `SWG-REST-…`, city, PIN code, owner name/email/phone |
| Customers | 40 | linked to restaurants |
| Delivery partners | 30 | names, IDs |
| Packaging items (IPN codes) | 40 | e.g. `SWG-ITEM-001` |
| Orders | 50 | link restaurant + customer + partner + item |
| Tickets | 60 | link to orders |
| Invoices | 60 | link to orders/tickets |

This one JSON file becomes the source of truth that all seed scripts read from.

---

## 4. Phase 2 — Seed each app (how data gets INTO each system)

All seed scripts follow the same pattern:

1. **Health check** — call the app's health endpoint, expect HTTP 200.
2. **Login / get token** — each app has its own auth style (see table).
3. **Skip what already exists** — list existing records, only create missing ones
   (scripts are safe to re-run).
4. **Create records** with `POST` calls.
5. **Count again** — read the records back and print `created=…, total=…`.

### 4.1 Authentication styles (one per app)

| App | How the script logs in | Token used in headers |
|---|---|---|
| Activepieces | `POST /api/v1/authentication/sign-in` (email + password) | `Authorization: Bearer <token>` |
| Chatwoot | SuperAdmin account is created/verified **inside the container** with `docker exec chatwoot-rails bundle exec rails runner …`, which prints an account id + API token | `api_access_token: <token>` |
| InvenTree | HTTP Basic (admin user + password from its `.env`) against `GET /api/user/token/` → returns a token | `Authorization: Token <token>` |
| Invoice Ninja | `POST /api/v1/login` (email + password) → returns API token + API secret | `X-API-TOKEN: <token>` |
| Twenty | GraphQL on `/metadata` (sign-up, create/activate workspace) → returns a workspace access token | `Authorization: Bearer <token>` |

### 4.2 The seed scripts and their API calls

**Basic demo seeds (first setup — 10 simple records each):**

| Script | Key API calls | Creates |
|---|---|---|
| `seed_activepieces.py` | `POST /api/v1/authentication/sign-up`, `POST /api/v1/flows` | 10 demo flows |
| `seed_chatwoot.py` | `docker exec … rails runner` (bootstrap), `POST /api/v1/accounts/1/contacts` | 10 contacts |
| `seed_inventree.py` | `GET /api/user/token/`, `POST /api/part/category/`, `POST /api/part/` | 1 category + 10 parts |
| `seed_invoiceninja.py` | `POST /api/v1/login`, `POST /api/v1/clients` | 10 clients |
| `seed_twenty.py` | GraphQL bootstrap, `POST /rest/companies` | 10 companies |

**Swiggy dataset seeds (the real demo data):**

| Script | Key API calls | Creates |
|---|---|---|
| `swiggy_seed_activepieces.py` | `POST /api/v1/tables` + records API, `POST /api/v1/flows` | 4 datastore tables (**Swiggy Merchants 40, Swiggy Orders 50, Swiggy Delivery Partners 30, Swiggy Automation Events 11**) and 11 flows |
| `swiggy_seed_chatwoot.py` | `POST /api/v1/accounts/{id}/contacts`, `POST …/conversations` (inbox "Swiggy Support Desk") | 81 contacts, 61 conversations/tickets |
| `swiggy_seed_inventree.py` | `POST /api/company/`, `POST /api/part/` + stock, `POST /api/order/so/` | 20 companies, 40 parts, 40 stock items, 30 sales orders |
| `swiggy_seed_invoiceninja.py` | `POST /api/v1/clients`, `POST /api/v1/products`, `POST /api/v1/invoices` | 41 clients, 40 products, 61 invoices |
| `swiggy_seed_twenty.py` | `POST /rest/batch/companies`, `POST /rest/batch/people`, `POST /rest/batch/opportunities` | 41 companies, 70 people, 21 opportunities |

Every seed script also **cleans up its own previous run's records first**
(only records with the `SWG-…` markers), so counts stay exact on re-runs.

---

## 5. Phase 3 — The E2E workflow itself

**Script:** `scripts/build_and_run_e2e.py`
**Result artifact:** `scripts/swiggy_data/e2e_run_result.json`

This is the heart of the demo. It has 6 stages.

### Stage 1 — Log in to all five apps (from the host, over `localhost`)

```
POST http://localhost:8100/api/v1/authentication/sign-in     → Activepieces token + projectId
GraphQL /metadata (Twenty)                                   → workspace token
docker exec chatwoot-rails rails runner                      → account_id + api_access_token
GET  http://localhost:8300/api/user/token/  (Basic auth)     → InvenTree token
POST http://localhost:8400/api/v1/login                      → Invoice Ninja token
```

It also loads two saved files:
- `scripts/swiggy_data/activepieces_meta.json` — table IDs/field IDs of the
  "Swiggy Automation Events" table (needed for step 9).
- `scripts/swiggy_data/chatwoot_meta.json` — the inbox ID to open tickets in.

### Stage 2 — Clean up the previous E2E run (so re-runs stay unique)

| Target | How |
|---|---|
| Twenty opportunities named `[SWG-ONB-E2E]…` | `DELETE /rest/opportunities/{id}` |
| Twenty companies tagged `SWG-REST-E2E…` | `DELETE /rest/companies/{id}` |
| Chatwoot contacts with identifier `SWG-REST-E2E…` | `DELETE /api/v1/accounts/{id}/contacts/{id}` |
| Chatwoot conversations + messages of those contacts | `docker exec chatwoot-rails rails runner …` (SQL-level cleanup) |
| Invoice Ninja clients with id_number `SWG-REST-E2E…` | `POST /api/v1/clients/{id}/purge` |

Then it deletes any old flow named **"Swiggy E2E Onboarding to Fulfillment"**
from Activepieces (`DELETE /api/v1/flows/{id}`).

### Stage 3 — Build the workflow INSIDE Activepieces (all via its API)

1. `POST /api/v1/flows` → creates the flow, gets `flow_id`.
2. `POST /api/v1/flows/{id}` with `UPDATE_TRIGGER` → sets a **Catch Webhook**
   trigger (`@activepieces/piece-webhook`).
3. Nine times `POST /api/v1/flows/{id}` with `ADD_ACTION` → appends the steps
   below. Steps are chained: each step's parent is the previous step.
4. `POST /api/v1/flows/{id}` with `LOCK_AND_PUBLISH` → publishes the flow.

Each HTTP step is an `@activepieces/piece-http` "send request" action with
method, URL, headers and JSON body. Text in `{{ … }}` is a **template** —
Activepieces replaces it at run time with data from earlier steps.

### Stage 4 — The 10 steps (what actually happens on each webhook)

| # | App called | HTTP call | Data written / read |
|---|---|---|---|
| **trigger** | — | Webhook receives JSON payload: `event_id`, `swiggy_id`, `restaurant_name`, `city`, owner details, `item_ipn`, `pack_qty`, `invoice_number`… | This payload is the input for every step |
| **1** | Twenty CRM | `POST http://host.docker.internal:8500/rest/companies` (`Authorization: Bearer …`) | Creates the **lead**: company named `[SWG-REST-…] <restaurant>`, domain link, address, annual revenue. Returns `company.id` |
| **2** | Twenty CRM | `POST http://host.docker.internal:8500/rest/opportunities` | Creates the **deal**: opportunity `[SWG-ONB-E2E] … Partner Onboarding`, stage `NEW`, linked to `companyId` from step 1 |
| **3** | Chatwoot | `POST http://host.docker.internal:8200/api/v1/accounts/{account}/contacts` (`api_access_token`) | Creates the **merchant contact**: name, email, phone, `identifier = swiggy_id`. Returns `contact.id` |
| **4** | Chatwoot | `POST …/api/v1/accounts/{account}/conversations` | Opens the **support ticket**: links contact from step 3, inbox id, first message "Onboarding ticket … verify 25 units of SWG-ITEM-001", stores the Twenty company id as a custom attribute |
| **5** | InvenTree | `GET http://host.docker.internal:8300/api/part/?IPN=SWG-ITEM-001` (`Authorization: Token …`) | **Read only**: finds the packaging part and its `in_stock` quantity |
| **6** | (inside Activepieces) | Code step (JavaScript) | Checks `in_stock >= pack_qty` (throws an error if not), computes `total = qty × ₹18`. Outputs `part_pk`, `in_stock`, `unit_price`, `total_inr` |
| **7** | Invoice Ninja | `POST http://host.docker.internal:8400/api/v1/clients` (`X-API-TOKEN`) | Creates the **billing client** with `id_number = swiggy_id`. Returns `client.id` |
| **8** | Invoice Ninja | `POST http://host.docker.internal:8400/api/v1/invoices` | Creates the **invoice**: number from payload, line item = packaging kit (qty from step 6), `public_notes` embed the Twenty company id + Chatwoot ticket id + InvenTree stock (cross-system traceability) |
| **9** | Activepieces itself | `POST http://activepieces-app/api/v1/records` (`Bearer …`) | Writes one row into the **Swiggy Automation Events** table: event id, merchant id + Twenty company id, `CW-<ticket>`, item + stock, invoice number + id, status `E2E_COMPLETED` |

So one webhook creates: **1 lead + 1 deal + 1 contact + 1 ticket + reads stock +
computes price + 1 client + 1 invoice + 1 audit row** — 9 actions, 10 steps
including the code step.

### Stage 5 — Trigger it live

```
POST http://localhost:8100/api/v1/webhooks/{flow_id}   ← JSON payload of a new restaurant
```

The payload uses a unique timestamp suffix, e.g.
`event_id = SWG-AUTO-E2E-<ts>`, `swiggy_id = SWG-REST-E2E-<ts>` — this is how
later verification finds "the records from this run".

### Stage 6 — Poll and prove it worked

1. `GET /api/v1/flow-runs?flowId=…` every second (up to 60 s) until the run
   leaves `RUNNING`/`QUEUED`.
2. `GET /api/v1/flow-runs/{run_id}` → full per-step detail.
3. **Assert** run status is `SUCCEEDED` **and every step status is
   `SUCCEEDED`** (important: steps are configured `failureMode=continue_none`,
   so a run could say SUCCEEDED while a step silently failed — that is why each
   step is checked individually).
4. **Extract the cross-stack IDs** created by the run:
   Twenty company id, Twenty opportunity id, Chatwoot contact id, Chatwoot
   conversation id, InvenTree part pk + stock, Invoice Ninja client id +
   invoice number/id, and the Activepieces audit record.
5. Save everything to `scripts/swiggy_data/e2e_run_result.json`.
6. Print **`E2E PASSED: lead -> ticket -> inventory -> invoice -> automation record`**.

---

## 6. Phase 4 — Verification (read-only proof)

**Script:** `scripts/verify_counts.py` (safe: it only reads)

```
python3 scripts/verify_counts.py
```

It checks, in order:

1. **Per-stack counts** — calls each app's read API and compares with the
   expected seeded numbers:
   - Activepieces 142 (11 flows + 131 table rows), Chatwoot 142,
     InvenTree 130, Invoice Ninja 142, Twenty 132 — all `PASS (health=200)`.
2. **Dataset sanity** — regenerates the dataset expectations:
   40 restaurants / 40 customers / 30 partners / 40 items / 50 orders /
   60 tickets / 60 invoices.
3. **Cross-stack foreign keys** — proves the links between apps are intact:
   - every order → its merchant/customer/partner/item,
   - every ticket → its order/merchant,
   - every invoice → its order/merchant/ticket/item,
   - 10 sampled Twenty companies carry the `SWG-REST` ids,
   - 10 sampled Invoice Ninja invoices carry the `SWG-INV` numbers,
   - the Activepieces E2E run `2a1M5NAIursdvIGVwlA7P` is `SUCCEEDED`.
4. Prints **`RESULT: ALL PASS`** and exits `0`.

---

## 7. Command cheat-sheet

```bash
cd "/home/manju/Downloads/VINTEN PROJECT/CRM"

# --- stack ---
docker compose up -d                 # start all 5 apps (single command)
docker compose down                  # stop all (NO -v, ever)
docker compose ps                    # status
docker compose logs -f cw-rails      # follow one app's logs

# --- data (only needed on a fresh database; all are safe to re-run) ---
python3 scripts/generate_swiggy_dataset.py   # 1. raw dataset -> swiggy_data/swiggy_master.json
python3 scripts/swiggy_seed_activepieces.py  # 2a. tables + flows
python3 scripts/swiggy_seed_chatwoot.py      # 2b. contacts + tickets
python3 scripts/swiggy_seed_inventree.py     # 2c. parts + stock + orders
python3 scripts/swiggy_seed_invoiceninja.py  # 2d. clients + products + invoices
python3 scripts/swiggy_seed_twenty.py        # 2e. companies + people + deals

# --- end-to-end run ---
python3 scripts/build_and_run_e2e.py   # build flow, publish, webhook, verify 10/10
python3 scripts/verify_counts.py       # read-only proof: ALL PASS
```

---

## 8. Where every piece of data lives

| Data | Storage (never deleted by `docker compose down`) |
|---|---|
| Activepieces users/flows/tables/records | volume `activepieces_postgres_data` |
| Activepieces flow cache | bind mount `activepieces/cache/` |
| Chatwoot contacts/tickets/messages | volume `chatwoot_postgres_data` |
| Chatwoot file storage | volume `chatwoot_storage_data` |
| InvenTree parts/stock/orders | bind mount `InvenTree/contrib/container/inventree-data/` (Postgres `pgdb/` + `media/`) |
| Invoice Ninja clients/products/invoices | volumes `invoiceninja_db_data`, `invoiceninja_app_public`, `invoiceninja_app_storage` |
| Twenty companies/people/deals | volume `twenty_db-data` (+ `twenty_server-local-data` for files) |
| Run artifact / dataset | files under `scripts/swiggy_data/` |

---

## 9. Troubleshooting quick reference

| Symptom | Fix |
|---|---|
| `twenty-worker` not started | `twenty-server` was still migrating; wait until healthy, then `docker compose up -d tw-worker` (known behaviour, see `docs/WORKFLOW.md`) |
| Chatwoot seed fails on exec | Container must be `chatwoot-rails` (master stack); scripts use `docker exec chatwoot-rails …` |
| App returns 502/000 right after start | Wait ~30 s and retry — Invoice Ninja and Chatwoot warm up on first boot |
| Out of memory | Stop the unrelated `arivien` stack, or `docker compose down` (no `-v`) and start fewer services |
| E2E step failed | Open `scripts/swiggy_data/e2e_run_result.json` → `steps` shows the status and output of each of the 10 steps |

---

*Related docs: `docs/MASTER_STACK.md` (architecture of the master Compose file),
`docs/e2e_one_pager.md` (one-page summary), `docs/verification_report.md`
(original per-stack setup log), `docs/WORKFLOW.md` (original build log).*

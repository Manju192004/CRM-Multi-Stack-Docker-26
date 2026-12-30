# WorkflowCRM — Multi-Stack CRM Workflow

Workspace: `/home/manju/Downloads/VINTEN PROJECT/CRM/`
Date: `2026-12-30`
Host: Ubuntu, 14 GiB RAM / 4 GiB swap / 12 CPUs

---

## 1. What this system is

A five-stack CRM demonstration in which a **Swiggy-style food-delivery dataset** (100–200
records per stack, shared cross-stack IDs) is seeded into five independent products, and a
single **Activepieces** workflow drives the whole lifecycle — restaurant onboarding →
support ticket → inventory check → invoice — across all of them.

| # | Stack | Role in the CRM | URL | Port |
|---|---|---|---|---|
| 1 | **Twenty** (v2.75.3) | Sales CRM — companies (restaurants), people (customers/riders), opportunities (onboarding deals) | `http://localhost:8500` | 8500 |
| 2 | **Chatwoot** (4.21.0) | Support desk — contacts + conversation tickets | `http://127.0.0.1:8200` | 8200 |
| 3 | **InvenTree** (stable) | Inventory — packaging parts, stock levels, sales orders | `http://localhost:8300` | 8300 |
| 4 | **Invoice Ninja** (5.14.2) | Billing — clients, products, invoices | `http://localhost:8400` | 8400 |
| 5 | **Activepieces** (0.95.0) | Automation glue — the E2E workflow + Swiggy data tables | `http://localhost:8100` | 8100 |

Ports were chosen non-overlapping (`8100`–`8500`) to avoid host conflicts (host already
used `8080`, `6379`, `5432`, `3306`).

---

## 2. Dataset (`scripts/generate_swiggy_dataset.py` → `scripts/swiggy_data/swiggy_master.json`)

| Entity | Count | ID pattern |
|---|---|---|
| Restaurants / merchants | 40 | `SWG-REST-001..040` |
| Customers | 40 | `SWG-CUST-001..040` |
| Delivery partners (riders) | 30 | `SWG-DP-001..030` |
| Food / packaging items | 40 | `SWG-ITEM-001..040` |
| Suppliers | 5 | `SWG-SUP-001..005` |
| Orders | 50 | `SWG-ORD-001..050` |
| Support tickets | 60 | `SWG-TKT-001..060` |
| Invoices | 60 | `SWG-INV-001..060` |
| Onboarding opportunities | 20 | `SWG-ONB-001..020` |

**Cross-stack referential integrity:** every order carries `merchant_id` +
`customer_id` + `delivery_partner_id` + `item_id`; every ticket carries `order_id` +
`merchant_id`; every invoice carries `order_id` + `merchant_id` + `ticket_id` + `item_id`.
The *same* IDs are written into Twenty, Chatwoot, InvenTree, Invoice Ninja and
Activepieces, so any record can be traced end to end.

---

## 3. End-to-end workflow — "Swiggy E2E Onboarding to Fulfillment"

Built, published and triggered by `python3 scripts/build_and_run_e2e.py`.
Latest run: `2a1M5NAIursdvIGVwlA7P` → **SUCCEEDED (10/10 steps)**.

```
                       ┌─────────────────────────────────────────────┐
  Webhook POST ──────► │  Activepieces  (http://localhost:8100)      │
  /api/v1/flows/       │  Flow: Swiggy E2E Onboarding to Fulfillment│
  .../trigger          └─────────────────────────────────────────────┘
        │
        ├─ trigger   Catch Webhook        payload: SWG-REST-E2E-<ts>, SWG-ORD-…, SWG-INV-…
        │
        ├─ step_1    Twenty   → create restaurant lead      (company)
        ├─ step_2    Twenty   → create onboarding deal      (opportunity, companyId ← step_1)
        ├─ step_3    Chatwoot → create merchant contact
        ├─ step_4    Chatwoot → open onboarding ticket      (conversation, contact ← step_3)
        ├─ step_5    InvenTree→ GET /api/part/?IPN=SWG-ITEM-001   (auth via Token)
        ├─ step_6    Code     → validate stock ≥ 25, compute kit total (₹450)
        ├─ step_7    Invoice Ninja → create merchant client
        ├─ step_8    Invoice Ninja → create packaging-kit invoice (client ← step_7)
        └─ step_9    Activepieces → insert row into "Swiggy Automation Events"
                     (event_id, merchant_id, ticket_id, item_id, invoice_id, E2E_COMPLETED)
```

**Verified cross-stack IDs from the last run:**

| Step | Stack | Created object | ID |
|---|---|---|---|
| 1 | Twenty | company | `8326c209-0fcf-4695-a287-3f412ece2712` |
| 2 | Twenty | opportunity | `afd5aeb8-8cb1-4449-bca0-c38287e264bc` |
| 3 | Chatwoot | contact | `242` |
| 4 | Chatwoot | conversation/ticket | `154` (`CW-154`) |
| 5/6 | InvenTree | part | pk `11` (`SWG-ITEM-001`, in_stock `650`) |
| 7 | Invoice Ninja | client | `k8mepY2aMy` |
| 8 | Invoice Ninja | invoice | `SWG-INV-E2E-55991` / `oBDbDkxal2` |
| 9 | Activepieces | automation record | `E2E_COMPLETED` row |

Every created record was re-read from its own stack afterwards (HTTP 200). The full
per-step output artifact is `scripts/swiggy_data/e2e_run_result.json`.

**Activepieces template syntax (important):** step references resolve against an
`{output, error}` view, so the correct form is
`{{trigger['output']['body']['x']}}` / `{{step_1['output']['body']['data']['createCompany']['id']}}`.
Bare `{{trigger['body']['x']}}` silently resolves to `""`.

---

## 4. Seeded record counts (target 100–200 per stack)

| Stack | Composition | Total | Health |
|---|---|---|---|
| Twenty | 41 companies + 70 people + 21 opportunities | **132** | 200 |
| Activepieces | 131 table rows + 11 flows | **142** | 200 |
| Chatwoot | 81 contacts + 61 conversations | **142** | 200 |
| InvenTree | 20 companies + 40 parts + 40 stock + 30 sales orders | **130** | 200 |
| Invoice Ninja | 41 clients + 40 products + 61 invoices | **142** | 200 |

*(Pre-E2E seeded-only totals: 130 / 140 / 140 / 130 / 140 — the extra records per stack
were created by the E2E run itself.)*

Re-check at any time with all 5 stacks up:

```bash
python3 scripts/verify_counts.py   # per-stack counts + cross-stack FK checks; exit 0 = ALL PASS
```

---

## 5. Operating procedures

### 5.1 Rules

- **Never** run `docker compose down -v` — all 13 Docker volumes must stay intact.
- Run **one stack at a time** (stop the previous before starting the next); the only
  exception is the E2E phase, which needs **all five up** simultaneously.
- Delete demo/seeded records before re-seeding; keep volumes.

### 5.2 Start / stop / seed (run from the workspace root)

```bash
# Activepieces  http://localhost:8100
docker compose -p activepieces -f activepieces/docker-compose.yml -f activepieces/docker-compose.override.yml --env-file activepieces/.env up -d
python3 scripts/swiggy_seed_activepieces.py
docker compose -p activepieces -f activepieces/docker-compose.yml -f activepieces/docker-compose.override.yml --env-file activepieces/.env down

# Chatwoot      http://127.0.0.1:8200
docker compose -p chatwoot -f chatwoot/docker-compose.production.yaml -f chatwoot/docker-compose.production.override.yml --env-file chatwoot/.env up -d
python3 scripts/swiggy_seed_chatwoot.py
docker compose -p chatwoot -f chatwoot/docker-compose.production.yaml -f chatwoot/docker-compose.production.override.yml --env-file chatwoot/.env down

# InvenTree     http://localhost:8300
docker compose -p inventree -f InvenTree/contrib/container/docker-compose.yml -f InvenTree/contrib/container/docker-compose.override.yml --env-file InvenTree/contrib/container/.env up -d
python3 scripts/swiggy_seed_inventree.py
docker compose -p inventree -f InvenTree/contrib/container/docker-compose.yml -f InvenTree/contrib/container/docker-compose.override.yml --env-file InvenTree/contrib/container/.env down

# Invoice Ninja http://localhost:8400
docker compose -p invoiceninja -f invoiceninja/docker-compose.yml --env-file invoiceninja/.env up -d
python3 scripts/swiggy_seed_invoiceninja.py
docker compose -p invoiceninja -f invoiceninja/docker-compose.yml --env-file invoiceninja/.env down

# Twenty        http://localhost:8500
docker compose -p twenty -f twenty/packages/twenty-docker/docker-compose.yml -f twenty/packages/twenty-docker/docker-compose.override.yml --env-file twenty/packages/twenty-docker/.env up -d
python3 scripts/swiggy_seed_twenty.py
docker compose -p twenty -f twenty/packages/twenty-docker/docker-compose.yml -f twenty/packages/twenty-docker/docker-compose.override.yml --env-file twenty/packages/twenty-docker/.env down
```

> Note: the Chatwoot rails port is published as `8200:3000` (all interfaces) so the
> Activepieces worker container can reach it through `host.docker.internal`.

### 5.3 Run the E2E workflow (all 5 stacks must be up)

```bash
python3 scripts/build_and_run_e2e.py   # cleans prior E2E records, rebuilds+publishes the flow,
                                       # fires the webhook, asserts every step, prints "E2E PASSED"
python3 scripts/verify_counts.py       # independent pass/fail count + consistency check
```

### 5.4 Credentials

| Stack | Credential |
|---|---|
| Activepieces | `admin@vinten-demo.com` — password is stored **only** in the local `activepieces/.env` (never committed; see `.gitignore`), projectId `H4mwWlIcJ9mEYNhihkrDX` |
| Chatwoot | account `1`, inbox `1` (token bootstrapped by `seed_chatwoot.bootstrap_admin_and_token()`) |
| InvenTree | admin user/password from `InvenTree/contrib/container/.env` (token fetched per run) |
| Invoice Ninja | `invoiceninja/.env` `IN_PASSWORD` — `seed_invoiceninja.login()` auto-resets the stored hash to it |
| Twenty | workspace `84fb9e75-4db0-4c5b-8397-b7b5060fe55a` (token via `seed_twenty.bootstrap_workspace_token()`) |

---

## 6. Verification result & blockers

- **Per-stack counts:** 5/5 PASS (all within 100–200, all healthy).
- **Cross-stack consistency:** 7/7 PASS (dataset FK integrity + live ID spot-checks).
- **E2E workflow:** 10/10 steps SUCCEEDED; created records verified live in all 5 stacks.
- **Blockers: none.**
- **Final state:** all five stacks running (≈4.4 GiB RAM free), all 13 volumes intact.

---

## 7. Known issues fixed during setup (summary)

1. Activepieces port `8080` conflict + 5 worker replicas → override to `8100`, `replicas: 1`.
2. Chatwoot host Redis/DB port collisions + `base` service → override, `profiles: ["disabled"]`.
3. InvenTree Caddy non-standard port → override mapping `8300:8300`, `8343:443`.
4. Invoice Ninja repo ships no top-level compose file → created `docker-compose.yml` + `nginx.conf`.
5. Twenty first-boot migration > healthcheck window → start `worker` after server turns healthy.
6. Twenty GraphQL introspection disabled → read DTO/resolver source to build the auth flow.
7. Twenty `employees` field mismatch → corrected payload to the live schema (`annualRevenue`).
8. InvenTree token-name reuse, category-delete cascade flags, `INR` currency setting → fixed in `swiggy_seed_inventree.py`.
9. Invoice Ninja password drift → auto-reset+retry `login()` in `seed_invoiceninja.py`.
10. Activepieces templates missing `['output']` → all 54 rewritten (run-killer).
11. Duplicate Twenty company domain on re-runs → per-run unique domain + idempotent E2E cleanup.
12. Chatwoot unreachable from AP worker (`127.0.0.1` bind) → publish `8200:3000`.
13. InvenTree Caddy dropping container-side `Host` headers → `:8300` site block + `INVENTREE_ALLOWED_HOSTS`.
14. `failureMode: continue_none` hiding step failures → script asserts every step status + each cross-stack ID.

Full detail: `docs/verification_report.md` (Phase-2 §0), original bootstrap log: `docs/WORKFLOW.md`.

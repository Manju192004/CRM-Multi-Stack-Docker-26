# CRM Multi-Stack Docker

**Five self-hosted CRM/ops stacks driven by one webhook workflow — all orchestrated from a single `docker compose` file.**

> **Documentation date: 30 December 2026**
> Repository: [`Manju192004/CRM-Multi-Stack-Docker-26`](https://github.com/Manju192004/CRM-Multi-Stack-Docker-26)

---

## 1. What this project is

A five-stack CRM demonstration in which a **Swiggy-style food-delivery dataset**
(100–200 records per stack, with shared cross-stack IDs) is seeded into five independent
products, and a single **Activepieces** workflow drives the whole lifecycle —
restaurant onboarding → support ticket → inventory check → invoice — across all of them.

| # | Stack | Role in the CRM | URL | Port |
|---|---|---|---|---|
| 1 | **Twenty** (v2.75.3) | Sales CRM — companies, people, opportunities | `http://localhost:8500` | 8500 |
| 2 | **Chatwoot** (4.21.0) | Support desk — contacts + conversation tickets | `http://127.0.0.1:8200` | 8200 |
| 3 | **InvenTree** (stable) | Inventory — packaging parts, stock, sales orders | `http://localhost:8300` | 8300 |
| 4 | **Invoice Ninja** (5.14.2) | Billing — clients, products, invoices | `http://localhost:8400` | 8400 |
| 5 | **Activepieces** (0.95.0) | Automation glue — the E2E workflow + data tables | `http://localhost:8100` | 8100 |

Ports are deliberately non-overlapping (`8100`–`8500`) to avoid host conflicts.

---

## 2. Repository layout

```
CRM/
├── docker-compose.yml        # Master compose file — starts all 5 stacks + DBs/caches/workers
├── .env.example              # TEMPLATE for the root ${...} interpolation env (copy to .env)
├── .gitignore                # Keeps .env, secrets, caches and vendored app clones out of git
├── workflowcrm.md            # Main project write-up: architecture, dataset, E2E flow, ops rules
├── docs/
│   ├── MASTER_STACK.md       # Architecture & design rules of the master compose file
│   ├── END_TO_END_WORKFLOW.md# Plain-English guide: how every API call is made, step by step
│   ├── WORKFLOW.md           # Bootstrap / verification log
│   ├── verification_report.md# Per-stack verification results + fixes applied
│   └── e2e_one_pager.md      # One-page summary of the E2E run
├── workflow/docs/            # Duplicate one-pager kept with the workflow notes
└── scripts/
    ├── generate_swiggy_dataset.py   # Builds scripts/swiggy_data/swiggy_master.json
    ├── seed_*.py                    # Per-stack seeders (baseline 100–200 records)
    ├── swiggy_seed_*.py             # Full Swiggy dataset seeders (100–200 records/stack)
    ├── build_and_run_e2e.py         # Builds, publishes and triggers the E2E flow; asserts 10/10
    ├── verify_counts.py             # Per-stack counts + cross-stack FK checks (exit 0 = PASS)
    ├── payloads/                    # Sample API payloads
    └── swiggy_data/                 # Generated dataset + E2E run artifact
```

---

## 3. Quick start

### Prerequisites

- Docker + Docker Compose v2
- Python 3.10+ (for the seed/verify scripts; only `requests` is needed)

### Configure secrets (never commit `.env`)

```bash
cp .env.example .env          # then edit values
```

`docker-compose.yml` reads `${...}` interpolation values from the root `.env`, while each
container reads its own `./<app>/.env` through `env_file`. Both kinds of file are ignored
by git — see §6.

### Start the master stack

```bash
docker compose up -d          # start everything
docker compose ps             # check health
docker compose down           # stop everything  (NEVER add -v)
```

> ⚠️ **Never run `docker compose down -v`.** All 13 named Docker volumes must stay intact;
> they are bound to pre-existing volume names on purpose so existing data is reused as-is.

### Seed data and run the E2E workflow

```bash
python3 scripts/generate_swiggy_dataset.py   # (re)build the dataset
python3 scripts/swiggy_seed_twenty.py        # ...one per stack, or all five
python3 scripts/swiggy_seed_chatwoot.py
python3 scripts/swiggy_seed_inventree.py
python3 scripts/swiggy_seed_invoiceninja.py
python3 scripts/swiggy_seed_activepieces.py

python3 scripts/build_and_run_e2e.py         # needs ALL 5 stacks up → prints "E2E PASSED"
python3 scripts/verify_counts.py             # independent pass/fail check (exit 0 = ALL PASS)
```

---

## 4. The end-to-end workflow

**Flow:** `Swiggy E2E Onboarding to Fulfillment` — latest run `2a1M5NAIursdvIGVwlA7P` → **SUCCEEDED (10/10 steps)**.

```
                       ┌─────────────────────────────────────────────┐
  Webhook POST ──────► │  Activepieces  (http://localhost:8100)      │
  /api/v1/flows/       │  Flow: Swiggy E2E Onboarding to Fulfillment│
  .../trigger          └─────────────────────────────────────────────┘
        │
        ├─ trigger   Catch Webhook
        ├─ step_1-2  Twenty      → restaurant lead + onboarding deal
        ├─ step_3-4  Chatwoot    → merchant contact + support ticket
        ├─ step_5    InvenTree   → GET /api/part/?IPN=SWG-ITEM-001
        ├─ step_6    Code        → validate stock ≥ 25, compute kit total (₹450)
        ├─ step_7-8  Invoice Ninja → client + packaging-kit invoice
        └─ step_9    Activepieces → audit row "E2E_COMPLETED"
```

Every created record is re-read from its own stack afterwards (HTTP 200). Full per-step
output: `scripts/swiggy_data/e2e_run_result.json`.

**Seeded record counts:** Twenty 132 · Activepieces 142 · Chatwoot 142 · InvenTree 130 ·
Invoice Ninja 142 — all healthy (HTTP 200) and within the 100–200 target.

---

## 5. Documentation

| Document | Contents |
|---|---|
| [`workflowcrm.md`](workflowcrm.md) | Main write-up: system overview, dataset, E2E flow, operating procedures, known fixes |
| [`docs/MASTER_STACK.md`](docs/MASTER_STACK.md) | Master compose architecture, volume/network design rules, verification summary |
| [`docs/END_TO_END_WORKFLOW.md`](docs/END_TO_END_WORKFLOW.md) | Step-by-step guide to every API call and how each app authenticates |
| [`docs/verification_report.md`](docs/verification_report.md) | Verification results, credentials handling, issues found and fixed |
| [`docs/WORKFLOW.md`](docs/WORKFLOW.md) | Original bootstrap and verification log |
| [`docs/e2e_one_pager.md`](docs/e2e_one_pager.md) | One-page summary of the E2E run |

**All documentation last updated: 30 December 2026.**

---

## 6. Secrets & what is deliberately *not* in this repo

This repository contains **only the orchestration layer**. `.gitignore` excludes:

- **All `.env` files** (root and per-app) — they hold real DB passwords, encryption keys,
  JWT/app secrets and admin passwords generated locally with `openssl rand`.
- **Credential material** — `*.pem`, `*.key`, `credentials*`, `secrets*`, `.htpasswd`, …
- **Vendored app clones** — `InvenTree/`, `activepieces/`, `chatwoot/`, `invoiceninja/`,
  `twenty/` are separate repositories (upstream or fork) cloned locally only so compose can
  resolve the per-app `env_file` paths. They are **not** submodules and are not committed here.
- **Build/runtime noise** — `__pycache__/`, `node_modules/`, `cache/`, logs, SQLite files,
  IDE metadata, `docker-compose.override.yml`.

Use [`/.env.example`](.env.example) as the template; the real `.env` stays local.

---

## 7. Design rules (do not "simplify" without reading `docs/MASTER_STACK.md`)

1. Every named volume carries an explicit `name:` equal to the pre-existing volume, so data
   created by the per-app compose projects is reused as-is.
2. One network per app, so each app's `.env` hostnames (`redis`, `postgres`, `db`, `app`)
   resolve to **that** app's dependencies via per-network aliases.
3. Per-app env values still come from each app's own `.env` through `env_file`; the root
   `.env` only supplies `${...}` interpolation for `docker-compose.yml`.
4. Ports, healthchecks, `depends_on`, restart policies and container names are folded in
   from each app's own compose + override files.

---

## 8. License

Demo / educational project. The five third-party applications remain under their own
respective licenses.

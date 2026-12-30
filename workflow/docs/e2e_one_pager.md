# Swiggy Onboarding → Fulfillment — E2E One-Pager

Last updated: **30 December 2026**

## 1. Project Summary

A Swiggy-style merchant onboarding and fulfillment E2E automation demo proving all 5 stacks interoperate.

- One webhook run drives lead → deal → support → stock → invoice across 5 self-hosted apps.
- Flow: **Swiggy E2E Onboarding to Fulfillment** — run `2a1M5NAIursdvIGVwlA7P`, **10/10 steps SUCCEEDED**.
- Every created record was re-read from its own stack (HTTP 200); artifact: `scripts/swiggy_data/e2e_run_result.json`.

## 2. Role of the 5 Apps

| App | Role | Proof from the run |
|---|---|---|
| **Activepieces** | Workflow orchestrator + datastore | 142 seeded records, 11 flows, audit log `E2E_COMPLETED` |
| **Twenty CRM** | Sales/onboarding lead & deal creation | deal `afd5aeb8-8cb1-4449-bca0-c38287e264bc` |
| **Chatwoot** | Support contact & onboarding ticket | contact `242`, ticket `154` |
| **InvenTree** | Packaging stock query + code validation | pk `11` / IPN `SWG-ITEM-001`, 650 in stock; `stock >= 25` → total ₹450 |
| **Invoice Ninja** | Client & invoice creation | client `k8mepY2aMy`, invoice `SWG-INV-E2E-55991` |

## 3. ASCII Workflow Diagram

```
[Webhook trigger]  SWG-AUTO-E2E-55991
      │
      ▼
[Activepieces]  "Swiggy E2E Onboarding to Fulfillment"   (10/10 steps)
      │  1-2  lead + onboarding deal
      ▼
[Twenty CRM]  ──────────────►  deal afd5aeb8…
      │  3-4  contact + support ticket
      ▼
[Chatwoot]  ─────────────────►  contact 242 / ticket 154
      │  5  query packaging stock
      ▼
[InvenTree]  ────────────────►  pk 11 · IPN SWG-ITEM-001 · 650 in stock
      │  6  Code step: stock >= 25 → kit total ₹450
      ▼
[Invoice Ninja]  ────────────►  client k8mepY2aMy / invoice SWG-INV-E2E-55991
      │  9  write automation record
      ▼
[Activepieces audit log]  ───►  E2E_COMPLETED  (Swiggy Automation Events)
      │
      ▼
[HTTP 200 read-back checks] ─►  each record re-read from its own stack
```

## 4. Verification & Re-run

- State: **5 stacks running + 13 Docker volumes intact**, no blockers.
- `python3 scripts/verify_counts.py` — per-stack counts + cross-stack FK checks; exits 0 on ALL PASS.
- `python3 scripts/build_and_run_e2e.py` — builds, publishes and triggers the flow, asserts every step status + ID before printing `E2E PASSED`.
- Restart with the commands in `docs/verification_report.md` §6; always `down` **without `-v`**.

---

**Pitch:** I wired five self-hosted SaaS stacks into one webhook-driven onboarding pipeline — CRM, support, inventory, billing and audit all created and verified in a single reproducible run.

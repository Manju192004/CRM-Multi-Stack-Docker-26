# Master Stack — Five CRM Applications in One Compose File

One `docker compose up -d` starts all five self-hosted applications plus their
databases, caches and workers, reusing every pre-existing volume and dataset.

Last updated: **30 December 2026**

## 1. Architecture

```
                          CRM/  (project name: crm)
                          ├── docker-compose.yml   ← this stack
                          ├── .env                 ← ${...} interpolation only
                          ├── docs/MASTER_STACK.md ← this file
                          └── <five app repos>     ← untouched, incl. their own compose files

 Host ports                     Internal DNS (one network per app)
 ─────────────                  ────────────────────────────────────────────────────
 :8100  Activepieces   ──── crm_activepieces:  ap-app(container_name activepieces-app)
 :8200  Chatwoot       ──── crm_chatwoot:      cw-rails  [aliases: postgres, redis]
 :8300  InvenTree      ──── crm_inventree:     inventree-server/db/cache/worker/proxy
 :8343  InvenTree HTTPS
 :8400  Invoice Ninja  ──── crm_invoiceninja:  in-app    [aliases: db, redis, app]
 :8500  Twenty CRM     ──── crm_twenty:        tw-server [aliases: db, redis]
```

**Design rules (do not "simplify" without reading them):**

1. **Volumes keep their original names.** Every named volume declares an
   explicit `name:` equal to the volume created by the old per-app compose
   projects (`activepieces_postgres_data`, `twenty_db-data`, …). Compose's
   default `crm_` prefixing is deliberately overridden so **no data is
   re-created empty**. InvenTree uses a bind mount
   (`InvenTree/contrib/container/inventree-data`, absolute path) instead of a
   volume — same directory as before.
2. **One network per app + aliases.** Service keys must be unique in a single
   file, but each app's `.env` hard-codes dependency hostnames (`redis`,
   `postgres`, `db`, `app`). Services are therefore prefixed (`cw-redis`,
   `in-db`, …) and carry a **network alias with the original name on their own
   app's network**. DNS is scoped per network, so `redis` inside the Chatwoot
   network resolves to Chatwoot's Redis and `redis` inside the Twenty network
   resolves to Twenty's Redis. All per-app `.env` files work unmodified.
3. **Two environment layers.**
   - Runtime: each service reads its own app's `.env` via `env_file`
     (`./activepieces/.env`, `./chatwoot/.env`, `./invoiceninja/.env`,
     `./InvenTree/contrib/container/.env`). Twenty keeps its original
     interpolation-only setup.
   - Interpolation: the root `.env` supplies only the `${...}` variables the
     master file references, copied verbatim from the per-app env files.
     `COMPOSE_PROJECT_NAME` from InvenTree's `.env` is deliberately excluded.
     The root `.env` is a **new** file; no existing env file was modified.
4. **Ports come from the override files.** Each app's real port mapping lives
   in its `docker-compose.override.yml` (or the Chatwoot production override);
   those values are folded into the master file (`8100/8200/8300+8343/8400/8500`).
5. **`extra_hosts: host.docker.internal:host-gateway`** on `ap-app` and
   `ap-worker` — the Swiggy E2E flow calls the other four apps through the host.
6. **Pinned `container_name`s** where something addresses containers directly:
   `activepieces-app` (the E2E flow posts to `http://activepieces-app/...`),
   `chatwoot-rails`, `chatwoot-sidekiq`, `invoiceninja-app`,
   `invoiceninja-server`, `twenty-*`, `chatwoot-postgres/redis`,
   `activepieces-postgres/redis`, `inventree-*`.
7. Healthchecks and `depends_on` chains are copied verbatim from the original
   files (Postgres/Redis `service_healthy` gates, InvenTree's
   server→worker→proxy chain, Twenty's 5 s health window).

## 2. Commands

```bash
cd "/home/manju/Downloads/VINTEN PROJECT/CRM"

# Start everything
docker compose up -d

# Stop everything (NEVER add -v — volumes hold all application data)
docker compose down

# Status / logs
docker compose ps
docker compose logs -f <service>        # e.g. cw-rails, tw-server, ap-app

# After first start, Twenty's worker may be skipped if the server's 100 s
# healthcheck window is exceeded during migrations (documented upstream
# behaviour, see docs/WORKFLOW.md). Once twenty-server reports healthy:
docker compose up -d tw-worker
```

Old per-stack start/stop commands in `docs/verification_report.md` §6 and
`docs/WORKFLOW.md` are superseded by the two commands above. The original
per-app compose files remain in place and unchanged, but should not be started
alongside the master stack (they would create duplicate containers on the same
volumes).

## 3. Application URLs

| Application | URL | Notes |
|---|---|---|
| Activepieces | http://localhost:8100 | workflow orchestrator, Swiggy E2E flows |
| Chatwoot | http://localhost:8200 | support desk (`127.0.0.1` and `host.docker.internal` both work) |
| InvenTree | http://localhost:8300 | HTTP; https://localhost:8343 (Caddy) |
| Invoice Ninja | http://localhost:8400 | nginx → php-fpm |
| Twenty CRM | http://localhost:8500 | `SERVER_URL` = `http://localhost:8500` |

Cross-container reachability (verified): the Activepieces worker can reach all
four other apps via `http://host.docker.internal:<port>` and itself via
`http://activepieces-app`.

## 4. Swiggy E2E workflow compatibility

- Scripts use the same five host ports (defaults in `scripts/*.py`).
- Four call sites were updated from `docker compose -p <project> exec …` to
  plain `docker exec <pinned-container> …`, because one Compose project (`crm`)
  can no longer be addressed under the old per-app project names:
  - `scripts/seed_chatwoot.py`
  - `scripts/swiggy_seed_chatwoot.py`
  - `scripts/build_and_run_e2e.py` (`_chatwoot_runner_cmd`)
  - `scripts/seed_invoiceninja.py`
- All other scripts (HTTP seeds, `verify_counts.py`, the E2E builder itself)
  needed no changes.
- `python3 scripts/verify_counts.py` → **ALL PASS** after migration (see §5).
- The full re-run `python3 scripts/build_and_run_e2e.py` was not executed (it
  deletes and recreates E2E-tagged records); its exec helper is updated and
  ready.

## 5. Verification report (2026-12-30)

| Check | Result |
|---|---|
| `docker compose config -q` | ✅ valid (only pre-existing "unset S3 var" warnings, same as original Twenty run) |
| Service definitions | ✅ 21 services — 5 apps × (app + workers + db + cache) |
| Port conflicts | ✅ 8100/8200/8300/8343/8400/8500 all free before start; no overlap with the running `arivien` stack (8443–8445) |
| Persistent volumes | ✅ all 10 named volumes bound by original names; InvenTree bind mount path unchanged (74 MB PGDATA intact); no volume created, removed or renamed |
| Container removal | ✅ 21 audited exited containers removed with plain `docker rm` (no `-v`); volumes verified unchanged afterwards |
| `docker compose up -d` | ✅ all 21 containers started (Twenty worker needed one follow-up `up -d tw-worker`, known behaviour) |
| Container health | ✅ all healthchecks healthy; AP worker self-healed 4 startup-race socket retries |
| Host HTTP | ✅ 8100/8200/8300/8400/8500 → HTTP 200 |
| Worker → host HTTP | ✅ AP worker reaches all four apps via `host.docker.internal` (200) |
| DNS aliases | ✅ `redis`/`postgres`/`db`/`app` resolve correctly inside each app's network |
| Swiggy data | ✅ `scripts/verify_counts.py` → **ALL PASS**: Activepieces 142, Chatwoot 142, InvenTree 130, Invoice Ninja 142, Twenty 132 records; all cross-stack FK checks and E2E run `2a1M5NAIursdvIGVwlA7P` = SUCCEEDED |

**Known caveats**

- **RAM**: all five stacks plus the unrelated `arivien` stack need ~13 GiB of
  the 14 GiB host; ~1 GiB was free at verification time. If the host runs out
  of memory, stop the `arivien` stack or individual CRM services first —
  `docker compose down` (no `-v`) is always safe.
- The old per-app networks (`chatwoot_default`, `twenty_default`, …) still
  exist but are empty and unused; they hold no data and can be removed with
  `docker network rm` if desired.
- Activepieces' AI model-catalog warning (`cdn.activepieces.com`) is a
  pre-existing external-fetch issue, unrelated to this stack.

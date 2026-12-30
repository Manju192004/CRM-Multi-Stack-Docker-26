#!/usr/bin/env python3
"""Independent pass/fail verification of all 5 stacks (counts + cross-stack IDs).

Run while every stack is up:
    python3 scripts/verify_counts.py
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPTS_DIR, "swiggy_data")
REPO_ROOT = os.path.dirname(SCRIPTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)

import seed_chatwoot
import seed_inventree
import seed_invoiceninja
import seed_twenty

AP_BASE = os.environ.get("ACTIVEPIECES_URL", "http://localhost:8100").rstrip("/")
CW_BASE = os.environ.get("CHATWOOT_URL", "http://127.0.0.1:8200").rstrip("/")
IT_BASE = os.environ.get("INVENTREE_URL", "http://localhost:8300").rstrip("/")
IN_BASE = os.environ.get("INVOICENINJA_URL", "http://localhost:8400").rstrip("/")
TW_BASE = os.environ.get("TWENTY_URL", "http://localhost:8500").rstrip("/")

MIN_RECORDS, MAX_RECORDS = 100, 200


def req(url, method="GET", body=None, headers=None):
    hdrs = {"Accept": "application/json"}
    if body is not None:
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"raw": raw}
    except Exception as e:  # connection refused / DNS
        return 0, {"error": str(e)}


def health(url):
    """Return the HTTP status only (some health endpoints return HTML, not JSON)."""
    try:
        r = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def collect():
    results = {}

    # --- Activepieces ---
    st, auth = req(f"{AP_BASE}/api/v1/authentication/sign-in", "POST",
                   {"email": os.environ.get("AP_ADMIN_EMAIL", "admin@vinten-demo.com"),
                    "password": os.environ.get("AP_ADMIN_PASSWORD", "VintenAdmin!2026")})
    if st != 200:
        results["activepieces"] = {"error": f"auth {st} {auth}"}
    else:
        tok, pid = auth["token"], auth["projectId"]
        hdr = {"Authorization": f"Bearer {tok}"}
        _, flows = req(f"{AP_BASE}/api/v1/flows?projectId={pid}&limit=100", headers=hdr)
        _, tables = req(f"{AP_BASE}/api/v1/tables?projectId={pid}&limit=100", headers=hdr)
        table_rows = {}
        total_rows = 0
        for tb in tables.get("data", []):
            rows, cursor = [], None
            while True:
                qs = f"?tableId={tb['id']}&limit=100" + (f"&cursor={cursor}" if cursor else "")
                st_r, recs = req(f"{AP_BASE}/api/v1/records{qs}", headers=hdr)
                if st_r != 200:
                    break
                page_rows = recs if isinstance(recs, list) else (recs.get("data") or [])
                rows.extend(page_rows)
                cursor = (recs.get("nextCursor") if isinstance(recs, dict) else None) if not isinstance(recs, list) else None
                if not cursor or not page_rows or len(rows) > 2000:
                    break
            table_rows[tb["name"]] = len(rows)
            total_rows += len(rows)
        n_flows = len(flows.get("data", []))
        results["activepieces"] = {
            "health": health(f"{AP_BASE}/api/v1/health"),
            "flows": n_flows,
            "table_rows": table_rows,
            "table_rows_total": total_rows,
            "total": n_flows + total_rows,
        }

    # --- Chatwoot ---
    st_cw, cw_info = (200, None)
    try:
        cw_info = seed_chatwoot.bootstrap_admin_and_token()
    except Exception as e:
        results["chatwoot"] = {"error": str(e)}
    if cw_info:
        aid, tok = cw_info["account_id"], cw_info["token"]
        page, contacts = 1, 0
        while True:
            st, ct = req(f"{CW_BASE}/api/v1/accounts/{aid}/contacts?page={page}", headers={"api_access_token": tok})
            payload = ct.get("payload") or []
            if st != 200 or not payload:
                break
            contacts += len(payload)
            page += 1
            if page > 50:
                break
        st, convs = req(f"{CW_BASE}/api/v1/accounts/{aid}/conversations/meta?status=all",
                        headers={"api_access_token": tok})
        n_convs = (convs.get("meta") or {}).get("all_count", 0)
        results["chatwoot"] = {
            "health": health(f"{CW_BASE}/api"),
            "contacts": contacts,
            "conversations": n_convs,
            "total": contacts + n_convs,
        }

    # --- InvenTree ---
    env = seed_inventree.load_env(os.path.join(REPO_ROOT, "InvenTree/contrib/container/.env"))
    basic = base64.b64encode(
        f"{env.get('INVENTREE_ADMIN_USER', 'admin')}:{env.get('INVENTREE_ADMIN_PASSWORD', '')}".encode()
    ).decode()
    st, tok = req(f"{IT_BASE}/api/user/token/?name=verify-{int(time.time())}",
                  headers={"Authorization": f"Basic {basic}"})
    if st != 200 or "token" not in tok:
        results["inventree"] = {"error": f"token {st} {tok}"}
    else:
        h = {"Authorization": f"Token {tok['token']}"}
        counts = {}
        for key, path in [("companies", "/api/company/?limit=1"), ("parts", "/api/part/?limit=1"),
                          ("stock_items", "/api/stock/?limit=1"), ("sales_orders", "/api/order/so/?limit=1")]:
            st_k, body = req(f"{IT_BASE}{path}", headers=h)
            counts[key] = body.get("count", -1) if st_k == 200 else -1
        results["inventree"] = {"health": health(f"{IT_BASE}/api/system/health/"), **counts,
                                "total": sum(v for v in counts.values() if v > 0)}

    # --- Invoice Ninja ---
    try:
        in_tok, _ = seed_invoiceninja.login()
        counts = {}
        for key, path in [("clients", "/api/v1/clients?per_page=1"), ("products", "/api/v1/products?per_page=1"),
                          ("invoices", "/api/v1/invoices?per_page=1")]:
            st_k, body = req(f"{IN_BASE}{path}", headers={"X-API-TOKEN": in_tok,
                                                          "X-Requested-With": "XMLHttpRequest"})
            counts[key] = (body.get("meta") or {}).get("pagination", {}).get("total", -1) if st_k == 200 else -1
        results["invoiceninja"] = {"health": health(f"{IN_BASE}/"), **counts,
                                   "total": sum(v for v in counts.values() if v > 0)}
    except Exception as e:
        results["invoiceninja"] = {"error": str(e)}

    # --- Twenty ---
    try:
        tw_tok = seed_twenty.bootstrap_workspace_token()
        import swiggy_seed_twenty as tw
        companies = tw.fetch_all("companies", tw_tok)
        people = tw.fetch_all("people", tw_tok)
        opps = tw.fetch_all("opportunities", tw_tok)
        results["twenty"] = {"health": health(f"{TW_BASE}/healthz"),
                             "companies": len(companies), "people": len(people),
                             "opportunities": len(opps),
                             "total": len(companies) + len(people) + len(opps)}
    except Exception as e:
        results["twenty"] = {"error": str(e)}

    return results


def cross_stack_checks(results):
    """Verify the seeded datasets share the same IDs across stacks."""
    with open(os.path.join(DATA_DIR, "swiggy_master.json"), encoding="utf-8") as f:
        data = json.load(f)
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    rest_ids = {r["swiggy_id"] for r in data["restaurants"]}
    cust_ids = {c["swiggy_id"] for c in data["customers"]}
    dp_ids = {d["swiggy_id"] for d in data["delivery_partners"]}
    item_ids = {i["swiggy_id"] for i in data["items"]}
    order_ids = {o["order_id"] for o in data["orders"]}
    ticket_ids = {t["ticket_id"] for t in data["tickets"]}
    inv_ids = {i["invoice_number"] for i in data["invoices"]}

    add("dataset generated", len(rest_ids) == 40 and len(item_ids) == 40,
        f"restaurants={len(rest_ids)} customers={len(cust_ids)} delivery_partners={len(dp_ids)} "
        f"items={len(item_ids)} orders={len(order_ids)} tickets={len(ticket_ids)} invoices={len(inv_ids)}")

    # every order references known merchant/customer/dp/item
    ok = all(o["merchant_id"] in rest_ids and o["customer_id"] in cust_ids
             and o["delivery_partner_id"] in dp_ids and o["item_id"] in item_ids for o in data["orders"])
    add("orders -> merchant/customer/delivery/item FKs", ok, f"{len(data['orders'])} orders")

    ok = all(t["order_id"] in order_ids and t["merchant_id"] in rest_ids
             and t["ticket_id"] in ticket_ids for t in data["tickets"])
    add("tickets -> order/merchant FKs", ok, f"{len(data['tickets'])} tickets")

    ok = all(i["order_id"] in order_ids and i["merchant_id"] in rest_ids
             and i["ticket_id"] in ticket_ids and i["item_id"] in item_ids for i in data["invoices"])
    add("invoices -> order/merchant/ticket/item FKs", ok, f"{len(data['invoices'])} invoices")

    # live cross-stack spot checks
    try:
        tw_tok = seed_twenty.bootstrap_workspace_token()
        import swiggy_seed_twenty as tw
        companies = tw.fetch_all("companies", tw_tok)
        names = {c.get("name") for c in companies}
        sample = list(rest_ids)[:10]
        matched = sum(1 for sid in sample if any(sid in (n or "") for n in names))
        add("Twenty companies carry SWG-REST ids", matched == len(sample),
            f"{matched}/{len(sample)} sampled restaurant ids found in Twenty")
    except Exception as e:
        add("Twenty companies carry SWG-REST ids", False, str(e))

    try:
        in_tok, _ = seed_invoiceninja.login()
        st, body = req(f"{IN_BASE}/api/v1/invoices?per_page=100",
                       headers={"X-API-TOKEN": in_tok, "X-Requested-With": "XMLHttpRequest"})
        nums = {i.get("number") for i in body.get("data", [])}
        matched = sum(1 for n in list(inv_ids)[:10] if n in nums)
        add("Invoice Ninja invoices carry SWG-INV numbers", matched == len(list(inv_ids)[:10]),
            f"{matched}/10 sampled invoice numbers found")
    except Exception as e:
        add("Invoice Ninja invoices carry SWG-INV numbers", False, str(e))

    e2e_path = os.path.join(DATA_DIR, "e2e_run_result.json")
    if os.path.exists(e2e_path):
        with open(e2e_path, encoding="utf-8") as f:
            e2e = json.load(f)
        ok = e2e.get("run_status") == "SUCCEEDED" and bool(e2e.get("created"))
        add("Activepieces E2E run", ok, f"run={e2e.get('run_id')} status={e2e.get('run_status')}")
    else:
        add("Activepieces E2E run", False, "no e2e_run_result.json")

    return checks


def main():
    results = collect()

    print("=" * 78)
    print("PER-STACK RECORD COUNTS")
    print("=" * 78)
    all_ok = True
    for stack, info in results.items():
        if "error" in info:
            print(f"  {stack:<16} ERROR: {info['error']}")
            all_ok = False
            continue
        total = info.get("total", -1)
        ok = MIN_RECORDS <= total <= MAX_RECORDS and info.get("health", 200) in (200, 302)
        all_ok &= ok
        detail = ", ".join(f"{k}={v}" for k, v in info.items()
                           if k not in ("total", "health", "table_rows", "error"))
        if "table_rows" in info:
            detail += ", table_rows=" + json.dumps(info["table_rows"])
        print(f"  {stack:<16} total={total:<5} {'PASS' if ok else 'FAIL'}  (health={info.get('health')})  {detail}")

    print("=" * 78)
    print("CROSS-STACK CONSISTENCY")
    print("=" * 78)
    checks = cross_stack_checks(results)
    for c in checks:
        print(f"  {c['status']:<5} {c['check']}: {c['detail']}")
        all_ok &= c["status"] == "PASS"

    print("=" * 78)
    print("RESULT:", "ALL PASS" if all_ok else "FAILURES PRESENT")
    print("=" * 78)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())

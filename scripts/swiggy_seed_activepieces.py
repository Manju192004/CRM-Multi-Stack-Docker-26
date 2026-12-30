#!/usr/bin/env python3
import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("ACTIVEPIECES_URL", "http://localhost:8100").rstrip("/")
DATA_PATH = os.path.join(os.path.dirname(__file__), "swiggy_data", "swiggy_master.json")
EMAIL = os.environ.get("AP_ADMIN_EMAIL", "admin@vinten-demo.com")
PASSWORD = os.environ.get("AP_ADMIN_PASSWORD", "VintenAdmin!2026")

SWIGGY_FLOW_NAMES = [
    "Swiggy New Restaurant Onboarding Sync",
    "Swiggy Order Confirmation & Kitchen KOT",
    "Swiggy Delivery Partner Dispatch Alert",
    "Swiggy Packaging Low-Stock Replenishment",
    "Swiggy Customer Ticket Escalation Router",
    "Swiggy Weekly Merchant Payout Settlement",
    "Swiggy Tamper Seal Quality Audit",
    "Swiggy Swiggy-One VIP SLA Monitor",
    "Swiggy Evening Peak Surge Capacity Check",
    "Swiggy Merchant Invoice Auto-Reconciler",
]


def req(method, path, body=None, token=None):
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"raw": raw}


def create_table_with_records(project_id, token, name, columns, rows):
    st, table = req("POST", "/api/v1/tables", {"projectId": project_id, "name": name}, token=token)
    assert st in (200, 201), f"Create table {name} failed: {st} {table}"
    table_id = table["id"]

    field_ids = {}
    for col_name, col_type in columns:
        st_f, fld = req(
            "POST",
            "/api/v1/fields",
            {"name": col_name, "type": col_type, "tableId": table_id},
            token=token,
        )
        assert st_f in (200, 201), f"Create field {col_name} failed: {st_f} {fld}"
        field_ids[col_name] = fld["id"]

    records_payload = []
    for row in rows:
        cells = [{"fieldId": field_ids[col_name], "value": str(row[col_name])} for col_name, _ in columns]
        records_payload.append(cells)

    # Batch create in chunks of 25
    created = 0
    for idx in range(0, len(records_payload), 25):
        chunk = records_payload[idx:idx + 25]
        st_r, res_r = req(
            "POST",
            "/api/v1/records",
            {"tableId": table_id, "records": chunk},
            token=token,
        )
        assert st_r in (200, 201), f"Create records in {name} failed: {st_r} {res_r}"
        created += len(res_r)

    return {"table_id": table_id, "fields": field_ids, "count": created}


def main():
    st, health = req("GET", "/api/v1/health")
    print(f"Activepieces health: {st} {health}")
    assert st == 200

    st, auth = req("POST", "/api/v1/authentication/sign-in", {"email": EMAIL, "password": PASSWORD})
    if st != 200:
        st, auth = req(
            "POST",
            "/api/v1/authentication/sign-up",
            {"email": EMAIL, "password": PASSWORD, "firstName": "Swiggy", "lastName": "Ops", "trackEvents": False, "newsLetter": False},
        )
    assert st in (200, 201), f"Auth failed: {st} {auth}"
    token = auth["token"]
    project_id = auth["projectId"]

    # Delete existing flows
    st, existing_flows = req("GET", f"/api/v1/flows?projectId={project_id}&limit=100", token=token)
    assert st == 200
    for fl in existing_flows.get("data", []):
        st_d, _ = req("DELETE", f"/api/v1/flows/{fl['id']}", token=token)
        assert st_d in (200, 204), f"Delete flow {fl['id']} failed: {st_d}"
    print(f"Deleted {len(existing_flows.get('data', []))} existing flows")

    # Delete existing tables
    st, existing_tables = req("GET", f"/api/v1/tables?projectId={project_id}&limit=100", token=token)
    assert st == 200
    for tb in existing_tables.get("data", []):
        st_d, _ = req("DELETE", f"/api/v1/tables/{tb['id']}", token=token)
        assert st_d in (200, 204), f"Delete table {tb['id']} failed: {st_d}"
    print(f"Deleted {len(existing_tables.get('data', []))} existing tables")

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Seed 4 Swiggy Tables (40 + 30 + 50 + 10 = 130 records)
    t_merchants = create_table_with_records(
        project_id, token, "Swiggy Merchants",
        [("swiggy_id", "TEXT"), ("name", "TEXT"), ("city", "TEXT"), ("tier", "TEXT"), ("email", "TEXT")],
        [
            {"swiggy_id": r["swiggy_id"], "name": r["name"], "city": r["city"], "tier": r["tier"], "email": r["email"]}
            for r in data["restaurants"]
        ],
    )
    t_dps = create_table_with_records(
        project_id, token, "Swiggy Delivery Partners",
        [("swiggy_id", "TEXT"), ("name", "TEXT"), ("city", "TEXT"), ("vehicle", "TEXT"), ("hub_merchant_id", "TEXT"), ("status", "TEXT")],
        [
            {"swiggy_id": d["swiggy_id"], "name": d["full_name"], "city": d["city"], "vehicle": d["vehicle"], "hub_merchant_id": d["hub_restaurant_id"], "status": d["status"]}
            for d in data["delivery_partners"]
        ],
    )
    t_orders = create_table_with_records(
        project_id, token, "Swiggy Orders",
        [("order_id", "TEXT"), ("merchant_id", "TEXT"), ("customer_id", "TEXT"), ("delivery_partner_id", "TEXT"), ("item_id", "TEXT"), ("amount_inr", "NUMBER"), ("status", "TEXT")],
        [
            {"order_id": o["order_id"], "merchant_id": o["merchant_id"], "customer_id": o["customer_id"], "delivery_partner_id": o["delivery_partner_id"], "item_id": o["item_id"], "amount_inr": o["amount_inr"], "status": o["status"]}
            for o in data["orders"]
        ],
    )
    t_events = create_table_with_records(
        project_id, token, "Swiggy Automation Events",
        [("event_id", "TEXT"), ("merchant_id", "TEXT"), ("ticket_id", "TEXT"), ("item_id", "TEXT"), ("invoice_id", "TEXT"), ("status", "TEXT")],
        [
            {
                "event_id": f"SWG-AUTO-{i:03d}",
                "merchant_id": data["orders"][i - 1]["merchant_id"],
                "ticket_id": data["tickets"][i - 1]["ticket_id"],
                "item_id": data["orders"][i - 1]["item_id"],
                "invoice_id": data["invoices"][i - 1]["invoice_number"],
                "status": "SYNCED",
            }
            for i in range(1, 11)
        ],
    )

    # Seed 10 Swiggy Automation Flows
    flow_ids = []
    for fname in SWIGGY_FLOW_NAMES:
        st_fl, fl = req("POST", "/api/v1/flows", {"displayName": fname, "projectId": project_id}, token=token)
        assert st_fl in (200, 201), f"Create flow {fname} failed: {st_fl} {fl}"
        flow_ids.append(fl["id"])

    # Verify totals
    total_rows = t_merchants["count"] + t_dps["count"] + t_orders["count"] + t_events["count"]
    total_records = total_rows + len(flow_ids)
    meta = {
        "project_id": project_id,
        "tables": {
            "Swiggy Merchants": t_merchants,
            "Swiggy Delivery Partners": t_dps,
            "Swiggy Orders": t_orders,
            "Swiggy Automation Events": t_events,
        },
        "flow_count": len(flow_ids),
    }
    with open(os.path.join(os.path.dirname(__file__), "swiggy_data", "activepieces_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(
        f"Activepieces final counts: table_rows={total_rows} "
        f"(merchants={t_merchants['count']}, dps={t_dps['count']}, orders={t_orders['count']}, events={t_events['count']}), "
        f"flows={len(flow_ids)}, total={total_records}"
    )
    assert 100 <= total_records <= 200


if __name__ == "__main__":
    main()

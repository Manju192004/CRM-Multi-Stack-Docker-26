#!/usr/bin/env python3
import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("INVOICENINJA_URL", "http://localhost:8400").rstrip("/")
DATA_PATH = os.path.join(os.path.dirname(__file__), "swiggy_data", "swiggy_master.json")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(__file__))
import seed_invoiceninja


def req(method, path, body=None, token=None, password=None):
    headers = {
        "Accept": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["X-API-TOKEN"] = token
    if password:
        headers["X-API-PASSWORD"] = password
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


def fetch_all(endpoint, token):
    rows = []
    page = 1
    while True:
        st, res = req("GET", f"{endpoint}?per_page=100&page={page}&status=active", token=token)
        assert st == 200, f"GET {endpoint} failed: {st} {res}"
        batch = res.get("data", [])
        rows.extend(batch)
        pag = (res.get("meta") or {}).get("pagination") or {}
        if page >= pag.get("total_pages", 1):
            break
        page += 1
    return rows


def main():
    token, email = seed_invoiceninja.login()
    print(f"Authenticated: email={email}")
    password = os.environ.get("IN_PASSWORD") or seed_invoiceninja.load_env(
        os.path.join(REPO_ROOT, "invoiceninja/.env")
    ).get("IN_PASSWORD", "")

    # 1. Purge all existing clients (which cascades their invoices) and delete existing products
    existing_clients = fetch_all("/api/v1/clients", token)
    for cl in existing_clients:
        st_p, res_p = req("POST", f"/api/v1/clients/{cl['id']}/purge", {}, token=token, password=password)
        if st_p not in (200, 204):
            req("DELETE", f"/api/v1/clients/{cl['id']}", token=token)

    existing_products = fetch_all("/api/v1/products", token)
    for pr in existing_products:
        req("DELETE", f"/api/v1/products/{pr['id']}", token=token)

    existing_invoices = fetch_all("/api/v1/invoices", token)
    for inv in existing_invoices:
        req("DELETE", f"/api/v1/invoices/{inv['id']}", token=token)

    print(
        f"Cleaned Invoice Ninja: clients={len(existing_clients)}, "
        f"products={len(existing_products)}, remaining_invoices={len(existing_invoices)}"
    )

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 2. Seed 40 Swiggy Restaurant Clients
    client_map = {}
    for r in data["restaurants"]:
        st_c, cl = req(
            "POST",
            "/api/v1/clients",
            {
                "name": r["display_name"],
                "id_number": r["swiggy_id"],
                "phone": r["phone"],
                "website": r["domain"],
                "address1": r["street"],
                "city": r["city"],
                "state": r["state"],
                "postal_code": r["pin"],
                "public_notes": f"Swiggy Partner Tier: {r['tier']}",
                "contacts": [
                    {
                        "first_name": r["owner_first"],
                        "last_name": r["owner_last"],
                        "email": r["email"],
                        "phone": r["phone"],
                    }
                ],
            },
            token=token,
        )
        assert st_c in (200, 201), f"Create client {r['swiggy_id']} failed: {st_c} {cl}"
        client_map[r["swiggy_id"]] = cl["data"]["id"]
    print(f"Created clients: {len(client_map)}")

    # 3. Seed 40 Swiggy Catalog Products
    product_count = 0
    for item in data["items"]:
        st_p, pr = req(
            "POST",
            "/api/v1/products",
            {
                "product_key": f"{item['swiggy_id']} - {item['name']}",
                "notes": f"{item['description']} [{item['category']}]",
                "cost": item["cost_inr"],
                "price": item["price_inr"],
                "quantity": 1,
            },
            token=token,
        )
        assert st_p in (200, 201), f"Create product {item['swiggy_id']} failed: {st_p} {pr}"
        product_count += 1
    print(f"Created products: {product_count}")

    # 4. Seed 60 Invoices (SWG-INV-001..060)
    invoice_count = 0
    for inv in data["invoices"]:
        st_i, res_i = req(
            "POST",
            "/api/v1/invoices",
            {
                "client_id": client_map[inv["merchant_id"]],
                "number": inv["invoice_number"],
                "date": "2026-12-29",
                "due_date": "2027-01-12",
                "po_number": inv["order_id"],
                "public_notes": f"Swiggy Order: {inv['order_id']} | Ticket: {inv['ticket_id']} | Merchant: {inv['merchant_id']}",
                "line_items": [
                    {
                        "product_key": f"{inv['item_id']} - {inv['item_name']}",
                        "notes": f"Swiggy Supply Dispatch for {inv['order_id']}",
                        "cost": inv["cost"],
                        "quantity": inv["qty"],
                    }
                ],
            },
            token=token,
        )
        assert st_i in (200, 201), f"Create invoice {inv['invoice_number']} failed: {st_i} {res_i}"
        invoice_count += 1
    print(f"Created invoices: {invoice_count}")

    c_final = len(fetch_all("/api/v1/clients", token))
    p_final = len(fetch_all("/api/v1/products", token))
    i_final = len(fetch_all("/api/v1/invoices", token))
    total = c_final + p_final + i_final
    meta = {"token": token, "clients": c_final, "products": p_final, "invoices": i_final}
    with open(os.path.join(os.path.dirname(__file__), "swiggy_data", "invoiceninja_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"Invoice Ninja final counts: clients={c_final}, products={p_final}, invoices={i_final}, total={total}")
    assert 100 <= total <= 200


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE_URL = os.environ.get("INVENTREE_URL", "http://localhost:8300").rstrip("/")
DATA_PATH = os.path.join(os.path.dirname(__file__), "swiggy_data", "swiggy_master.json")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(__file__))
import seed_inventree


def req(method, path, body=None, headers=None):
    hdrs = {"Accept": "application/json"}
    if body is not None:
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=hdrs, method=method)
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


def get_rows(path, headers):
    st, res = req("GET", path, headers=headers)
    assert st == 200, f"GET {path} failed: {st} {res}"
    if isinstance(res, dict) and "results" in res:
        return res["results"], res.get("count", len(res["results"]))
    return res, len(res)


def main():
    env = seed_inventree.load_env(os.path.join(REPO_ROOT, "InvenTree/contrib/container/.env"))
    user = os.environ.get("INVENTREE_ADMIN_USER", env.get("INVENTREE_ADMIN_USER", "admin"))
    password = os.environ.get("INVENTREE_ADMIN_PASSWORD", env.get("INVENTREE_ADMIN_PASSWORD", ""))

    st, health = req("GET", "/api/system/health/")
    print(f"InvenTree health: {st} {health}")
    assert st == 200

    basic = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    # InvenTree rejects a token name that already exists (400 "Token is not newly
    # created"), so use a unique name per run to stay idempotent across re-runs.
    st, tok = 0, {}
    for attempt in range(5):
        name = f"swiggy-seed-{int(time.time())}-{attempt}"
        st, tok = req("GET", f"/api/user/token/?name={name}", headers={"Authorization": f"Basic {basic}"})
        if st == 200 and "token" in tok:
            break
    assert st == 200 and "token" in tok, f"Token error: {st} {tok}"
    auth_hdr = {"Authorization": f"Token {tok['token']}"}

    # 0. Make sure INR is an allowed currency (Swiggy dataset is INR-denominated).
    st_set, settings = req("GET", "/api/settings/global/?limit=500", headers=auth_hdr)
    if st_set == 200:
        if isinstance(settings, list):
            rows = settings
        elif isinstance(settings, dict):
            rows = settings.get("results") or ([settings] if settings.get("key") else [])
        else:
            rows = []
        for row in rows:
            if row.get("key") == "CURRENCY_CODES" and "INR" not in (row.get("value") or ""):
                new_val = "INR," + row["value"]
                st_pu, res_pu = req(
                    "PATCH",
                    # lookup field is the setting key, not the numeric pk
                    f"/api/settings/global/{row['key']}/",
                    {"value": new_val},
                    headers=auth_hdr,
                )
                print(f"Enabled INR currency: HTTP {st_pu} -> {res_pu if st_pu != 200 else new_val}")

    # 1. Delete existing sales orders, stock items, parts, categories, companies
    so_rows, _ = get_rows("/api/order/so/?limit=500", auth_hdr)
    for so in so_rows:
        req("POST", f"/api/order/so/{so['pk']}/cancel/", {}, headers=auth_hdr)
        st_d, _ = req("DELETE", f"/api/order/so/{so['pk']}/", headers=auth_hdr)
        assert st_d in (200, 204), f"Delete SO {so['pk']} failed: {st_d}"

    stock_rows, _ = get_rows("/api/stock/?limit=500", auth_hdr)
    for sk in stock_rows:
        st_d, _ = req("DELETE", f"/api/stock/{sk['pk']}/", headers=auth_hdr)
        assert st_d in (200, 204), f"Delete Stock {sk['pk']} failed: {st_d}"

    part_rows, _ = get_rows("/api/part/?limit=500", auth_hdr)
    for pt in part_rows:
        if pt.get("active"):
            req("PATCH", f"/api/part/{pt['pk']}/", {"active": False}, headers=auth_hdr)
        st_d, res_d = req("DELETE", f"/api/part/{pt['pk']}/", headers=auth_hdr)
        assert st_d in (200, 204), f"Delete Part {pt['pk']} failed: {st_d} {res_d}"

    cat_rows, _ = get_rows("/api/part/category/?limit=200", auth_hdr)
    for ct in sorted(cat_rows, key=lambda x: x.get("level", 0), reverse=True):
        # InvenTree requires these cascade flags on DELETE, otherwise 400.
        st_dc, res_dc = req(
            "DELETE",
            f"/api/part/category/{ct['pk']}/",
            {"delete_child_categories": True, "delete_parts": True},
            headers=auth_hdr,
        )
        if st_dc not in (200, 204):
            print(f"  [warn] could not delete category {ct['pk']} ({ct['name']}): {st_dc} {res_dc}")

    comp_rows, _ = get_rows("/api/company/?limit=500", auth_hdr)
    for cp in comp_rows:
        st_d, _ = req("DELETE", f"/api/company/{cp['pk']}/", headers=auth_hdr)
        assert st_d in (200, 204), f"Delete Company {cp['pk']} failed: {st_d}"

    print(
        f"Deleted existing InvenTree records: sales_orders={len(so_rows)}, "
        f"stock_items={len(stock_rows)}, parts={len(part_rows)}, companies={len(comp_rows)}"
    )

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 2. Ensure stock location
    locs, _ = get_rows("/api/stock/location/?limit=50", auth_hdr)
    loc_id = None
    for l in locs:
        if l["name"] == "Swiggy Bengaluru Central Hub":
            loc_id = l["pk"]
            break
    if not loc_id:
        st_l, loc = req(
            "POST",
            "/api/stock/location/",
            {"name": "Swiggy Bengaluru Central Hub", "description": "Central packaging & partner gear warehouse"},
            headers=auth_hdr,
        )
        assert st_l in (200, 201), f"Create location failed: {st_l} {loc}"
        loc_id = loc["pk"]

    # 3. Create part categories
    cat_map = {}
    for cname in ["Packaging", "Delivery Gear", "Kitchen Supplies", "Cloud Kitchen Ingredients"]:
        st_c, cat = req("POST", "/api/part/category/", {"name": cname, "description": f"Swiggy {cname}"}, headers=auth_hdr)
        assert st_c in (200, 201), f"Create category {cname} failed: {st_c} {cat}"
        cat_map[cname] = cat["pk"]

    # 4. Create 20 companies (15 merchant customers + 5 packaging/supply vendors)
    company_map = {}
    for r in data["restaurants"][:15]:
        st_cp, cp = req(
            "POST",
            "/api/company/",
            {
                "name": f"{r['name']} ({r['swiggy_id']})",
                "description": f"Swiggy Merchant Partner {r['swiggy_id']} - {r['city']}",
                "website": r["domain"],
                "email": r["email"],
                "phone": r["phone"],
                "is_customer": True,
                "is_supplier": False,
                "currency": "INR",
            },
            headers=auth_hdr,
        )
        assert st_cp in (200, 201), f"Create customer company failed: {st_cp} {cp}"
        company_map[r["swiggy_id"]] = cp["pk"]

    for sup in data["suppliers"]:
        st_cp, cp = req(
            "POST",
            "/api/company/",
            {
                "name": f"{sup['name']} ({sup['swiggy_id']})",
                "description": f"Swiggy Approved Vendor {sup['swiggy_id']}",
                "email": sup["email"],
                "is_customer": False,
                "is_supplier": True,
                "currency": "INR",
            },
            headers=auth_hdr,
        )
        assert st_cp in (200, 201), f"Create supplier failed: {st_cp} {cp}"
        company_map[sup["swiggy_id"]] = cp["pk"]
    print(f"Created companies: {len(company_map)}")

    # 5. Create 40 Parts + 40 Stock Items
    part_map = {}
    stock_created = 0
    for item in data["items"]:
        st_p, pt = req(
            "POST",
            "/api/part/",
            {
                "name": item["name"],
                "description": item["description"],
                "IPN": item["swiggy_id"],
                "category": cat_map[item["category"]],
                "active": True,
                "component": True,
                "purchaseable": True,
                "salable": True,
                "trackable": False,
            },
            headers=auth_hdr,
        )
        assert st_p in (200, 201), f"Create part {item['swiggy_id']} failed: {st_p} {pt}"
        part_pk = pt["pk"]
        part_map[item["swiggy_id"]] = part_pk

        st_sk, sk = req(
            "POST",
            "/api/stock/",
            {
                "part": part_pk,
                "location": loc_id,
                "quantity": item["initial_stock"],
                "batch": item["swiggy_id"],
                "notes": f"Initial Swiggy hub stock for {item['swiggy_id']}",
            },
            headers=auth_hdr,
        )
        assert st_sk in (200, 201), f"Create stock for {item['swiggy_id']} failed: {st_sk} {sk}"
        stock_created += 1

    print(f"Created parts: {len(part_map)}, stock_items: {stock_created}")

    # 6. Create 30 Sales Orders (linking SWG-ORD-001..030 to SWG-REST-001..015)
    so_created = 0
    for idx, ord_rec in enumerate(data["orders"][:30], start=1):
        rest_id = data["restaurants"][(idx - 1) % 15]["swiggy_id"]
        cust_pk = company_map[rest_id]
        st_so, so = req(
            "POST",
            "/api/order/so/",
            {
                "customer": cust_pk,
                "reference": f"SO-{idx:04d}",
                "customer_reference": ord_rec["order_id"],
                "description": f"Swiggy dispatch {ord_rec['order_id']} for {rest_id} ({ord_rec['item_id']})",
                "order_currency": "INR",
            },
            headers=auth_hdr,
        )
        assert st_so in (200, 201), f"Create SO {ord_rec['order_id']} failed: {st_so} {so}"
        so_pk = so["pk"]
        st_ln, ln = req(
            "POST",
            "/api/order/so-line/",
            {
                "order": so_pk,
                "part": part_map[ord_rec["item_id"]],
                "quantity": ord_rec["qty"],
                "sale_price": ord_rec["unit_price_inr"],
                "sale_price_currency": "INR",
                "reference": ord_rec["order_id"],
            },
            headers=auth_hdr,
        )
        assert st_ln in (200, 201), f"Create SO line for {ord_rec['order_id']} failed: {st_ln} {ln}"
        so_created += 1

    _, c_cnt = get_rows("/api/company/?limit=1", auth_hdr)
    _, p_cnt = get_rows("/api/part/?limit=1", auth_hdr)
    _, s_cnt = get_rows("/api/stock/?limit=1", auth_hdr)
    _, o_cnt = get_rows("/api/order/so/?limit=1", auth_hdr)
    total = c_cnt + p_cnt + s_cnt + o_cnt
    meta = {
        "location_id": loc_id,
        "companies": c_cnt,
        "parts": p_cnt,
        "stock_items": s_cnt,
        "sales_orders": o_cnt,
        "token": tok["token"],
    }
    with open(os.path.join(os.path.dirname(__file__), "swiggy_data", "inventree_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"InvenTree final counts: companies={c_cnt}, parts={p_cnt}, stock_items={s_cnt}, sales_orders={o_cnt}, total={total}")
    assert 100 <= total <= 200


if __name__ == "__main__":
    main()

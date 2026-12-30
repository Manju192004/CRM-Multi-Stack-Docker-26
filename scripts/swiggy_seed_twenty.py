#!/usr/bin/env python3
import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("TWENTY_URL", "http://localhost:8500").rstrip("/")
DATA_PATH = os.path.join(os.path.dirname(__file__), "swiggy_data", "swiggy_master.json")
sys.path.insert(0, os.path.dirname(__file__))
import seed_twenty


def req(method, path, body=None, token=None):
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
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


def fetch_all(obj_plural, token):
    items = []
    cursor = None
    while True:
        qs = f"?limit=100" + (f"&starting_after={cursor}" if cursor else "")
        st, res = req("GET", f"/rest/{obj_plural}{qs}", token=token)
        if st != 200:
            raise RuntimeError(f"GET /rest/{obj_plural} failed: {st} {res}")
        batch = (res.get("data") or {}).get(obj_plural, [])
        items.extend(batch)
        pi = res.get("pageInfo") or {}
        if not pi.get("hasNextPage") or not pi.get("endCursor"):
            break
        cursor = pi["endCursor"]
    return items


def delete_all(obj_plural, token):
    existing = fetch_all(obj_plural, token)
    for rec in existing:
        st, res = req("DELETE", f"/rest/{obj_plural}/{rec['id']}", token=token)
        if st not in (200, 204):
            raise RuntimeError(f"DELETE /rest/{obj_plural}/{rec['id']} failed: {st} {res}")
    print(f"Deleted {len(existing)} existing {obj_plural}")


def main():
    st, health = req("GET", "/healthz")
    print(f"Twenty health: {st} {health}")
    assert st == 200

    token = seed_twenty.bootstrap_workspace_token()

    # Delete existing records in dependency order
    for obj in ["opportunities", "people", "companies"]:
        delete_all(obj, token)

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1. Seed 40 Swiggy Restaurants (companies)
    company_map = {}
    company_payloads = []
    for r in data["restaurants"]:
        company_payloads.append({
            "name": r["display_name"],
            "domainName": {"primaryLinkUrl": r["domain"], "primaryLinkLabel": r["swiggy_id"]},
            "address": {
                "addressStreet1": r["street"],
                "addressCity": r["city"],
                "addressState": r["state"],
                "addressPostcode": r["pin"],
                "addressCountry": "India",
            },
            "annualRevenue": {"amountMicros": r["annual_revenue_inr"] * 1000000, "currencyCode": "INR"},
        })
    st, res = req("POST", "/rest/batch/companies", company_payloads, token=token)
    assert st in (200, 201), f"Batch companies failed: {st} {res}"
    created_companies = (res.get("data") or {}).get("createCompanies", [])
    for r, c in zip(data["restaurants"], created_companies):
        company_map[r["swiggy_id"]] = c["id"]
    print(f"Created companies: {len(created_companies)}")

    # 2. Seed 70 People (40 Customers + 30 Delivery Partners)
    person_map = {}
    people_payloads = []
    people_keys = []
    for c in data["customers"]:
        people_keys.append(c["swiggy_id"])
        people_payloads.append({
            "name": {"firstName": c["first_name"], "lastName": f"{c['last_name']} ({c['swiggy_id']})"},
            "emails": {"primaryEmail": c["email"]},
            "phones": {"primaryPhoneNumber": c["local_phone"], "primaryPhoneCallingCode": "+91", "primaryPhoneCountryCode": "IN"},
            "jobTitle": f"{c['swiggy_id']} | {c['tier']} Customer ({c['city']})",
            "companyId": company_map[c["preferred_restaurant_id"]],
        })
    for d in data["delivery_partners"]:
        people_keys.append(d["swiggy_id"])
        people_payloads.append({
            "name": {"firstName": d["first_name"], "lastName": f"{d['last_name']} ({d['swiggy_id']})"},
            "emails": {"primaryEmail": d["email"]},
            "phones": {"primaryPhoneNumber": d["local_phone"], "primaryPhoneCallingCode": "+91", "primaryPhoneCountryCode": "IN"},
            "jobTitle": f"{d['swiggy_id']} | Delivery Partner ({d['vehicle']}, {d['city']})",
            "companyId": company_map[d["hub_restaurant_id"]],
        })
    st, res = req("POST", "/rest/batch/people", people_payloads, token=token)
    assert st in (200, 201), f"Batch people failed: {st} {res}"
    created_people = (res.get("data") or {}).get("createPeople", [])
    for key, p in zip(people_keys, created_people):
        person_map[key] = p["id"]
    print(f"Created people: {len(created_people)}")

    # 3. Seed 20 Onboarding Opportunities
    opp_payloads = []
    for idx, opp in enumerate(data["opportunities"]):
        cust = data["customers"][idx]
        opp_payloads.append({
            "name": opp["name"],
            "stage": opp["stage"],
            "amount": {"amountMicros": opp["amount_inr"] * 1000000, "currencyCode": "INR"},
            "companyId": company_map[opp["merchant_id"]],
            "pointOfContactId": person_map[cust["swiggy_id"]],
        })
    st, res = req("POST", "/rest/batch/opportunities", opp_payloads, token=token)
    assert st in (200, 201), f"Batch opportunities failed: {st} {res}"
    created_opps = (res.get("data") or {}).get("createOpportunities", [])
    print(f"Created opportunities: {len(created_opps)}")

    # Verify final counts
    c_count = len(fetch_all("companies", token))
    p_count = len(fetch_all("people", token))
    o_count = len(fetch_all("opportunities", token))
    total = c_count + p_count + o_count
    print(f"Twenty final counts: companies={c_count}, people={p_count}, opportunities={o_count}, total={total}")
    assert 100 <= total <= 200


if __name__ == "__main__":
    main()

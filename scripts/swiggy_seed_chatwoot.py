#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("CHATWOOT_URL", "http://127.0.0.1:8200").rstrip("/")
DATA_PATH = os.path.join(os.path.dirname(__file__), "swiggy_data", "swiggy_master.json")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(__file__))
import seed_chatwoot


def req(method, path, body=None, token=None):
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["api_access_token"] = token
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


def main():
    st, health = req("GET", "/api")
    print(f"Chatwoot health: {st} {health}")
    assert st == 200

    info = seed_chatwoot.bootstrap_admin_and_token()
    account_id = info["account_id"]
    token = info["token"]

    # Delete all existing conversations and contacts synchronously
    cleanup_ruby = f"""
acct = Account.find({account_id})
conv_cnt = acct.conversations.count
cont_cnt = acct.contacts.count
acct.conversations.destroy_all
acct.contacts.destroy_all
puts "CLEANED_JSON=" + {{conversations: conv_cnt, contacts: cont_cnt}}.to_json
"""
    # Master stack (root docker-compose.yml, project "crm"): exec by pinned
    # container name instead of `docker compose -p chatwoot exec`.
    clean_cmd = [
        "docker", "exec", "chatwoot-rails",
        "bundle", "exec", "rails", "runner", cleanup_ruby,
    ]
    clean_out = subprocess.check_output(clean_cmd, text=True, stderr=subprocess.STDOUT)
    for line in clean_out.splitlines():
        if line.startswith("CLEANED_JSON="):
            print("Cleaned Chatwoot:", line.split("=", 1)[1])

    # Ensure API inbox exists
    st_ib, inboxes = req("GET", f"/api/v1/accounts/{account_id}/inboxes", token=token)
    assert st_ib == 200
    inbox_id = None
    for ib in inboxes.get("payload", []):
        if ib.get("name") == "Swiggy Support Desk":
            inbox_id = ib["id"]
            break
    if not inbox_id:
        st_new_ib, new_ib = req(
            "POST",
            f"/api/v1/accounts/{account_id}/inboxes",
            {"name": "Swiggy Support Desk", "channel": {"type": "api", "webhook_url": ""}},
            token=token,
        )
        assert st_new_ib in (200, 201), f"Create inbox failed: {st_new_ib} {new_ib}"
        inbox_id = new_ib["id"]
    print(f"Using inbox_id={inbox_id} (Swiggy Support Desk)")

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Seed 80 Contacts (40 Customers + 40 Merchant Partner Contacts)
    contact_id_map = {}
    for c in data["customers"]:
        st_p, resp = req(
            "POST",
            f"/api/v1/accounts/{account_id}/contacts",
            {
                "name": f"{c['full_name']} ({c['swiggy_id']})",
                "email": c["email"],
                "phone_number": c["phone"],
                "identifier": c["swiggy_id"],
                "custom_attributes": {
                    "swiggy_id": c["swiggy_id"],
                    "role": "customer",
                    "tier": c["tier"],
                    "city": c["city"],
                    "preferred_merchant": c["preferred_restaurant_id"],
                },
            },
            token=token,
        )
        assert st_p in (200, 201), f"Create customer contact failed: {st_p} {resp}"
        cid = resp["payload"]["contact"]["id"]
        contact_id_map[c["swiggy_id"]] = cid

    for r in data["restaurants"]:
        st_p, resp = req(
            "POST",
            f"/api/v1/accounts/{account_id}/contacts",
            {
                "name": f"{r['name']} ({r['swiggy_id']})",
                "email": r["email"],
                "phone_number": r["phone"],
                "identifier": r["swiggy_id"],
                "custom_attributes": {
                    "swiggy_id": r["swiggy_id"],
                    "role": "merchant_partner",
                    "tier": r["tier"],
                    "city": r["city"],
                },
            },
            token=token,
        )
        assert st_p in (200, 201), f"Create merchant contact failed: {st_p} {resp}"
        cid = resp["payload"]["contact"]["id"]
        contact_id_map[r["swiggy_id"]] = cid

    print(f"Created contacts: {len(contact_id_map)}")

    # Seed 60 Support Tickets (Conversations)
    conv_ids = []
    for t in data["tickets"]:
        cid = contact_id_map[t["contact_swiggy_id"]]
        st_cv, conv = req(
            "POST",
            f"/api/v1/accounts/{account_id}/conversations",
            {
                "inbox_id": inbox_id,
                "contact_id": cid,
                "source_id": f"src-{t['ticket_id']}",
                "status": "open",
                "custom_attributes": {
                    "ticket_id": t["ticket_id"],
                    "order_id": t["order_id"],
                    "merchant_id": t["merchant_id"],
                    "customer_id": t["customer_id"],
                    "delivery_partner_id": t["delivery_partner_id"],
                },
                "additional_attributes": {"subject": t["subject"]},
                "message": {"content": f"{t['subject']}\n{t['message']}", "message_type": "incoming"},
            },
            token=token,
        )
        assert st_cv in (200, 201), f"Create conversation failed for {t['ticket_id']}: {st_cv} {conv}"
        conv_ids.append(conv["id"])

    st_ct_chk, ct_chk = req("GET", f"/api/v1/accounts/{account_id}/contacts?page=1", token=token)
    st_cv_chk, cv_chk = req("GET", f"/api/v1/accounts/{account_id}/conversations/meta?status=all", token=token)
    c_total = ct_chk.get("meta", {}).get("count", 0)
    t_total = (cv_chk.get("meta") or {}).get("all_count", len(conv_ids))
    total = c_total + t_total
    meta = {"account_id": account_id, "inbox_id": inbox_id, "contacts": c_total, "conversations": t_total}
    with open(os.path.join(os.path.dirname(__file__), "swiggy_data", "chatwoot_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"Chatwoot final counts: contacts={c_total}, conversations={t_total}, total={total}")
    assert 100 <= total <= 200


if __name__ == "__main__":
    main()

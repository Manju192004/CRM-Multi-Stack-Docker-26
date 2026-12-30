#!/usr/bin/env python3
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPTS_DIR, "swiggy_data")
REPO_ROOT = os.path.dirname(SCRIPTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)

import seed_twenty
import swiggy_seed_twenty
import seed_chatwoot
import seed_inventree
import seed_invoiceninja

AP_BASE = os.environ.get("ACTIVEPIECES_URL", "http://localhost:8100").rstrip("/")
CW_BASE = os.environ.get("CHATWOOT_URL", "http://127.0.0.1:8200").rstrip("/")
IT_BASE = os.environ.get("INVENTREE_URL", "http://localhost:8300").rstrip("/")
IN_BASE = os.environ.get("INVOICENINJA_URL", "http://localhost:8400").rstrip("/")
TW_BASE = os.environ.get("TWENTY_URL", "http://localhost:8500").rstrip("/")

AP_EMAIL = os.environ.get("AP_ADMIN_EMAIL", "admin@vinten-demo.com")
AP_PASSWORD = os.environ.get("AP_ADMIN_PASSWORD", "VintenAdmin!2026")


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


def http_step(name, display_name, method, url, headers=None, query_params=None, body_json=None):
    settings = {
        "method": method,
        "url": url,
        "headers": headers or {},
        "queryParams": query_params or {},
        "authType": "NONE",
        "authFields": {},
        "body_type": "json" if body_json is not None else "none",
        "body": {"data": body_json} if body_json is not None else {},
        "response_is_binary": False,
        "use_proxy": False,
        "followRedirects": False,
        "failureMode": "continue_none",
    }
    return {
        "name": name,
        "displayName": display_name,
        "type": "PIECE",
        "valid": True,
        "settings": {
            "pieceName": "@activepieces/piece-http",
            "pieceVersion": "0.13.8",
            "actionName": "send_request",
            "input": settings,
            "propertySettings": {},
        },
    }


def add_action(flow_id, parent_step, action, ap_hdrs):
    st, res = req(
        f"{AP_BASE}/api/v1/flows/{flow_id}",
        "POST",
        {"type": "ADD_ACTION", "request": {"parentStep": parent_step, "action": action}},
        headers=ap_hdrs,
    )
    assert st == 200, f"ADD_ACTION {action['name']} failed: {st} {res}"
    return res


def cleanup_previous_e2e_records(tw_token, cw_account_id, cw_token, in_token, in_password):
    """Delete records written by earlier E2E runs so re-runs stay unique and counts stay exact."""
    removed = {"twenty_companies": 0, "twenty_opportunities": 0, "chatwoot_contacts": 0, "chatwoot_conversations": 0, "invoiceninja_clients": 0}

    def is_e2e_company(c):
        label = ((c.get("domainName") or {}).get("primaryLinkLabel")) or ""
        url = ((c.get("domainName") or {}).get("primaryLinkUrl")) or ""
        name = (c.get("name") or "").strip()
        return label.startswith("SWG-REST-E2E") or "swg-e2e" in url or name.startswith("[SWG-REST-E2E") or name in ("[]", "")

    for rec in swiggy_seed_twenty.fetch_all("opportunities", tw_token):
        if (rec.get("name") or "").startswith("[SWG-ONB-E2E]"):
            st_d, res_d = req(f"{TW_BASE}/rest/opportunities/{rec['id']}", "DELETE", headers={"Authorization": f"Bearer {tw_token}"})
            assert st_d in (200, 204), f"Delete E2E opportunity failed: {st_d} {res_d}"
            removed["twenty_opportunities"] += 1

    for rec in swiggy_seed_twenty.fetch_all("companies", tw_token):
        if is_e2e_company(rec):
            st_d, res_d = req(f"{TW_BASE}/rest/companies/{rec['id']}", "DELETE", headers={"Authorization": f"Bearer {tw_token}"})
            assert st_d in (200, 204), f"Delete E2E company failed: {st_d} {res_d}"
            removed["twenty_companies"] += 1

    page = 1
    while page <= 100:
        st_ct, ct = req(
            f"{CW_BASE}/api/v1/accounts/{cw_account_id}/contacts?page={page}",
            headers={"api_access_token": cw_token},
        )
        if st_ct != 200:
            break
        payload = ct.get("payload") or []
        if not payload:
            break
        for c in payload:
            if str(c.get("identifier") or "").startswith("SWG-REST-E2E"):
                st_d, res_d = req(
                    f"{CW_BASE}/api/v1/accounts/{cw_account_id}/contacts/{c['id']}",
                    "DELETE",
                    headers={"api_access_token": cw_token},
                )
                if st_d in (200, 204):
                    removed["chatwoot_contacts"] += 1
        page += 1

    conv_ruby = f"""
acct = Account.find({cw_account_id})
rows = acct.conversations.joins(:contact).where("contacts.identifier LIKE 'SWG-REST-E2E%'")
n = rows.count
rows.destroy_all
orphan_msgs = Message.where("source_id LIKE 'src-e2e-%'")
m = orphan_msgs.count
orphan_msgs.destroy_all
puts "E2E_CONV_JSON=" + {{conversations: n, messages: m}}.to_json
"""
    conv_out = subprocess.check_output(
        _chatwoot_runner_cmd(conv_ruby), text=True, stderr=subprocess.STDOUT
    )
    for line in conv_out.splitlines():
        if line.startswith("E2E_CONV_JSON="):
            removed["chatwoot_conversations"] = json.loads(line.split("=", 1)[1])["conversations"]

    st_cl, cl_res = req(
        f"{IN_BASE}/api/v1/clients?per_page=100&page=1",
        headers={"X-API-TOKEN": in_token, "X-Requested-With": "XMLHttpRequest"},
    )
    if st_cl == 200:
        for cl in cl_res.get("data", []):
            if str(cl.get("id_number") or "").startswith("SWG-REST-E2E"):
                st_d, res_d = req(
                    f"{IN_BASE}/api/v1/clients/{cl['id']}/purge",
                    "POST",
                    {},
                    headers={"X-API-TOKEN": in_token, "X-API-PASSWORD": in_password, "X-Requested-With": "XMLHttpRequest"},
                )
                if st_d in (200, 204):
                    removed["invoiceninja_clients"] += 1
    print(f"Cleaned previous E2E records: {removed}")
    return removed


def _chatwoot_runner_cmd(ruby):
    # Master stack (root docker-compose.yml, project "crm"): exec by pinned
    # container name instead of `docker compose -p chatwoot exec`.
    return [
        "docker", "exec", "chatwoot-rails",
        "bundle", "exec", "rails", "runner", ruby,
    ]


def main():
    # 1. Authenticate with all 5 stacks
    st, ap_auth = req(f"{AP_BASE}/api/v1/authentication/sign-in", "POST", {"email": AP_EMAIL, "password": AP_PASSWORD})
    assert st == 200, f"AP login failed: {st} {ap_auth}"
    ap_token = ap_auth["token"]
    project_id = ap_auth["projectId"]
    ap_hdrs = {"Authorization": f"Bearer {ap_token}"}

    with open(os.path.join(DATA_DIR, "activepieces_meta.json"), "r", encoding="utf-8") as f:
        ap_meta = json.load(f)
    events_table = ap_meta["tables"]["Swiggy Automation Events"]
    events_table_id = events_table["table_id"]
    events_fields = events_table["fields"]

    tw_token = seed_twenty.bootstrap_workspace_token()

    cw_info = seed_chatwoot.bootstrap_admin_and_token()
    cw_account_id = cw_info["account_id"]
    cw_token = cw_info["token"]
    with open(os.path.join(DATA_DIR, "chatwoot_meta.json"), "r", encoding="utf-8") as f:
        cw_inbox_id = json.load(f)["inbox_id"]

    it_env = seed_inventree.load_env(os.path.join(REPO_ROOT, "InvenTree/contrib/container/.env"))
    it_basic = base64.b64encode(
        f"{it_env.get('INVENTREE_ADMIN_USER', 'admin')}:{it_env.get('INVENTREE_ADMIN_PASSWORD', '')}".encode()
    ).decode()
    st_it, it_tok_res = req(
        f"{IT_BASE}/api/user/token/?name=swiggy-e2e-{int(time.time())}",
        headers={"Authorization": f"Basic {it_basic}"},
    )
    assert st_it == 200, f"InvenTree token failed: {st_it} {it_tok_res}"
    it_token = it_tok_res["token"]

    in_token, in_email = seed_invoiceninja.login()
    print(f"Invoice Ninja authenticated: {in_email}")
    in_password = os.environ.get("IN_PASSWORD") or seed_invoiceninja.load_env(
        os.path.join(REPO_ROOT, "invoiceninja/.env")
    ).get("IN_PASSWORD", "")

    # Unique suffix for this run (Twenty enforces a unique company domain)
    ts = int(time.time()) % 100000

    cleanup_previous_e2e_records(tw_token, cw_account_id, cw_token, in_token, in_password)

    # 2. Remove any previous E2E flow + E2E test records if re-running
    flow_name = "Swiggy E2E Onboarding to Fulfillment"
    st_fls, existing_flows = req(f"{AP_BASE}/api/v1/flows?projectId={project_id}&limit=100", headers=ap_hdrs)
    for fl in existing_flows.get("data", []):
        if fl.get("version", {}).get("displayName") == flow_name:
            req(f"{AP_BASE}/api/v1/flows/{fl['id']}", "DELETE", headers=ap_hdrs)

    # Create flow
    st_cf, flow = req(
        f"{AP_BASE}/api/v1/flows",
        "POST",
        {"displayName": flow_name, "projectId": project_id},
        headers=ap_hdrs,
    )
    assert st_cf in (200, 201), f"Create E2E flow failed: {st_cf} {flow}"
    flow_id = flow["id"]
    print(f"Created E2E flow: {flow_id} ({flow_name})")

    # Trigger: Catch Webhook
    st_tr, res_tr = req(
        f"{AP_BASE}/api/v1/flows/{flow_id}",
        "POST",
        {
            "type": "UPDATE_TRIGGER",
            "request": {
                "name": "trigger",
                "displayName": "Swiggy Onboarding Webhook",
                "type": "PIECE_TRIGGER",
                "valid": True,
                "settings": {
                    "pieceName": "@activepieces/piece-webhook",
                    "pieceVersion": "0.3.2",
                    "triggerName": "catch_webhook",
                    "input": {"authType": "none"},
                    "propertySettings": {},
                },
            },
        },
        headers=ap_hdrs,
    )
    assert st_tr == 200, f"UPDATE_TRIGGER failed: {st_tr} {res_tr}"

    # Step 1: Twenty CRM - Create Restaurant Company
    add_action(
        flow_id,
        "trigger",
        http_step(
            "step_1",
            "1. Twenty: Create Restaurant Lead",
            "POST",
            "http://host.docker.internal:8500/rest/companies",
            headers={"Authorization": f"Bearer {tw_token}"},
            body_json={
                "name": "[{{trigger['output']['body']['swiggy_id']}}] {{trigger['output']['body']['restaurant_name']}}",
                "domainName": {
                    "primaryLinkUrl": f"https://swg-e2e-{ts}.swiggy-partner.in",
                    "primaryLinkLabel": "{{trigger['output']['body']['swiggy_id']}}",
                },
                "address": {
                    "addressStreet1": "{{trigger['output']['body']['street']}}",
                    "addressCity": "{{trigger['output']['body']['city']}}",
                    "addressState": "{{trigger['output']['body']['state']}}",
                    "addressPostcode": "{{trigger['output']['body']['pin']}}",
                    "addressCountry": "India",
                },
                "annualRevenue": {"amountMicros": 6500000000000, "currencyCode": "INR"},
            },
        ),
        ap_hdrs,
    )

    # Step 2: Twenty CRM - Create Onboarding Opportunity
    add_action(
        flow_id,
        "step_1",
        http_step(
            "step_2",
            "2. Twenty: Create Onboarding Deal",
            "POST",
            "http://host.docker.internal:8500/rest/opportunities",
            headers={"Authorization": f"Bearer {tw_token}"},
            body_json={
                "name": "[SWG-ONB-E2E] {{trigger['output']['body']['restaurant_name']}} Partner Onboarding",
                "stage": "NEW",
                "amount": {"amountMicros": 45000000000, "currencyCode": "INR"},
                "companyId": "{{step_1['output']['body']['data']['createCompany']['id']}}",
            },
        ),
        ap_hdrs,
    )

    # Step 3: Chatwoot - Create Merchant Contact
    add_action(
        flow_id,
        "step_2",
        http_step(
            "step_3",
            "3. Chatwoot: Create Merchant Contact",
            "POST",
            f"http://host.docker.internal:8200/api/v1/accounts/{cw_account_id}/contacts",
            headers={"api_access_token": cw_token},
            body_json={
                "name": "{{trigger['output']['body']['restaurant_name']}} ({{trigger['output']['body']['swiggy_id']}})",
                "email": "{{trigger['output']['body']['owner_email']}}",
                "phone_number": "{{trigger['output']['body']['phone']}}",
                "identifier": "{{trigger['output']['body']['swiggy_id']}}",
                "custom_attributes": {
                    "swiggy_id": "{{trigger['output']['body']['swiggy_id']}}",
                    "role": "merchant_partner",
                    "city": "{{trigger['output']['body']['city']}}",
                },
            },
        ),
        ap_hdrs,
    )

    # Step 4: Chatwoot - Open Support Ticket
    add_action(
        flow_id,
        "step_3",
        http_step(
            "step_4",
            "4. Chatwoot: Open Onboarding Ticket",
            "POST",
            f"http://host.docker.internal:8200/api/v1/accounts/{cw_account_id}/conversations",
            headers={"api_access_token": cw_token},
            body_json={
                "inbox_id": cw_inbox_id,
                "contact_id": "{{step_3['output']['body']['payload']['contact']['id']}}",
                "source_id": "src-e2e-{{trigger['output']['body']['swiggy_id']}}",
                "status": "open",
                "custom_attributes": {
                    "swiggy_id": "{{trigger['output']['body']['swiggy_id']}}",
                    "twenty_company_id": "{{step_1['output']['body']['data']['createCompany']['id']}}",
                },
                "message": {
                    "content": "Onboarding ticket for {{trigger['output']['body']['restaurant_name']}} ({{trigger['output']['body']['swiggy_id']}}): verify {{trigger['output']['body']['pack_qty']}} units of {{trigger['output']['body']['item_ipn']}} packaging kit.",
                    "message_type": "incoming",
                },
            },
        ),
        ap_hdrs,
    )

    # Step 5: InvenTree - Query Packaging Part & Stock
    add_action(
        flow_id,
        "step_4",
        http_step(
            "step_5",
            "5. InvenTree: Check Packaging Stock",
            "GET",
            "http://host.docker.internal:8300/api/part/",
            headers={"Authorization": f"Token {it_token}"},
            query_params={"IPN": "{{trigger['output']['body']['item_ipn']}}"},
        ),
        ap_hdrs,
    )

    # Step 6: Code - Evaluate Inventory & Compute Kit Total
    code_src = """export const code = async (inputs) => {
  const raw = inputs.partBody;
  const rows = Array.isArray(raw) ? raw : (raw?.results ?? []);
  if (!rows.length) {
    throw new Error(`Part IPN ${inputs.ipn} not found in InvenTree`);
  }
  const part = rows[0];
  const inStock = Number(part.in_stock ?? 0);
  const reqQty = Number(inputs.packQty ?? 25);
  if (inStock < reqQty) {
    throw new Error(`Insufficient stock for ${part.IPN}: have ${inStock}, need ${reqQty}`);
  }
  const unitPrice = 18;
  return {
    part_pk: part.pk,
    ipn: part.IPN,
    part_name: part.name,
    in_stock: inStock,
    requested_qty: reqQty,
    unit_price_inr: unitPrice,
    total_inr: reqQty * unitPrice,
    stock_ok: true,
  };
};"""
    add_action(
        flow_id,
        "step_5",
        {
            "name": "step_6",
            "displayName": "6. Verify Stock & Price",
            "type": "CODE",
            "valid": True,
            "settings": {
                "input": {
                    "partBody": "{{step_5['output']['body']}}",
                    "ipn": "{{trigger['output']['body']['item_ipn']}}",
                    "packQty": "{{trigger['output']['body']['pack_qty']}}",
                },
                "sourceCode": {"code": code_src, "packageJson": "{}"},
                "errorHandlingOptions": {
                    "continueOnFailure": {"value": False},
                    "retryOnFailure": {"value": False},
                },
            },
        },
        ap_hdrs,
    )

    # Step 7: Invoice Ninja - Create Merchant Client
    add_action(
        flow_id,
        "step_6",
        http_step(
            "step_7",
            "7. Invoice Ninja: Create Client",
            "POST",
            "http://host.docker.internal:8400/api/v1/clients",
            headers={"X-API-TOKEN": in_token, "X-Requested-With": "XMLHttpRequest"},
            body_json={
                "name": "[{{trigger['output']['body']['swiggy_id']}}] {{trigger['output']['body']['restaurant_name']}}",
                "id_number": "{{trigger['output']['body']['swiggy_id']}}",
                "phone": "{{trigger['output']['body']['phone']}}",
                "city": "{{trigger['output']['body']['city']}}",
                "contacts": [
                    {
                        "first_name": "{{trigger['output']['body']['owner_first']}}",
                        "last_name": "{{trigger['output']['body']['owner_last']}}",
                        "email": "{{trigger['output']['body']['owner_email']}}",
                    }
                ],
            },
        ),
        ap_hdrs,
    )

    # Step 8: Invoice Ninja - Create Packaging Kit Invoice
    add_action(
        flow_id,
        "step_7",
        http_step(
            "step_8",
            "8. Invoice Ninja: Create Invoice",
            "POST",
            "http://host.docker.internal:8400/api/v1/invoices",
            headers={"X-API-TOKEN": in_token, "X-Requested-With": "XMLHttpRequest"},
            body_json={
                "client_id": "{{step_7['output']['body']['data']['id']}}",
                "number": "{{trigger['output']['body']['invoice_number']}}",
                "date": "2026-12-29",
                "due_date": "2027-01-12",
                "po_number": "{{trigger['output']['body']['order_id']}}",
                "public_notes": "E2E Onboarding | Twenty: {{step_1['output']['body']['data']['createCompany']['id']}} | Chatwoot Ticket: {{step_4['output']['body']['id']}} | InvenTree Stock: {{step_6['output']['in_stock']}}",
                "line_items": [
                    {
                        "product_key": "{{step_6['output']['ipn']}} - {{step_6['output']['part_name']}}",
                        "notes": "Swiggy Onboarding Packaging Kit",
                        "cost": "{{step_6['output']['unit_price_inr']}}",
                        "quantity": "{{step_6['output']['requested_qty']}}",
                    }
                ],
            },
        ),
        ap_hdrs,
    )

    # Step 9: Activepieces - Log Cross-System Event to Swiggy Automation Events Table
    add_action(
        flow_id,
        "step_8",
        http_step(
            "step_9",
            "9. Activepieces: Log Automation Record",
            "POST",
            "http://activepieces-app/api/v1/records",
            headers={"Authorization": f"Bearer {ap_token}"},
            body_json={
                "tableId": events_table_id,
                "records": [
                    [
                        {"fieldId": events_fields["event_id"], "value": "{{trigger['output']['body']['event_id']}}"},
                        {"fieldId": events_fields["merchant_id"], "value": "{{trigger['output']['body']['swiggy_id']}} ({{step_1['output']['body']['data']['createCompany']['id']}})"},
                        {"fieldId": events_fields["ticket_id"], "value": "CW-{{step_4['output']['body']['id']}}"},
                        {"fieldId": events_fields["item_id"], "value": "{{step_6['output']['ipn']}} (stock={{step_6['output']['in_stock']}})"},
                        {"fieldId": events_fields["invoice_id"], "value": "{{step_8['output']['body']['data']['number']}} ({{step_8['output']['body']['data']['id']}})"},
                        {"fieldId": events_fields["status"], "value": "E2E_COMPLETED"},
                    ]
                ],
            },
        ),
        ap_hdrs,
    )

    # 3. Publish the flow
    st_pub, pub = req(
        f"{AP_BASE}/api/v1/flows/{flow_id}",
        "POST",
        {"type": "LOCK_AND_PUBLISH", "request": {}},
        headers=ap_hdrs,
    )
    assert st_pub == 200, f"Publish failed: {st_pub} {pub}"
    print(f"Published E2E flow: status={pub.get('status')} version={pub.get('publishedVersionId')}")

    # 4. Trigger live webhook
    e2e_payload = {
        "event_id": f"SWG-AUTO-E2E-{ts}",
        "swiggy_id": f"SWG-REST-E2E-{ts}",
        "order_id": f"SWG-ORD-E2E-{ts}",
        "invoice_number": f"SWG-INV-E2E-{ts}",
        "restaurant_name": "Dakshin Express Koramangala",
        "city": "Bengaluru",
        "state": "Karnataka",
        "pin": "560034",
        "street": "80 Feet Road, Koramangala 4th Block",
        "owner_first": "Vikram",
        "owner_last": "Hegde",
        "owner_email": f"vikram.e2e.{ts}@swiggy-demo.in",
        "phone": f"+9198001{ts:05d}",
        "item_ipn": "SWG-ITEM-001",
        "pack_qty": 25,
    }
    st_wh, res_wh = req(f"{AP_BASE}/api/v1/webhooks/{flow_id}", "POST", e2e_payload)
    print(f"Webhook triggered: HTTP {st_wh} -> {res_wh}")
    assert st_wh in (200, 202, 204)

    # 5. Poll Activepieces Runs until finished
    run = None
    for _ in range(60):
        st_r, runs = req(f"{AP_BASE}/api/v1/flow-runs?projectId={project_id}&flowId={flow_id}&limit=5", headers=ap_hdrs)
        assert st_r == 200
        rows = runs.get("data", [])
        if rows:
            run = rows[0]
            if run.get("status") not in ("RUNNING", "QUEUED"):
                break
        time.sleep(1)

    assert run is not None, "No flow run appeared!"
    st_rd, run_detail = req(f"{AP_BASE}/api/v1/flow-runs/{run['id']}", headers=ap_hdrs)
    print(f"E2E Flow Run: id={run['id']} status={run['status']} duration={run.get('duration')}ms")

    # Save full execution artifact
    out = {
        "flow_id": flow_id,
        "flow_name": flow_name,
        "webhook_url": f"{AP_BASE}/api/v1/webhooks/{flow_id}",
        "trigger_payload": e2e_payload,
        "run_id": run["id"],
        "run_status": run["status"],
        "steps": run_detail.get("steps", {}),
    }
    out_path = os.path.join(DATA_DIR, "e2e_run_result.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"Saved E2E run details to {out_path}")
    assert run["status"] == "SUCCEEDED", f"E2E run failed: {json.dumps(run_detail, indent=2)[:2000]}"

    # 6. Verify every step really succeeded (failureMode=continue_none can hide step failures)
    steps_out = out["steps"]
    step_statuses = {name: (s or {}).get("status") for name, s in steps_out.items()}
    print(f"Step statuses: {step_statuses}")
    failed_steps = [n for n, s in step_statuses.items() if s != "SUCCEEDED"]
    assert not failed_steps, "Non-succeeded steps: " + json.dumps(
        {n: steps_out[n] for n in failed_steps}, indent=2
    )[:3000]

    def out_of(step, *path):
        node = (steps_out.get(step) or {}).get("output")
        for key in path:
            if not isinstance(node, dict):
                return None
            node = node.get(key)
        return node

    created = {
        "twenty_company_id": out_of("step_1", "body", "data", "createCompany", "id"),
        "twenty_opportunity_id": out_of("step_2", "body", "data", "createOpportunity", "id"),
        "chatwoot_contact_id": out_of("step_3", "body", "payload", "contact", "id"),
        "chatwoot_conversation_id": out_of("step_4", "body", "id"),
        "inventree_part_pk": (steps_out.get("step_6") or {}).get("output", {}).get("part_pk"),
        "inventree_stock": (steps_out.get("step_6") or {}).get("output", {}).get("in_stock"),
        "invoiceninja_client_id": out_of("step_7", "body", "data", "id"),
        "invoiceninja_invoice_number": out_of("step_8", "body", "data", "number"),
        "invoiceninja_invoice_id": out_of("step_8", "body", "data", "id"),
        "activepieces_record_written": out_of("step_9", "body"),
    }
    print("Cross-stack IDs created by the E2E run:")
    print(json.dumps(created, indent=2))
    missing = [k for k, v in created.items() if v in (None, "", []) and k != "activepieces_record_written"]
    assert not missing, f"Missing cross-stack IDs: {missing}"
    out["created"] = created
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("E2E PASSED: lead -> ticket -> inventory -> invoice -> automation record")


if __name__ == "__main__":
    main()

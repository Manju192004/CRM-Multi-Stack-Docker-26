#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("CHATWOOT_URL", "http://127.0.0.1:8200").rstrip("/")
PAYLOAD_PATH = os.environ.get(
    "PAYLOAD_PATH",
    os.path.join(os.path.dirname(__file__), "payloads", "chatwoot_contacts.json"),
)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMAIL = os.environ.get("CW_ADMIN_EMAIL", "admin@vinten-demo.com")
PASSWORD = os.environ.get("CW_ADMIN_PASSWORD", "VintenAdmin!2026")
ACCOUNT_NAME = os.environ.get("CW_ACCOUNT_NAME", "Vinten Demo")


def req(method: str, path: str, body=None, token=None):
    headers = {"Content-Type": "application/json"}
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


def bootstrap_admin_and_token():
    ruby = f"""
account = Account.find_or_create_by!(name: '{ACCOUNT_NAME}')
user = User.find_by(email: '{EMAIL}')
unless user
  user = User.new(
    email: '{EMAIL}',
    name: 'Vinten Admin',
    password: '{PASSWORD}',
    password_confirmation: '{PASSWORD}',
    type: 'SuperAdmin'
  )
  user.skip_confirmation! if user.respond_to?(:skip_confirmation!)
  user.save!
end
AccountUser.find_or_create_by!(account_id: account.id, user_id: user.id) do |au|
  au.role = :administrator
end
token = user.access_token || user.create_access_token!
puts "BOOTSTRAP_JSON=" + {{account_id: account.id, token: token.token}}.to_json
"""
    # Master stack (root docker-compose.yml, project "crm"): exec by pinned
    # container name instead of `docker compose -p chatwoot exec`.
    cmd = [
        "docker", "exec", "chatwoot-rails",
        "bundle", "exec", "rails", "runner", ruby,
    ]
    out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT)
    for line in out.splitlines():
        if line.startswith("BOOTSTRAP_JSON="):
            return json.loads(line.split("=", 1)[1])
    raise RuntimeError(f"Failed to parse bootstrap output:\n{out}")


def main():
    status, health = req("GET", "/api")
    print(f"Health /api: HTTP {status} -> {health}")
    if status != 200:
        sys.exit(1)

    token = os.environ.get("CHATWOOT_API_TOKEN")
    account_id = os.environ.get("CHATWOOT_ACCOUNT_ID")
    if not token or not account_id:
        info = bootstrap_admin_and_token()
        account_id = info["account_id"]
        token = info["token"]
    print(f"Authenticated: account_id={account_id}, email={EMAIL}")

    status, existing = req("GET", f"/api/v1/accounts/{account_id}/contacts?page=1", token=token)
    existing_emails = {
        c.get("email") for c in existing.get("payload", []) if c.get("email")
    } if status == 200 else set()
    print(f"Existing contacts: {len(existing_emails)}")

    with open(PAYLOAD_PATH, "r", encoding="utf-8") as f:
        contacts = json.load(f)

    created = 0
    for item in contacts:
        if item["email"] in existing_emails:
            print(f"  [skip] already exists: {item['email']}")
            continue
        status, resp = req(
            "POST",
            f"/api/v1/accounts/{account_id}/contacts",
            item,
            token=token,
        )
        if status in (200, 201):
            created += 1
            cid = resp.get("payload", {}).get("contact", {}).get("id")
            print(f"  [ok] created contact {cid}: {item['name']} <{item['email']}>")
        else:
            print(f"  [err] HTTP {status} for {item['email']}: {resp}")
            sys.exit(1)

    status, listed = req("GET", f"/api/v1/accounts/{account_id}/contacts?page=1", token=token)
    count = listed.get("meta", {}).get("count", len(listed.get("payload", [])))
    print(f"Summary: created={created}, total_contacts={count}")
    if count < len(contacts):
        sys.exit(1)


if __name__ == "__main__":
    main()

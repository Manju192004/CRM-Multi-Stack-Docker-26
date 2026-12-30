#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("INVOICENINJA_URL", "http://localhost:8400").rstrip("/")
PAYLOAD_PATH = os.environ.get(
    "PAYLOAD_PATH",
    os.path.join(os.path.dirname(__file__), "payloads", "invoiceninja_clients.json"),
)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_env(path):
    env = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def req(method: str, path: str, body=None, token=None):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    if token:
        headers["X-API-TOKEN"] = token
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


RESET_PW_PHP = (
    '$u = \\App\\Models\\User::where("email", "admin@example.com")->first();'
    'if ($u) { $u->password = \\Hash::make(env("IN_PW")); $u->save(); echo "reset"; }'
)


def reset_admin_password(password):
    """Reset the Invoice Ninja admin password inside the app container.

    The stored bcrypt hash can drift from invoiceninja/.env (e.g. when the stack
    was initialised through the setup wizard), which makes API login fail with
    400 "These credentials do not match our records".
    """
    # Master stack (root docker-compose.yml, project "crm"): exec by pinned
    # container name instead of `docker compose -p invoiceninja exec`.
    cmd = [
        "docker", "exec", "-e", f"IN_PW={password}",
        "invoiceninja-app", "php", "artisan", "tinker", "--execute", RESET_PW_PHP,
    ]
    out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT)
    return "reset" in out


def login(reset_on_failure=True):
    """Return a valid Invoice Ninja API token for the admin user."""
    env = load_env(os.path.join(REPO_ROOT, "invoiceninja/.env"))
    email = os.environ.get("IN_USER_EMAIL", env.get("IN_USER_EMAIL", "admin@example.com"))
    password = os.environ.get("IN_PASSWORD", env.get("IN_PASSWORD", ""))

    token = os.environ.get("INVOICENINJA_API_TOKEN")
    if token:
        return token, email

    status, login_resp = req("POST", "/api/v1/login", {"email": email, "password": password})
    if (status != 200 or not login_resp.get("data")) and reset_on_failure:
        print(f"Login failed (HTTP {status}), resetting admin password from .env ...")
        reset_admin_password(password)
        status, login_resp = req("POST", "/api/v1/login", {"email": email, "password": password})
    assert status == 200 and login_resp.get("data"), f"Login failed: {status} {login_resp}"
    return login_resp["data"][0]["token"]["token"], email


def main():
    token, email = login()
    print(f"Authenticated: email={email}")

    status, existing = req("GET", "/api/v1/clients?per_page=100", token=token)
    existing_names = {c.get("name") for c in existing.get("data", [])} if status == 200 else set()
    print(f"Existing clients: {len(existing_names)}")

    with open(PAYLOAD_PATH, "r", encoding="utf-8") as f:
        clients = json.load(f)

    created = 0
    for item in clients:
        if item["name"] in existing_names:
            print(f"  [skip] already exists: {item['name']}")
            continue
        status, resp = req("POST", "/api/v1/clients", item, token=token)
        if status in (200, 201):
            created += 1
            cid = resp.get("data", {}).get("id")
            print(f"  [ok] created client {cid}: {item['name']}")
        else:
            print(f"  [err] HTTP {status} for {item['name']}: {resp}")
            sys.exit(1)

    status, listed = req("GET", "/api/v1/clients?per_page=100", token=token)
    count = len(listed.get("data", []))
    total = listed.get("meta", {}).get("pagination", {}).get("total", count)
    print(f"Summary: created={created}, total_clients={total}")
    if total < len(clients):
        sys.exit(1)


if __name__ == "__main__":
    main()

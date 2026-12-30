#!/usr/bin/env python3
import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("ACTIVEPIECES_URL", "http://localhost:8100").rstrip("/")
PAYLOAD_PATH = os.environ.get(
    "PAYLOAD_PATH",
    os.path.join(os.path.dirname(__file__), "payloads", "activepieces_flows.json"),
)
EMAIL = os.environ.get("AP_ADMIN_EMAIL", "admin@vinten-demo.com")
PASSWORD = os.environ.get("AP_ADMIN_PASSWORD", "VintenAdmin!2026")


def req(method: str, path: str, body=None, token=None):
    headers = {"Content-Type": "application/json"}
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


def main():
    status, health = req("GET", "/api/v1/health")
    print(f"Health: HTTP {status} -> {health}")
    if status != 200:
        sys.exit(1)

    # Sign up or sign in
    signup_body = {
        "email": EMAIL,
        "password": PASSWORD,
        "firstName": "Vinten",
        "lastName": "Admin",
        "trackEvents": False,
        "newsLetter": False,
    }
    status, auth = req("POST", "/api/v1/authentication/sign-up", signup_body)
    if status not in (200, 201):
        print(f"Sign-up returned HTTP {status} ({auth}), trying sign-in...")
        status, auth = req("POST", "/api/v1/authentication/sign-in", {"email": EMAIL, "password": PASSWORD})
        if status not in (200, 201):
            print(f"Sign-in failed: HTTP {status} -> {auth}")
            sys.exit(1)

    token = auth["token"]
    project_id = auth["projectId"]
    print(f"Authenticated: email={EMAIL}, projectId={project_id}")

    # Check existing flows
    status, existing = req("GET", f"/api/v1/flows?projectId={project_id}&limit=100", token=token)
    existing_names = {f["version"]["displayName"] for f in existing.get("data", [])} if status == 200 else set()
    print(f"Existing flows: {len(existing_names)}")

    with open(PAYLOAD_PATH, "r", encoding="utf-8") as f:
        flows = json.load(f)

    created = 0
    for item in flows:
        name = item["displayName"]
        if name in existing_names:
            print(f"  [skip] already exists: {name}")
            continue
        status, resp = req(
            "POST",
            "/api/v1/flows",
            {"displayName": name, "projectId": project_id},
            token=token,
        )
        if status in (200, 201):
            created += 1
            print(f"  [ok] created flow {resp.get('id')}: {name}")
        else:
            print(f"  [err] HTTP {status} for {name}: {resp}")
            sys.exit(1)

    status, listed = req("GET", f"/api/v1/flows?projectId={project_id}&limit=100", token=token)
    count = len(listed.get("data", []))
    print(f"Summary: created={created}, total_flows={count}")
    if count < len(flows):
        sys.exit(1)


if __name__ == "__main__":
    main()

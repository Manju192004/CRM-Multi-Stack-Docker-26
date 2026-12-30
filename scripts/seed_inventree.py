#!/usr/bin/env python3
import base64
import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("INVENTREE_URL", "http://localhost:8300").rstrip("/")
PAYLOAD_PATH = os.environ.get(
    "PAYLOAD_PATH",
    os.path.join(os.path.dirname(__file__), "payloads", "inventree_parts.json"),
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


def req(method: str, path: str, body=None, headers=None):
    hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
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


def main():
    env = load_env(os.path.join(REPO_ROOT, "InvenTree/contrib/container/.env"))
    user = os.environ.get("INVENTREE_ADMIN_USER", env.get("INVENTREE_ADMIN_USER", "admin"))
    password = os.environ.get("INVENTREE_ADMIN_PASSWORD", env.get("INVENTREE_ADMIN_PASSWORD", ""))

    status, health = req("GET", "/api/system/health/")
    print(f"Health: HTTP {status} -> {health}")
    if status != 200:
        sys.exit(1)

    token = os.environ.get("INVENTREE_API_TOKEN")
    if not token:
        basic = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        status, tok = req(
            "GET",
            "/api/user/token/?name=seed-script",
            headers={"Authorization": f"Basic {basic}"},
        )
        if status != 200 or "token" not in tok:
            print(f"Failed to obtain API token: HTTP {status} -> {tok}")
            sys.exit(1)
        token = tok["token"]
    auth_hdr = {"Authorization": f"Token {token}"}
    print(f"Authenticated: user={user}")

    # Ensure a root part category exists
    status, cats = req("GET", "/api/part/category/", headers=auth_hdr)
    if status == 200 and isinstance(cats, list) and cats:
        cat_id = cats[0]["pk"]
    elif status == 200 and isinstance(cats, dict) and cats.get("results"):
        cat_id = cats["results"][0]["pk"]
    else:
        status, cat = req(
            "POST",
            "/api/part/category/",
            {"name": "Electronic Components", "description": "Vinten sample components"},
            headers=auth_hdr,
        )
        if status not in (200, 201):
            print(f"Failed to create category: HTTP {status} -> {cat}")
            sys.exit(1)
        cat_id = cat["pk"]
    print(f"Using category id={cat_id}")

    status, existing = req("GET", "/api/part/?limit=200", headers=auth_hdr)
    rows = existing.get("results", existing) if isinstance(existing, dict) else existing
    existing_ipns = {r.get("IPN") for r in rows if r.get("IPN")}
    print(f"Existing parts: {len(rows)}")

    with open(PAYLOAD_PATH, "r", encoding="utf-8") as f:
        parts = json.load(f)

    created = 0
    for item in parts:
        if item["IPN"] in existing_ipns:
            print(f"  [skip] already exists: {item['IPN']}")
            continue
        payload = dict(item)
        payload["category"] = cat_id
        status, resp = req("POST", "/api/part/", payload, headers=auth_hdr)
        if status in (200, 201):
            created += 1
            print(f"  [ok] created part {resp.get('pk')}: {item['IPN']} - {item['name']}")
        else:
            print(f"  [err] HTTP {status} for {item['IPN']}: {resp}")
            sys.exit(1)

    status, listed = req("GET", "/api/part/?limit=200", headers=auth_hdr)
    rows = listed.get("results", listed) if isinstance(listed, dict) else listed
    count = listed.get("count", len(rows)) if isinstance(listed, dict) else len(rows)
    print(f"Summary: created={created}, total_parts={count}")
    if count < len(parts):
        sys.exit(1)


if __name__ == "__main__":
    main()

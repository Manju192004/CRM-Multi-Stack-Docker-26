#!/usr/bin/env python3
import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("TWENTY_URL", "http://localhost:8500").rstrip("/")
PAYLOAD_PATH = os.environ.get(
    "PAYLOAD_PATH",
    os.path.join(os.path.dirname(__file__), "payloads", "twenty_companies.json"),
)
EMAIL = os.environ.get("TWENTY_ADMIN_EMAIL", "admin@vinten-demo.com")
PASSWORD = os.environ.get("TWENTY_ADMIN_PASSWORD", "VintenAdmin!2026")
WORKSPACE_NAME = os.environ.get("TWENTY_WORKSPACE_NAME", "Vinten Demo")


def req(method: str, path: str, body=None, token=None):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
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


def gql(query, variables=None, token=None, endpoint="/metadata"):
    return req("POST", endpoint, {"query": query, "variables": variables or {}}, token=token)


def bootstrap_workspace_token():
    # 1. Try signing in first
    sign_in_q = """
    mutation SignIn($email: String!, $password: String!) {
      signIn(email: $email, password: $password) {
        tokens { accessOrWorkspaceAgnosticToken { token } }
        availableWorkspaces {
          availableWorkspacesForSignIn { id displayName loginToken }
        }
      }
    }
    """
    _, res = gql(sign_in_q, {"email": EMAIL, "password": PASSWORD})
    data = (res.get("data") or {}).get("signIn")

    if not data:
        # 2. Sign up new user without workspace
        sign_up_q = """
        mutation SignUp($email: String!, $password: String!) {
          signUp(email: $email, password: $password) {
            tokens { accessOrWorkspaceAgnosticToken { token } }
          }
        }
        """
        status, res = gql(sign_up_q, {"email": EMAIL, "password": PASSWORD})
        data = (res.get("data") or {}).get("signUp")
        if not data:
            raise RuntimeError(f"signUp failed (HTTP {status}): {res}")
        agnostic_token = data["tokens"]["accessOrWorkspaceAgnosticToken"]["token"]
        login_token = None
    else:
        agnostic_token = data["tokens"]["accessOrWorkspaceAgnosticToken"]["token"]
        ws_list = (data.get("availableWorkspaces") or {}).get("availableWorkspacesForSignIn") or []
        login_token = ws_list[0]["loginToken"] if ws_list else None

    if not login_token:
        # 3. Create new workspace
        new_ws_q = """
        mutation SignUpInNewWorkspace($displayName: String!) {
          signUpInNewWorkspace(input: { displayName: $displayName }) {
            loginToken { token }
            workspace { id }
          }
        }
        """
        status, res = gql(new_ws_q, {"displayName": WORKSPACE_NAME}, token=agnostic_token)
        ws_data = (res.get("data") or {}).get("signUpInNewWorkspace")
        if not ws_data:
            raise RuntimeError(f"signUpInNewWorkspace failed (HTTP {status}): {res}")
        login_token = ws_data["loginToken"]["token"]
        print(f"Created workspace: id={ws_data['workspace']['id']} ({WORKSPACE_NAME})")

    # 4. Exchange loginToken for workspace-scoped access token
    exchange_q = """
    mutation Exchange($loginToken: String!, $origin: String!) {
      getAuthTokensFromLoginToken(loginToken: $loginToken, origin: $origin) {
        tokens { accessOrWorkspaceAgnosticToken { token } }
      }
    }
    """
    status, res = gql(exchange_q, {"loginToken": login_token, "origin": BASE_URL})
    tok_data = (res.get("data") or {}).get("getAuthTokensFromLoginToken")
    if not tok_data:
        raise RuntimeError(f"getAuthTokensFromLoginToken failed (HTTP {status}): {res}")
    ws_token = tok_data["tokens"]["accessOrWorkspaceAgnosticToken"]["token"]

    # 5. Activate workspace (idempotent / safe if already active)
    act_q = """
    mutation Activate {
      activateWorkspace(data: {}) { id activationStatus }
    }
    """
    _, act_res = gql(act_q, token=ws_token)
    if act_res.get("data", {}).get("activateWorkspace"):
        print(f"Workspace status: {act_res['data']['activateWorkspace']}")
    return ws_token


def main():
    status, health = req("GET", "/healthz")
    print(f"Health /healthz: HTTP {status} -> {health}")
    if status != 200:
        sys.exit(1)

    token = os.environ.get("TWENTY_API_TOKEN") or bootstrap_workspace_token()

    status, existing = req("GET", "/rest/companies?limit=60", token=token)
    if status != 200:
        print(f"Failed to list companies: HTTP {status} -> {existing}")
        sys.exit(1)
    existing_names = {
        c.get("name") for c in (existing.get("data") or {}).get("companies", [])
    }
    print(f"Existing companies: {len(existing_names)}")

    with open(PAYLOAD_PATH, "r", encoding="utf-8") as f:
        companies = json.load(f)

    created = 0
    for item in companies:
        if item["name"] in existing_names:
            print(f"  [skip] already exists: {item['name']}")
            continue
        status, resp = req("POST", "/rest/companies", item, token=token)
        if status in (200, 201):
            created += 1
            cid = (resp.get("data") or {}).get("createCompany", {}).get("id")
            print(f"  [ok] created company {cid}: {item['name']}")
        else:
            print(f"  [err] HTTP {status} for {item['name']}: {resp}")
            sys.exit(1)

    status, listed = req("GET", "/rest/companies?limit=60", token=token)
    rows = (listed.get("data") or {}).get("companies", [])
    count = len(rows)
    print(f"Summary: created={created}, total_companies={count}")
    if count < len(companies):
        sys.exit(1)


if __name__ == "__main__":
    main()

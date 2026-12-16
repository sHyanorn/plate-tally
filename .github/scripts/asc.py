"""Requests to the App Store Connect API with the team's key (D028). The workflow steps that call the API import this file."""
import base64, json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def token():
    """An ES256 token of the API. openssl signs in DER; the token takes r and s, 32 bytes each."""
    now = int(time.time())
    head = b64(json.dumps({"alg": "ES256", "kid": os.environ["ASC_KEY_ID"], "typ": "JWT"}).encode())
    claims = {"iss": os.environ["ASC_ISSUER_ID"], "iat": now, "exp": now + 600, "aud": "appstoreconnect-v1"}
    body = b64(json.dumps(claims).encode())
    der = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", os.environ["ASC_KEY_PATH"]],
        input=f"{head}.{body}".encode(), capture_output=True, check=True,
    ).stdout
    r_end = 4 + der[3]
    if der[0] != 0x30 or der[2] != 2 or der[r_end] != 2:
        sys.exit(f"error: expected openssl's signature as a DER sequence of two integers, saw {der[:8].hex()}")
    r, s = der[4:r_end], der[r_end + 2 : r_end + 2 + der[r_end + 1]]
    return f"{head}.{body}.{b64(b''.join(int.from_bytes(x, 'big').to_bytes(32, 'big') for x in (r, s)))}"


def call(method, path, query, expected):
    url = f"{os.environ['ASC_API']}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    request = urllib.request.Request(url, method=method, headers={"Authorization": f"Bearer {token()}"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            status, body = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    if status != expected:
        sent = f"{method} {path} {query}" if query else f"{method} {path}"
        sys.exit(f"error: {sent}: expected {expected}, saw {status} {body[:500]!r}")
    return body


def get(path, query):
    return json.loads(call("GET", path, query, 200))["data"]


def delete(path):
    call("DELETE", path, None, 204)


def development_certificates():
    # The account holds a few development certificates at most, far below one page of 200.
    return get("/certificates", {"filter[certificateType]": "DEVELOPMENT,IOS_DEVELOPMENT", "limit": 200})

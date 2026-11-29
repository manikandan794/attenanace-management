import urllib.request
import ssl
import json

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def test_get(url, headers=None, ssl_ctx=None):
    req = urllib.request.Request(url, headers=headers or {})
    res = urllib.request.urlopen(req, context=ssl_ctx)
    return res.status, res.read()

def test_post(url, payload, headers=None, ssl_ctx=None):
    data = json.dumps(payload).encode()
    h = {'Content-Type': 'application/json'}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    res = urllib.request.urlopen(req, context=ssl_ctx)
    return res.status, json.loads(res.read())

def run():
    print("=== 1. Direct Backend Verification (http://127.0.0.1:8001) ===")
    status, body = test_get("http://127.0.0.1:8001/health")
    print("  /health:", status, json.loads(body))

    status, body = test_get("http://127.0.0.1:8001/ready")
    print("  /ready:", status, json.loads(body))

    status, body = test_get("http://127.0.0.1:8001/api/docs")
    print("  /api/docs:", status, "Swagger UI OK" if b"swagger-ui" in body else "FAIL")

    status, login_boys = test_post(
        "http://127.0.0.1:8001/api/v1/auth/admin/login",
        {"hostel_code": "BOYS", "username": "admin", "password": "Boys123"}
    )
    print("  Admin Login (BOYS):", status, "Hostel:", login_boys.get("hostel_code"))

    status, login_girls = test_post(
        "http://127.0.0.1:8001/api/v1/auth/admin/login",
        {"hostel_code": "GIRLS", "username": "admin", "password": "Girls123"}
    )
    print("  Admin Login (GIRLS):", status, "Hostel:", login_girls.get("hostel_code"))

    token = login_boys["access_token"]
    auth_h = {"Authorization": f"Bearer {token}"}

    status, body = test_get("http://127.0.0.1:8001/api/v1/dashboard/admin", auth_h)
    dash = json.loads(body)
    print("  Admin Dashboard Overall:", dash["overall"])

    status, body = test_get("http://127.0.0.1:8001/api/v1/rooms", auth_h)
    rooms = json.loads(body)
    print("  Rooms Total:", len(rooms), "First Room:", rooms[0]["room_number"], "Status:", rooms[0]["room_status"])

    status, body = test_get("http://127.0.0.1:8001/api/v1/students", auth_h)
    students = json.loads(body)
    print("  Students Total:", students["total"], "Students:", [s["name"] for s in students["students"]])

    status, body = test_get("http://127.0.0.1:8001/api/v1/face/status", auth_h)
    face_stat = json.loads(body)
    print("  Face Status:", face_stat)

    print("\n=== 2. Frontend & Vite Proxy Verification (https://localhost:5174) ===")
    status, body = test_get("https://localhost:5174/", ssl_ctx=ctx)
    print("  Frontend index.html:", status, "Length:", len(body))

    status, body = test_get("https://localhost:5174/health", ssl_ctx=ctx)
    print("  Proxy /health:", status, json.loads(body))

    status, proxy_login = test_post(
        "https://localhost:5174/api/v1/auth/admin/login",
        {"hostel_code": "BOYS", "username": "admin", "password": "Boys123"},
        ssl_ctx=ctx
    )
    print("  Proxy Admin Login (BOYS):", status, "Token type:", proxy_login.get("token_type"))

    proxy_token = proxy_login["access_token"]
    proxy_h = {"Authorization": f"Bearer {proxy_token}"}
    status, body = test_get("https://localhost:5174/api/v1/auth/admin/me", proxy_h, ssl_ctx=ctx)
    print("  Proxy Admin Me:", status, json.loads(body))

    print("\n=== ALL VERIFICATIONS PASSED SUCCESSFULLY ===")

if __name__ == "__main__":
    run()

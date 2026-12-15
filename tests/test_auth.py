import jwt
from fastapi.testclient import TestClient

from auth_service.main import app, hash_password, verify_password
from tests.conftest import SECRET, auth_header

DEMO_ACCOUNTS = {
    "admin": ("admin123", "ADMIN"),
    "quanly": ("quanly123", "QUAN_LY"),
    "thukho": ("thukho123", "THU_KHO"),
    "muahang": ("muahang123", "MUA_HANG"),
    "banhang": ("banhang123", "BAN_HANG"),
    "ketoan": ("ketoan123", "KE_TOAN"),
}


def test_password_hash_roundtrip():
    stored = hash_password("bi-mat-123")
    assert verify_password("bi-mat-123", stored)
    assert not verify_password("sai", stored)
    assert stored != hash_password("bi-mat-123")  # salt khác nhau


def test_every_role_has_a_demo_account():
    with TestClient(app) as c:
        roles_seen = set()
        for username, (password, role) in DEMO_ACCOUNTS.items():
            r = c.post("/auth/login", json={"username": username, "password": password})
            assert r.status_code == 200, username
            body = r.json()
            assert body["role"] == role
            claims = jwt.decode(body["access_token"], SECRET, algorithms=["HS256"])
            assert claims["sub"] == username and claims["role"] == role
            roles_seen.add(role)
        assert roles_seen == {"ADMIN", "QUAN_LY", "THU_KHO", "MUA_HANG", "BAN_HANG", "KE_TOAN"}


def test_wrong_password_returns_generic_401():
    with TestClient(app) as c:
        r = c.post("/auth/login", json={"username": "admin", "password": "sai"})
        assert r.status_code == 401
        assert r.json()["detail"] == "Sai tên đăng nhập hoặc mật khẩu"


def test_unknown_user_returns_same_401():
    with TestClient(app) as c:
        r = c.post("/auth/login", json={"username": "khong-co", "password": "x"})
        assert r.status_code == 401
        assert r.json()["detail"] == "Sai tên đăng nhập hoặc mật khẩu"


def test_roles_endpoint_lists_six_roles():
    with TestClient(app) as c:
        roles = {r["role"] for r in c.get("/auth/roles").json()}
        assert roles == {"ADMIN", "QUAN_LY", "THU_KHO", "MUA_HANG", "BAN_HANG", "KE_TOAN"}


def test_me_requires_valid_token():
    with TestClient(app) as c:
        assert c.get("/auth/me").status_code == 401
        assert c.get("/auth/me", headers=auth_header("MUA_HANG")).json()["role"] == "MUA_HANG"


def test_only_admin_can_create_users():
    payload = {"username": "nguoi-moi", "password": "matkhau123", "role": "KE_TOAN"}
    with TestClient(app) as c:
        assert c.post("/auth/users", json=payload, headers=auth_header("QUAN_LY")).status_code == 403
        assert c.post("/auth/users", json=payload, headers=auth_header("ADMIN")).status_code == 201
        assert c.post("/auth/users", json=payload, headers=auth_header("ADMIN")).status_code == 409

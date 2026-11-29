import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Force a throwaway test database before any app module is imported.
os.environ["DATABASE_URL"] = "sqlite:///./storage/test_hostel.db"
os.environ["ENVIRONMENT"] = "test"

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Admin, Hostel, HostelType
from app.security.auth import hash_password


@pytest.fixture(scope="session", autouse=True)
def _prepare_database():
    get_settings.cache_clear()
    engine.dispose()
    db_path = "./storage/test_hostel.db"
    for suffix in ("", "-wal", "-shm"):
        try:
            if os.path.exists(db_path + suffix):
                os.remove(db_path + suffix)
        except OSError:
            pass

    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    boys = Hostel(hostel_code="BOYS", hostel_name="Boys Hostel", hostel_type=HostelType.BOYS, active=True)
    girls = Hostel(hostel_code="GIRLS", hostel_name="Girls Hostel", hostel_type=HostelType.GIRLS, active=True)
    db.add_all([boys, girls])
    db.flush()
    db.add(Admin(hostel_id=boys.id, username="admin", password_hash=hash_password("Boys123"),
                 full_name="Boys Admin", active=True))
    db.add(Admin(hostel_id=girls.id, username="admin", password_hash=hash_password("Girls123"),
                 full_name="Girls Admin", active=True))
    from scripts.seed import seed_departments_and_years
    seed_departments_and_years(db, boys)
    seed_departments_and_years(db, girls)
    db.commit()
    db.close()

    yield

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    for suffix in ("", "-wal", "-shm"):
        try:
            if os.path.exists(db_path + suffix):
                os.remove(db_path + suffix)
        except OSError:
            pass


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def admin_headers(client, hostel_code="BOYS"):
    """Shared helper: log in as the seeded hostel admin, return auth headers."""
    password = "Boys123" if hostel_code == "BOYS" else "Girls123"
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code, "username": "admin", "password": password,
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def create_and_login_student(client, hostel_code, register_number, name="Test Student"):
    """
    Shared helper replacing the old free self-registration flow: student
    accounts are now admin-controlled (this project update, section 4/7) -
    admin creates the profile, gets a one-time temporary password, and the
    student logs in with it. Returns (headers, student_pk).
    """
    headers = admin_headers(client, hostel_code)
    create = client.post("/api/v1/students", json={"register_number": register_number, "name": name}, headers=headers)
    assert create.status_code == 201, create.text
    student_pk = create.json()["student_pk"]
    temp_password = create.json()["temporary_password"]

    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": hostel_code, "register_number": register_number, "password": temp_password,
    })
    assert login.status_code == 200, login.text
    student_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    return student_headers, student_pk

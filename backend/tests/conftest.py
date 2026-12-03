"""Pytest 测试夹具：每个测试函数使用完全隔离的临时 SQLite 数据库与种子数据。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_database  # noqa: E402


@pytest.fixture(autouse=True)
def isolate_llm_for_unit_tests(monkeypatch):
    """默认隔离单元测试与本地 .env 配置，保证测试离线确定、密码基线一致。"""
    offline_settings = Settings(llm_api_key="", admin_account="fuxiaotong", admin_initial_password="fzu2026")
    monkeypatch.setattr("app.agent.llm_adapter.get_settings", lambda: offline_settings)
    monkeypatch.setattr("app.seed.get_settings", lambda: offline_settings)


@pytest.fixture()
def db_session(tmp_path: Path):
    db_file = tmp_path / "test_fuxiaotong.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    seed_database(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def auth_headers(client: TestClient, account: str = "student_lin", password: str = "fzu2026") -> dict[str, str]:
    """统一走真实账号密码登录获取 Token，验证生产级认证链路。"""
    resp = client.post("/api/v1/auth/login", json={"account": account, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

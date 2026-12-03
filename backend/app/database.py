"""数据库引擎、会话管理与基类定义。"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """ORM 声明基类。"""


def _normalize_database_url(raw_url: str) -> str:
    """兼容云平台常见的 postgres:// / postgresql:// 连接串，自动使用 psycopg3 驱动。"""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://") and "+psycopg" not in url and "+psycopg2" not in url:
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def _build_engine(database_url: str):
    database_url = _normalize_database_url(database_url)
    connect_args: dict[str, object] = {}
    engine_kwargs: dict[str, object] = {"future": True}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        # 自动创建 SQLite 文件所在目录
        if ":///" in database_url and ":memory:" not in database_url:
            raw_path = database_url.split(":///", 1)[1]
            db_path = Path(raw_path)
            if not db_path.is_absolute():
                db_path = Path(__file__).resolve().parents[1] / db_path
            db_path.parent.mkdir(parents=True, exist_ok=True)
            database_url = f"sqlite:///{db_path.as_posix()}"
    else:
        # 云端 PostgreSQL / MySQL 启用连接探活，避免免费实例休眠导致断连
        engine_kwargs["pool_pre_ping"] = True

    eng = create_engine(database_url, connect_args=connect_args, **engine_kwargs)

    if database_url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return eng


settings = get_settings()
engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖注入：为每个请求提供独立数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

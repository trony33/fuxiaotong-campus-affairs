"""福晓通 FastAPI 主入口：路由注册、统一错误格式、自动建表初始化与前端构建托管。"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import REPO_ROOT, get_settings
from app.database import Base, SessionLocal, engine
from app.routers import admin, auth, conversations, policies, profile, tasks
from app.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """应用启动时建表并幂等灌入种子数据。"""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="面向福州大学学生的校园事务智能办事助手（单事务领域 Agent + 受控工具 + 证据门禁）",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def unified_http_exception_handler(_request: Request, exc: HTTPException):
        trace_id = uuid4().hex[:12]
        if isinstance(exc.detail, dict):
            code = exc.detail.get("code", "HTTP_ERROR")
            message = exc.detail.get("message", str(exc.detail))
        else:
            code = "HTTP_ERROR"
            message = str(exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": code, "message": message, "trace_id": trace_id},
        )

    @app.get(f"{settings.api_prefix}/health", tags=["system"])
    def health_check() -> dict:
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "llm_mode": "openai-compatible-llm" if settings.llm_enabled else "deterministic-domain-engine",
            "llm_model": settings.llm_model if settings.llm_enabled else "fuxiaotong-rule-rag-v1",
        }

    # 注册 /api/v1 业务路由
    for r in (auth.router, profile.router, policies.router, conversations.router, tasks.router, admin.router):
        app.include_router(r, prefix=settings.api_prefix)

    # 若前端已构建至 frontend/dist，则单端口直接托管 SPA
    dist_dir = REPO_ROOT / "frontend" / "dist"
    if dist_dir.is_dir():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"code": "NOT_FOUND", "message": "接口不存在"})
            target = (dist_dir / full_path).resolve()
            if full_path and target.is_file() and str(target).startswith(str(dist_dir.resolve())):
                if full_path == "manifest.webmanifest":
                    return FileResponse(target, media_type="application/manifest+json")
                if full_path == "sw.js":
                    return FileResponse(
                        target,
                        media_type="application/javascript",
                        headers={"Cache-Control": "no-cache"},
                    )
                return FileResponse(target)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()

import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.database import engine
from app.models import Base

settings = get_settings()

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("hostel_ms")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None if settings.is_production else "/api/redoc",
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )

    default_dev_cors_regex = r"^https?://(localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}|([a-zA-Z0-9-]+\.)*trycloudflare\.com)(:\d+)?$"
    cors_regex = (settings.CORS_ORIGIN_REGEX or "").strip() or (None if settings.is_production else default_dev_cors_regex)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=cors_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from app.security.headers import SecurityHeadersMiddleware
    from app.security.rate_limit import RateLimitMiddleware
    app.add_middleware(SecurityHeadersMiddleware)
    if settings.ENVIRONMENT.lower() != "test":
        # Skipped under the test environment: the test suite legitimately
        # fires far more than 120 requests/minute from one "client" (the
        # TestClient), which would otherwise trip this and fail unrelated
        # tests. Real traffic always goes through this middleware.
        app.add_middleware(RateLimitMiddleware, max_requests=120, window_seconds=60)

    # --- Error handling: clean JSON, never leak stack traces (section 70) ---
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        # exc.detail can be a plain string ("Not found") or a structured
        # {"code": ..., "message": ...} dict for business-rule errors like
        # ROOM_FULL (section 70) - support both without extra route code.
        if isinstance(exc.detail, dict) and "code" in exc.detail:
            error_body = exc.detail
        else:
            error_body = {"code": exc.__class__.__name__.upper(), "message": exc.detail}
        return JSONResponse(
            status_code=exc.status_code,
            content={"success": False, "error": error_body},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"success": False, "error": {"code": "VALIDATION_ERROR", "message": exc.errors()}},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url)
        detail = str(exc) if settings.DEBUG else "Internal server error"
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"success": False, "error": {"code": "INTERNAL_ERROR", "message": detail}},
        )

    # --- Health / readiness (section 58) ---
    @app.get("/health", tags=["system"])
    def health():
        return {"status": "ok"}

    @app.get("/ready", tags=["system"])
    def ready():
        try:
            with engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            db_ok = True
        except Exception:
            db_ok = False
        return {"status": "ok" if db_ok else "degraded", "database": db_ok}

    # --- Routers ---
    from app.routes.auth import router as auth_router
    from app.routes.face import router as face_router
    from app.routes.attendance import router as attendance_router
    from app.routes.rooms import router as rooms_router
    from app.routes.room_requirements import router as room_requirements_router
    from app.routes.mess import router as mess_router
    from app.routes.complaints import router as complaints_router
    from app.routes.maintenance import router as maintenance_router
    from app.routes.leave import router as leave_router
    from app.routes.gate_passes import router as gate_passes_router
    from app.routes.visitors import router as visitors_router
    from app.routes.announcements import router as announcements_router
    from app.routes.dashboard import router as dashboard_router
    from app.routes.reports import router as reports_router
    from app.routes.notifications import router as notifications_router
    from app.routes.audit import router as audit_router
    from app.routes.students import router as students_router
    from app.routes.registration import router as registration_router
    app.include_router(auth_router)
    app.include_router(face_router)
    app.include_router(attendance_router)
    app.include_router(rooms_router)
    app.include_router(room_requirements_router)
    app.include_router(mess_router)
    app.include_router(complaints_router)
    app.include_router(maintenance_router)
    app.include_router(leave_router)
    app.include_router(gate_passes_router)
    app.include_router(visitors_router)
    app.include_router(announcements_router)
    app.include_router(dashboard_router)
    app.include_router(reports_router)
    app.include_router(notifications_router)
    app.include_router(audit_router)
    app.include_router(students_router)
    app.include_router(registration_router)

    @app.on_event("startup")
    def _preload_kiosk_models():
        if settings.HOSTEL_KIOSK_PRELOAD_MODELS and settings.ENVIRONMENT.lower() != "test":
            from app.face_recognition import engine as face_engine
            ok = face_engine.preload_face_app()
            logger.info("Hostel face engine preload %s", "succeeded" if ok else "deferred")

    return app


app = create_app()

if __name__ == "__main__":
    import os
    import uvicorn

    cert_path = os.path.join(os.path.dirname(__file__), "..", "certs", "dev-cert.pem")
    key_path = os.path.join(os.path.dirname(__file__), "..", "certs", "dev-key.pem")
    ssl_kwargs = {}
    if os.environ.get("BACKEND_SSL", "").lower() == "true" and os.path.exists(cert_path) and os.path.exists(key_path):
        ssl_kwargs = {"ssl_certfile": cert_path, "ssl_keyfile": key_path}
        print("Starting FastAPI with local dev SSL certificate on https://127.0.0.1:8001")
    else:
        print("Starting FastAPI on http://127.0.0.1:8001")

    uvicorn.run("app.main:app", host="0.0.0.0", port=8001, reload=True, **ssl_kwargs)


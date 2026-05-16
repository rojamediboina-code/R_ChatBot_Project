from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.dataframe_query import router as dataframe_query_router
from app.api.db_query import router as db_query_router
from app.api.models import router as models_router
from app.api.research_digest import router as research_digest_router
from app.api.threads import router as threads_router
from app.api.upload import router as upload_router
from app.api.upload import _get_upload_dir
from app.core.config import settings

app = FastAPI(title=settings.APP_NAME)

origins = [origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.on_event("startup")
async def startup() -> None:
    from app.db.session import init_db
    try:
        await init_db()
    except Exception as e:
        import sys
        print(f"WARNING: Database initialization failed: {e}", file=sys.stderr)
        print("WARNING: Backend is running without database. Auth endpoints will fail.", file=sys.stderr)


app.include_router(auth_router)
app.include_router(threads_router)
app.include_router(chat_router)
app.include_router(research_digest_router)
app.include_router(dataframe_query_router)
app.include_router(db_query_router)
app.include_router(models_router)
app.include_router(upload_router)

# Serve uploaded files as static assets at /api/uploads/<filename>
app.mount("/api/uploads", StaticFiles(directory=str(_get_upload_dir())), name="uploads")


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.auth import router as auth_router
from app.db import get_conn
from app.items import router as items_router
from app.prelabel import router as prelabel_router
from app.projects import router as projects_router
from app.review import router as review_router
from app.stats import router as stats_router
from app.users import router as users_router

app = FastAPI(title="LabelLoop")

# The React app runs on a different address (Vercel) from the API (Render), so the
# browser blocks its requests unless the API says that address is allowed (CORS).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.allowed_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(items_router)
app.include_router(prelabel_router)
app.include_router(review_router)
app.include_router(stats_router)
app.include_router(users_router)


@app.get("/health")
def health():
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status": "ok", "db": True}
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="database unreachable") from None

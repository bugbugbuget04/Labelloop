from fastapi import FastAPI, HTTPException
import psycopg
from app.db import get_conn
from app.items import router as items_router
from app.prelabel import router as prelabel_router
from app.projects import router as projects_router

app = FastAPI(title="LabelLoop")
app.include_router(projects_router)
app.include_router(items_router)
app.include_router(prelabel_router)


@app.get("/health")
def health():
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status": "ok", "db": True}
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="database unreachable") from None

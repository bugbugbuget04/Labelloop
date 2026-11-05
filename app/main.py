from fastapi import FastAPI, HTTPException
import psycopg
from app.db import get_conn

app = FastAPI(title="LabelLoop")


@app.get("/health")
def health():
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status": "ok", "db": True}
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="database unreachable") from None

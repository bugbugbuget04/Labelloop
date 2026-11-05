import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.audit import write_audit
from app.deps import User, get_db, require_role
from app.hashing import content_hash, normalize_text

router = APIRouter()

MAX_UPLOAD_BYTES = 5_000_000  # a raw body has no built-in size limit, so we set one


async def csv_body(request: Request) -> bytes:
    """Read the request body as raw bytes, insisting it is labelled text/csv.

    It is `async` only because Request.body() is. The endpoint that uses it is
    a normal `def`, so its blocking database calls do not stall the server.
    """
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("text/csv"):
        raise HTTPException(
            status_code=415,
            detail="send the CSV as the request body with Content-Type: text/csv",
        )
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="CSV too large")
    body = await request.body()
    if len(body) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="CSV too large")
    return body


def parse_texts(raw: bytes) -> tuple[list[str], int]:
    """Turn CSV bytes into (clean non-blank texts, number of blank rows)."""
    try:
        # utf-8-sig also removes the invisible marker Excel puts at the start
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="the CSV must be UTF-8 text") from None
    # newline="" is what the csv module expects, so quoted multi-line cells survive
    reader = csv.DictReader(io.StringIO(decoded, newline=""))
    if reader.fieldnames is None or "text" not in reader.fieldnames:
        raise HTTPException(
            status_code=422, detail="the CSV needs a header row with a 'text' column"
        )
    texts: list[str] = []
    invalid = 0
    for row in reader:
        text = normalize_text(row.get("text") or "")
        if text:
            texts.append(text)
        else:
            invalid += 1
    return texts, invalid


def insert_items(conn, project_id: int, texts: list[str]) -> int:
    """Insert each text as a new 'pending' item of `project_id`, skipping duplicates.
    Returns how many rows were REALLY inserted.

    Empty list: tested by hand, executemany + rowcount gives 0. The guard below
    makes that explicit and skips the database round trip entirely.
    No transaction in here: the endpoint already opened one.
    """
    if not texts:  # a file with only blank rows: nothing to insert
        return 0
    rows = [(project_id, normalize_text(text), content_hash(text)) for text in texts]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO items (project_id, text, content_hash) VALUES (%s, %s, %s) "
            "ON CONFLICT (project_id, content_hash) DO NOTHING",
            rows,
        )
        return cur.rowcount


class UploadResult(BaseModel):
    inserted: int
    skipped_duplicates: int
    invalid: int


@router.post("/projects/{project_id}/items", response_model=UploadResult)
def upload_items(
    project_id: int,
    user: User = Depends(require_role("admin")),   # who first: 401/403 before 415
    raw: bytes = Depends(csv_body),
    conn=Depends(get_db),
):
    if conn.execute("SELECT 1 FROM projects WHERE id = %s", (project_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail="project not found")

    texts, invalid = parse_texts(raw)

    with conn.transaction():
        inserted = insert_items(conn, project_id, texts)
        skipped = len(texts) - inserted
        write_audit(
            conn, "project", project_id, "upload_items", user.id,
            {"inserted": inserted, "skipped_duplicates": skipped, "invalid": invalid},
        )
    return UploadResult(inserted=inserted, skipped_duplicates=skipped, invalid=invalid)
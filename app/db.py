import psycopg

from app.config import settings


def get_conn() -> psycopg.Connection:
    """Open a new connection to Postgres. Caller closes it (use `with`)."""
    return psycopg.connect(settings.database_url)

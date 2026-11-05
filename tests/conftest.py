import pytest

from app.db import get_conn


@pytest.fixture
def conn():
    """A database connection whose changes are ALWAYS thrown away.

    psycopg starts a transaction on the first statement and only saves it on
    commit(). We never commit, so every INSERT a test makes is rolled back at
    the end and your real Neon data stays untouched.
    """
    c = get_conn()
    try:
        yield c          # the test runs here, using `c`
    finally:
        c.rollback()     # undo everything the test did
        c.close()

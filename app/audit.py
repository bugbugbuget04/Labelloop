from psycopg.types.json import Jsonb

def write_audit(conn, entity: str, entity_id: int, action: str,
                actor_id: int | None, payload: dict | None = None) -> None:
    """YOUR TURN. Insert one row into audit_log using the connection you are given.

    Why it takes `conn` instead of opening its own: the audit row must be part
    of the SAME transaction as the change it describes. A new connection would
    be a different transaction, and the two could succeed or fail separately.

    Hints:
     1. Columns: entity, entity_id, action, actor_id, payload (created_at has a default).
          INSERT INTO audit_log (entity, entity_id, action, actor_id, payload)
          VALUES (%s, %s, %s, %s, %s)
     2. payload is a jsonb column and may be None here. psycopg will NOT send a
        plain dict as JSON; wrap it:
          from psycopg.types.json import Jsonb
          Jsonb(payload)
        What should be stored when payload is None? The column is NOT NULL with
        a default of '{}', so decide: pass Jsonb({}) or Jsonb(payload or {}).
     3. Do not commit or open a transaction in here. The caller owns that.
        This function is just one execute() call.
    """
    conn.execute(
        "INSERT INTO audit_log (entity, entity_id, action, actor_id, payload) "
        "VALUES (%s, %s, %s, %s, %s)",
        (entity, entity_id, action, actor_id, Jsonb(payload or {})),
    )
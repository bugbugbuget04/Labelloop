import psycopg
import pytest

from tests.helpers import make_annotation, make_item, make_project, make_review, make_user


def test_duplicate_item_in_same_project_is_rejected(conn):
    project_a = make_project(conn, ["billing", "bug"])
    project_b = make_project(conn, ["billing", "bug"])
    make_item(conn, project_a, "I was charged twice")

    # Same text, same project -> UNIQUE (project_id, content_hash) must refuse it.
    # `conn.transaction()` makes a savepoint, so the failure is undone locally
    # and the connection stays usable for the next line.
    with pytest.raises(psycopg.errors.UniqueViolation):
        with conn.transaction():
            make_item(conn, project_a, "I was charged twice")

    # Same text in a DIFFERENT project is fine: the rule is per project.
    make_item(conn, project_b, "I was charged twice")


def test_bad_role_is_rejected(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute(
                "INSERT INTO users (name, role) VALUES (%s, %s)",
                ("Test", "boss"),
            )
    # positive check: a real role works
    make_user(conn, role="reviewer")


def test_bad_status_is_rejected(conn):
    project = make_project(conn, ["billing"])
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute(
                "INSERT INTO items (project_id, text, content_hash, status) VALUES (%s, %s, %s, %s)",
                (project, "hello", "hash1", "aproved"),
            )


def test_in_review_without_lock_is_rejected(conn):
    project = make_project(conn, ["billing"])
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute(
                "INSERT INTO items (project_id, text, content_hash, status) VALUES (%s, %s, %s, %s)",
                (project, "hello", "hash2", "in_review"),
            )


def test_second_review_for_same_item_is_rejected(conn):
    project = make_project(conn, ["billing"])
    item = make_item(conn, project, "Please refund my order")
    reviewer_a = make_user(conn, role="reviewer")
    reviewer_b = make_user(conn, role="reviewer")

    # positive check: the first review is allowed
    make_review(conn, item, project, reviewer_a)

    # a second review of the SAME item, by someone else, with a different decision
    with pytest.raises(psycopg.errors.UniqueViolation):
        with conn.transaction():
            make_review(conn, item, project, reviewer_b, decision="reject")


def test_annotation_source_rules(conn):
    project = make_project(conn, ["billing"])
    item = make_item(conn, project, "I was charged twice")
    annotator = make_user(conn)

    # positive checks: the two allowed shapes
    make_annotation(conn, item, project, "billing", "ai", confidence=0.9)
    make_annotation(conn, item, project, "billing", "human", annotator_id=annotator)

    # every bad combination must be refused
    bad_cases = [
        ("ai", annotator, 0.9),     # ai WITH an annotator
        ("human", None, None),      # human WITHOUT an annotator
        ("ai", None, None),         # ai without a confidence
        ("human", annotator, 0.9),  # human WITH a confidence
    ]
    for source, annotator_id, confidence in bad_cases:
        with pytest.raises(psycopg.errors.CheckViolation):
            with conn.transaction():
                make_annotation(conn, item, project, "billing", source,
                                annotator_id=annotator_id, confidence=confidence)


def test_label_from_another_project_is_rejected(conn):
    project_a = make_project(conn, ["billing", "bug"])
    project_b = make_project(conn, ["invoice"])
    item = make_item(conn, project_a, "My invoice is wrong")

    # positive check: a label from the item's own project works
    make_annotation(conn, item, project_a, "bug", "ai", confidence=0.9)

    # 1) the item's real project, but a label that only exists in project B
    with pytest.raises(psycopg.errors.ForeignKeyViolation) as excinfo:
        with conn.transaction():
            make_annotation(conn, item, project_a, "invoice", "ai", confidence=0.9)
    assert excinfo.value.diag.constraint_name == "annotations_project_id_label_fkey"

    # 2) the sneaky one: claim the item is in project B, where "invoice" IS valid
    with pytest.raises(psycopg.errors.ForeignKeyViolation) as excinfo:
        with conn.transaction():
            make_annotation(conn, item, project_b, "invoice", "ai", confidence=0.9)
    assert excinfo.value.diag.constraint_name == "annotations_item_id_project_id_fkey"
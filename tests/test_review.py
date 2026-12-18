"""M2: the review queue, review decisions, reading an item, and the concurrency test."""
import threading

from fastapi.testclient import TestClient

from app.db import get_conn
from app.main import app
from app.review import claim_next
from tests.helpers import add_committed_user, add_prelabeled_items, make_committed_project

client = TestClient(app)


def post(path, user_id, **kwargs):
    return client.post(path, headers={"X-User-Id": str(user_id)}, **kwargs)


def next_item(project_id, user_id):
    return post(f"/projects/{project_id}/queue/next", user_id)


def review(item_id, user_id, **body):
    return post(f"/items/{item_id}/review", user_id, json=body)


# ---------------------------------------------------------------- the queue

def test_next_gives_the_oldest_item_with_its_ai_label_and_locks_it(api_env):
    project_id = make_committed_project(api_env)
    first, _ = add_prelabeled_items(api_env, project_id, [("one", "billing"), ("two", "bug")])
    reviewer = api_env.users["reviewer"]

    response = next_item(project_id, reviewer)

    body = response.json()
    assert response.status_code == 200
    assert body["id"] == first
    assert body["ai_label"] == "billing" and body["ai_confidence"] == 0.8
    assert body["labels"] == ["billing", "bug"]
    assert body["status"] == "in_review" and body["locked_by"] == reviewer
    audit = api_env.conn.execute(
        "SELECT count(*) FROM audit_log WHERE entity_id = %s AND action = 'claim'", (first,)
    ).fetchone()[0]
    assert audit == 1


def test_same_reviewer_asking_again_gets_the_same_item(api_env):
    project_id = make_committed_project(api_env)
    add_prelabeled_items(api_env, project_id, [("one", "billing"), ("two", "bug")])
    reviewer = api_env.users["reviewer"]

    a = next_item(project_id, reviewer).json()["id"]
    b = next_item(project_id, reviewer).json()["id"]

    assert a == b


def test_two_reviewers_get_different_items(api_env):
    project_id = make_committed_project(api_env)
    add_prelabeled_items(api_env, project_id, [("one", "billing"), ("two", "bug")])

    a = next_item(project_id, api_env.users["reviewer"]).json()["id"]
    b = next_item(project_id, api_env.users["admin"]).json()["id"]

    assert a != b


def test_empty_queue_returns_204(api_env):
    project_id = make_committed_project(api_env)

    assert next_item(project_id, api_env.users["reviewer"]).status_code == 204


def test_abandoned_item_goes_back_on_the_pile_after_10_minutes(api_env):
    project_id = make_committed_project(api_env)
    (item,) = add_prelabeled_items(api_env, project_id, [("one", "billing")])
    next_item(project_id, api_env.users["reviewer"])
    api_env.conn.execute(
        "UPDATE items SET locked_at = now() - interval '11 minutes' WHERE id = %s", (item,))

    taken = next_item(project_id, api_env.users["admin"]).json()

    assert taken["id"] == item and taken["locked_by"] == api_env.users["admin"]
    # ...and the first reviewer can no longer submit a review for it
    assert review(item, api_env.users["reviewer"], decision="approve").status_code == 409


def test_queue_needs_reviewer_or_admin_and_a_real_project(api_env):
    project_id = make_committed_project(api_env)
    assert next_item(project_id, api_env.users["annotator"]).status_code == 403
    assert next_item(999_999_999, api_env.users["reviewer"]).status_code == 404


def test_20_parallel_claims_get_20_different_items(api_env):
    """SPEC section 5: the reason FOR UPDATE SKIP LOCKED exists.
    25 reviewers ask at the same instant for 20 items: 20 get one each, 5 get nothing."""
    project_id = make_committed_project(api_env)
    add_prelabeled_items(api_env, project_id, [(f"msg {i}", "billing") for i in range(20)])
    reviewers = [add_committed_user(api_env, "reviewer", f"r{i}") for i in range(25)]

    start = threading.Barrier(len(reviewers))   # everyone waits here, then all go at once
    results = []
    lock = threading.Lock()

    def worker(user_id):
        with get_conn() as conn:                # each "reviewer" has their own connection
            conn.autocommit = True
            start.wait()
            with conn.transaction():
                item_id = claim_next(conn, project_id, user_id)
        with lock:
            results.append(item_id)

    threads = [threading.Thread(target=worker, args=(u,)) for u in reviewers]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    claimed = [r for r in results if r is not None]
    assert len(claimed) == 20
    assert len(set(claimed)) == 20              # no item handed to two reviewers
    assert results.count(None) == 5


# ---------------------------------------------------------------- reviewing

def claim(api_env, label="billing", user="reviewer"):
    project_id = make_committed_project(api_env)
    (item,) = add_prelabeled_items(api_env, project_id, [("I was charged twice", label)])
    next_item(project_id, api_env.users[user])
    return project_id, item


def test_approve_keeps_the_ai_label_and_unlocks(api_env):
    _, item = claim(api_env)

    response = review(item, api_env.users["reviewer"], decision="approve")

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "approved" and body["locked_by"] is None
    assert body["review"]["final_label"] == "billing"
    actions = [r[0] for r in api_env.conn.execute(
        "SELECT action FROM audit_log WHERE entity_id = %s ORDER BY id", (item,))]
    assert actions == ["claim", "review"]


def test_correct_saves_the_new_label(api_env):
    _, item = claim(api_env)

    body = review(item, api_env.users["reviewer"], decision="correct", final_label=" Bug ").json()

    assert body["status"] == "corrected"
    assert body["review"]["final_label"] == "bug"


def test_correct_needs_a_label_from_this_project(api_env):
    _, item = claim(api_env)
    reviewer = api_env.users["reviewer"]

    assert review(item, reviewer, decision="correct").status_code == 422
    assert review(item, reviewer, decision="correct", final_label="weather").status_code == 422
    assert review(item, reviewer, decision="correct", final_label="billing").status_code == 422
    # none of those failed attempts saved anything
    assert client.get(f"/items/{item}", headers={"X-User-Id": str(reviewer)}).json()["review"] is None


def test_reject_has_no_final_label(api_env):
    _, item = claim(api_env)

    body = review(item, api_env.users["reviewer"], decision="reject", note="spam").json()

    assert body["status"] == "rejected"
    assert body["review"] == {"reviewer_id": api_env.users["reviewer"], "decision": "reject",
                              "final_label": None, "note": "spam"}


def test_human_only_item_cannot_be_approved_only_corrected(api_env):
    _, item = claim(api_env, label=None)
    reviewer = api_env.users["reviewer"]

    assert review(item, reviewer, decision="approve").status_code == 422
    assert review(item, reviewer, decision="correct", final_label="bug").status_code == 200


def test_only_the_lock_holder_can_review_and_only_once(api_env):
    _, item = claim(api_env)

    assert review(item, api_env.users["admin"], decision="approve").status_code == 409
    assert review(item, api_env.users["reviewer"], decision="approve").status_code == 200
    assert review(item, api_env.users["reviewer"], decision="approve").status_code == 409


def test_review_unknown_item_is_404_and_annotator_is_403(api_env):
    assert review(999_999_999, api_env.users["reviewer"], decision="approve").status_code == 404
    assert review(999_999_999, api_env.users["annotator"], decision="approve").status_code == 403


def test_get_item_shows_annotations_and_review(api_env):
    _, item = claim(api_env)
    review(item, api_env.users["reviewer"], decision="correct", final_label="bug")

    body = client.get(f"/items/{item}", headers={"X-User-Id": str(api_env.users["annotator"])}).json()

    assert body["text"] == "I was charged twice"
    assert body["annotations"] == [
        {"source": "ai", "label": "billing", "confidence": 0.8, "annotator_id": None}]
    assert body["review"]["decision"] == "correct"
    assert client.get("/items/999999999",
                      headers={"X-User-Id": str(api_env.users["annotator"])}).status_code == 404

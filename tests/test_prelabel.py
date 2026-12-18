import pytest
from fastapi.testclient import TestClient

from app.labelers import get_labeler
from app.main import app
from tests.helpers import add_committed_items, make_committed_project

client = TestClient(app)


class FakeLabeler:
    """Predictable stand-in so these tests check the ENDPOINT, not the mock's keywords."""
    name = "fake"

    def label(self, text, labels):
        if "nonsense" in text:
            return ("not_a_label", 0.9)   # a bad answer, like Claude might give
        return (labels[0], 0.8)           # labels are sorted: "billing" first


@pytest.fixture
def fake_labeler():
    app.dependency_overrides[get_labeler] = lambda: FakeLabeler()
    yield
    app.dependency_overrides.pop(get_labeler, None)  # always undo, even if the test failed


def prelabel(project_id, user_id, **params):
    return client.post(
        f"/projects/{project_id}/prelabel", params=params, headers={"X-User-Id": str(user_id)}
    )


def test_prelabel_creates_ai_annotations_updates_status_and_audits(api_env, fake_labeler):
    project_id = make_committed_project(api_env)
    item_ids = add_committed_items(api_env, project_id, ["one", "two", "three"])
    admin = api_env.users["admin"]

    response = prelabel(project_id, admin)

    assert response.json() == {"labeled": 3, "failed": 0, "remaining_pending": 0, "labeler": "fake"}
    conn = api_env.conn
    statuses = {r[0] for r in conn.execute(
        "SELECT status FROM items WHERE project_id = %s", (project_id,))}
    assert statuses == {"pre_labeled"}
    annotations = conn.execute(
        "SELECT source, annotator_id, label, confidence FROM annotations WHERE project_id = %s",
        (project_id,),
    ).fetchall()
    assert annotations == [("ai", None, "billing", 0.8)] * 3
    audits = conn.execute(
        "SELECT entity, entity_id, action, actor_id, payload FROM audit_log"
        " WHERE action = 'prelabel' AND actor_id = %s ORDER BY entity_id", (admin,)
    ).fetchall()
    assert [a[1] for a in audits] == sorted(item_ids)          # one audit row per item
    assert all(a[0] == "item" and a[3] == admin for a in audits)
    assert audits[0][4] == {"label": "billing", "confidence": 0.8, "labeler": "fake"}


def test_second_prelabel_run_finds_nothing_to_do(api_env, fake_labeler):
    project_id = make_committed_project(api_env)
    add_committed_items(api_env, project_id, ["one", "two"])
    admin = api_env.users["admin"]

    prelabel(project_id, admin)
    second = prelabel(project_id, admin)

    assert second.json()["labeled"] == 0
    count = api_env.conn.execute(
        "SELECT count(*) FROM annotations WHERE project_id = %s", (project_id,)).fetchone()[0]
    assert count == 2   # no duplicates


def test_invalid_labeler_answer_twice_sends_item_to_human_only_review(api_env, fake_labeler):
    project_id = make_committed_project(api_env)
    add_committed_items(api_env, project_id, ["fine", "nonsense here"])

    response = prelabel(project_id, api_env.users["admin"])

    assert response.json() == {"labeled": 1, "failed": 1, "remaining_pending": 0, "labeler": "fake"}
    status, ai_rows = api_env.conn.execute(
        "SELECT i.status, (SELECT count(*) FROM annotations a WHERE a.item_id = i.id)"
        " FROM items i WHERE project_id = %s AND text = 'nonsense here'", (project_id,)
    ).fetchone()
    assert status == "pre_labeled"   # in the review queue...
    assert ai_rows == 0               # ...with no AI label: a human labels it from scratch


def test_labeler_retried_once_before_giving_up(api_env):
    calls = []

    class FlakyLabeler:
        name = "flaky"

        def label(self, text, labels):
            calls.append(text)
            return ("bad", 0.5) if len(calls) == 1 else (labels[0], 0.7)

    app.dependency_overrides[get_labeler] = lambda: FlakyLabeler()
    try:
        project_id = make_committed_project(api_env)
        add_committed_items(api_env, project_id, ["only one"])
        response = prelabel(project_id, api_env.users["admin"])
    finally:
        app.dependency_overrides.pop(get_labeler, None)

    assert response.json()["labeled"] == 1
    assert calls == ["only one", "only one"]


def test_labeler_down_returns_503_and_saves_nothing(api_env):
    from app.labelers import LabelerUnavailable

    class DownLabeler:
        name = "down"

        def label(self, text, labels):
            raise LabelerUnavailable("no network")

    app.dependency_overrides[get_labeler] = lambda: DownLabeler()
    try:
        project_id = make_committed_project(api_env)
        add_committed_items(api_env, project_id, ["a", "b"])
        response = prelabel(project_id, api_env.users["admin"])
    finally:
        app.dependency_overrides.pop(get_labeler, None)

    assert response.status_code == 503
    statuses = {r[0] for r in api_env.conn.execute(
        "SELECT status FROM items WHERE project_id = %s", (project_id,))}
    assert statuses == {"pending"}


def test_limit_caps_one_run_and_reports_what_is_left(api_env, fake_labeler):
    project_id = make_committed_project(api_env)
    add_committed_items(api_env, project_id, ["a", "b", "c"])

    response = prelabel(project_id, api_env.users["admin"], limit=2)

    assert response.json()["labeled"] == 2
    assert response.json()["remaining_pending"] == 1

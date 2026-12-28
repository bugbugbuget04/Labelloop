"""M3: the stats endpoint."""
from fastapi.testclient import TestClient

from app.main import app
from tests.helpers import auth, add_committed_items, add_prelabeled_items, make_committed_project

client = TestClient(app)


def act(api_env, project_id, decision, final_label=None):
    headers = auth(api_env.users["reviewer"])
    item = client.post(f"/projects/{project_id}/queue/next", headers=headers).json()["id"]
    body = {"decision": decision}
    if final_label:
        body["final_label"] = final_label
    assert client.post(f"/items/{item}/review", headers=headers, json=body).status_code == 200


def test_stats_counts_agreement_and_confusion(api_env):
    project_id = make_committed_project(api_env)
    add_committed_items(api_env, project_id, ["still pending"])
    add_prelabeled_items(api_env, project_id, [
        ("a", "billing"), ("b", "billing"), ("c", "bug"), ("d", "bug"), ("e", None), ("f", "bug"),
    ])
    act(api_env, project_id, "approve")                      # a: billing -> billing
    act(api_env, project_id, "approve")                      # b: billing -> billing
    act(api_env, project_id, "correct", "billing")           # c: bug -> billing
    act(api_env, project_id, "reject")                       # d: no final label
    act(api_env, project_id, "correct", "bug")               # e: human-only

    stats = client.get(f"/projects/{project_id}/stats",
                       headers=auth(api_env.users["annotator"])).json()

    assert stats["total"] == 7
    assert stats["by_status"] == {"pending": 1, "pre_labeled": 1, "in_review": 0,
                                  "approved": 2, "corrected": 2, "rejected": 1}
    assert stats["reviewed"] == 5
    assert stats["agreement_pct"] == 66.7                    # 2 of the 3 AI labels compared
    assert stats["human_only"] == 1
    assert stats["confusion"] == [
        {"ai_label": "billing", "final_label": "billing", "count": 2},
        {"ai_label": "bug", "final_label": "billing", "count": 1},
    ]
    assert stats["per_reviewer"][0]["reviewed"] == 5


def test_stats_on_a_fresh_project_has_no_agreement_yet(api_env):
    project_id = make_committed_project(api_env)
    stats = client.get(f"/projects/{project_id}/stats",
                       headers=auth(api_env.users["admin"])).json()
    assert stats["agreement_pct"] is None and stats["total"] == 0


def test_stats_unknown_project_is_404(api_env):
    assert client.get("/projects/999999999/stats",
                      headers=auth(api_env.users["admin"])).status_code == 404


def test_projects_and_users_lists(api_env):
    project_id = make_committed_project(api_env)
    projects = client.get("/projects", headers=auth(api_env.users["annotator"])).json()
    assert {"id": project_id, "name": f"{api_env.prefix}proj", "labels": ["billing", "bug"]} in projects
    assert client.get("/users").status_code == 401               # no longer public
    assert client.get("/users", headers=auth(api_env.users["reviewer"])).status_code == 403
    names = [u["name"] for u in client.get("/users", headers=auth(api_env.users["admin"])).json()]
    assert f"{api_env.prefix}admin" in names

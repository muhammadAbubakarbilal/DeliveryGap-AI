from test_grounded_analysis import authorized_baseline


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_github_configure_sync_and_token_is_not_exposed(client, login, database, monkeypatch):
    base, _ = authorized_baseline(client, login, database)
    configured = client.post(
        base + "/github",
        json={"owner": "acme", "repository": "shopflow", "access_token": "secret-token"},
    )
    assert configured.status_code == 200, configured.text
    assert "secret-token" not in configured.text
    assert configured.json()["token_last4"] == "oken"

    monkeypatch.setattr(
        "app.domains.integrations.github_service.httpx.get",
        lambda url, **kwargs: FakeResponse(
            [
                {
                    "number": 12,
                    "title": "Reset password",
                    "body": "Implementation",
                    "html_url": "https://github.com/acme/shopflow/pull/12",
                    "state": "open",
                }
            ]
            if "/pulls?" in url
            else {
                "check_runs": [
                    {
                        "id": 42,
                        "name": "Email acceptance",
                        "head_sha": "abc",
                        "conclusion": "failure",
                    }
                ]
            }
            if "/check-runs?" in url
            else [{"number": 7, "title": "Reset task", "state": "closed"}]
        ),
    )
    synced = client.post(base + "/github/sync", json={"access_token": "secret-token"})
    assert synced.status_code == 200, synced.text
    assert synced.json()["synced"] == 3
    artifacts = client.get(base + "/artifacts").json()
    assert any(
        row["provider"] == "github" and row["external_id"].endswith(":PR-12") for row in artifacts
    )
    assert any(row["kind"] == "test" and row["status"] == "failure" for row in artifacts)
    for artifact in artifacts:
        history = client.get(base + f"/artifacts/{artifact['id']}/history")
        assert history.status_code == 200, history.text
    login("outsider")
    assert client.get(base + "/github").status_code == 404
    assert (
        client.post(base + "/github/sync", json={"access_token": "secret-token"}).status_code == 404
    )


def test_github_rejects_wrong_token(client, login, database):
    base, _ = authorized_baseline(client, login, database)
    client.post(
        base + "/github",
        json={"owner": "acme", "repository": "shopflow", "access_token": "correct"},
    )
    response = client.post(base + "/github/sync", json={"access_token": "wrong"})
    assert response.status_code == 403

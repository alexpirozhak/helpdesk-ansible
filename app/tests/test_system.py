def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["database"] == "ok"
    assert r.headers["X-Served-By"] == "pytest"


def test_liveness_and_version(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/version").json()["instance"] == "pytest"


def test_metrics(client, ticket):
    client.get("/")
    client.get("/does-not-exist")
    body = client.get("/metrics").text
    assert "helpdesk_http_requests_total" in body
    assert 'handler="/api/tickets"' in body
    assert 'handler="unmatched"' in body
    assert "helpdesk_tickets_created_total" in body
    assert 'helpdesk_tickets{status="new"} 1.0' in body
    assert "helpdesk_db_up 1.0" in body
    assert 'helpdesk_app_info{environment="test"' in body


def test_health_degraded_when_db_down(client):
    from sqlalchemy import create_engine

    client.app.state.engine = create_engine("sqlite:////nonexistent/dir/db.sqlite")
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json()["database"] == "unavailable"


def test_cli_seed(tmp_path, monkeypatch, capsys):
    from helpdesk import cli

    monkeypatch.setenv("HELPDESK_DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")
    assert cli.main(["init-db"]) == 0
    assert cli.main(["check-db"]) == 0
    assert cli.main(["seed", "--count", "5"]) == 0
    assert cli.main(["seed", "--if-empty"]) == 0
    assert "skipped" in capsys.readouterr().out

def test_create_ticket(client):
    r = client.post("/api/tickets", json={"title": "Немає мережі", "requester": "Олена Коваль"})
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "new"
    assert body["priority"] == "medium"
    assert body["is_overdue"] is False


def test_create_ticket_validation(client):
    r = client.post("/api/tickets", json={"title": "x", "requester": ""})
    assert r.status_code == 422


def test_create_ticket_invalid_priority(client):
    r = client.post("/api/tickets", json={"title": "Тест", "requester": "Іван", "priority": "urgent"})
    assert r.status_code == 422


def test_get_ticket(client, ticket):
    r = client.get(f"/api/tickets/{ticket['id']}")
    assert r.status_code == 200
    assert r.json()["title"] == "Не працює принтер"
    assert r.json()["comments"] == []


def test_get_missing_ticket(client):
    assert client.get("/api/tickets/9999").status_code == 404


def test_list_and_filter(client, ticket):
    client.post(
        "/api/tickets", json={"title": "VPN", "requester": "Тарас", "priority": "low", "category": "network"}
    )
    assert len(client.get("/api/tickets").json()) == 2
    assert len(client.get("/api/tickets", params={"priority": "high"}).json()) == 1
    assert len(client.get("/api/tickets", params={"category": "network"}).json()) == 1
    assert len(client.get("/api/tickets", params={"q": "принтер"}).json()) == 1


def test_status_lifecycle(client, ticket):
    tid = ticket["id"]
    r = client.patch(f"/api/tickets/{tid}", json={"status": "in_progress", "assignee": "Адмін"})
    assert r.status_code == 200
    assert r.json()["assignee"] == "Адмін"
    r = client.patch(f"/api/tickets/{tid}", json={"status": "resolved"})
    assert r.json()["status"] == "resolved"
    assert r.json()["resolved_at"] is not None
    r = client.patch(f"/api/tickets/{tid}", json={"status": "closed"})
    assert r.json()["status"] == "closed"


def test_invalid_transition(client, ticket):
    r = client.patch(f"/api/tickets/{ticket['id']}", json={"status": "resolved"})
    assert r.status_code == 409


def test_comments(client, ticket):
    r = client.post(
        f"/api/tickets/{ticket['id']}/comments", json={"author": "Адмін", "body": "Взяв у роботу"}
    )
    assert r.status_code == 201
    detail = client.get(f"/api/tickets/{ticket['id']}").json()
    assert len(detail["comments"]) == 1


def test_delete(client, ticket):
    assert client.delete(f"/api/tickets/{ticket['id']}").status_code == 204
    assert client.get(f"/api/tickets/{ticket['id']}").status_code == 404


def test_stats(client, ticket):
    stats = client.get("/api/stats").json()
    assert stats["total"] == 1
    assert stats["open"] == 1
    assert stats["by_priority"] == {"high": 1}
    assert stats["avg_resolution_hours"] is None


def test_stats_avg_resolution(client, ticket):
    client.patch(f"/api/tickets/{ticket['id']}", json={"status": "in_progress"})
    client.patch(f"/api/tickets/{ticket['id']}", json={"status": "resolved"})
    stats = client.get("/api/stats").json()
    assert stats["avg_resolution_hours"] is not None
    assert stats["avg_resolution_hours"] >= 0


def test_stats_race_with_stale_identity_map(client, ticket):
    """Регресійний тест для бага v1.1.0 (знайдений навантажувальним тестом).

    Сесія A завантажила заявку (resolved_at = None), паралельний запит у сесії B
    вирішив її. get_stats у сесії A не повинна падати з TypeError.
    """
    from helpdesk import services

    factory = client.app.state.session_factory
    with factory() as session_a:
        loaded = services.list_tickets(session_a)  # заявка потрапляє в identity map сесії A
        with factory() as session_b:
            t = services.get_ticket(session_b, ticket["id"])
            services.change_status(session_b, t, "in_progress")
            services.change_status(session_b, t, "resolved")
        stats = services.get_stats(session_a)
        assert loaded  # посилання утримує об'єкти в identity map, як у веб-маршруті
    assert stats.avg_resolution_hours is not None

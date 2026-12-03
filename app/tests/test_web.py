def test_index_page(client, ticket):
    r = client.get("/")
    assert r.status_code == 200
    assert "Не працює принтер" in r.text
    assert "pytest" in r.text  # ім'я екземпляра у футері


def test_new_ticket_form(client):
    r = client.get("/tickets/new")
    assert r.status_code == 200
    assert "Нова заявка" in r.text


def test_create_ticket_via_form(client):
    r = client.post(
        "/tickets",
        data={
            "title": "Зламана миша",
            "requester": "Марія Бондар",
            "category": "hardware",
            "priority": "low",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    page = client.get(r.headers["location"])
    assert "Зламана миша" in page.text
    assert "Заявку створено" in page.text


def test_form_validation_error(client):
    r = client.post("/tickets", data={"title": "a", "requester": ""})
    assert r.status_code == 422
    assert "Перевірте дані форми" in r.text


def test_status_change_via_form(client, ticket):
    r = client.post(f"/tickets/{ticket['id']}/status", data={"status": "in_progress"})
    assert r.status_code == 200
    assert "Статус змінено" in r.text


def test_invalid_status_via_form(client, ticket):
    r = client.post(f"/tickets/{ticket['id']}/status", data={"status": "closed"})
    assert "Статус змінено" in r.text  # new -> closed дозволено
    r = client.post(f"/tickets/{ticket['id']}/status", data={"status": "resolved"})
    assert "Недопустимий перехід" in r.text


def test_comment_and_assign_via_form(client, ticket):
    client.post(f"/tickets/{ticket['id']}/assign", data={"assignee": "Сисадмін"})
    r = client.post(
        f"/tickets/{ticket['id']}/comments", data={"author": "Сисадмін", "body": "Замінено картридж"}
    )
    assert "Замінено картридж" in r.text
    assert "Сисадмін" in r.text


def test_missing_ticket_page(client):
    assert client.get("/tickets/12345").status_code == 404


def test_filters(client, ticket):
    r = client.get("/", params={"status": "open", "priority": "high", "q": "принтер"})
    assert "Не працює принтер" in r.text
    r = client.get("/", params={"status": "closed"})
    assert "Заявок не знайдено" in r.text

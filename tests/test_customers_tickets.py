def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["llm_configured"] is False


def test_customer_crud(client):
    payload = {"name": "Meera Iyer", "email": "Meera@Example.com", "phone": "9999999999"}
    created = client.post("/customers", json=payload)
    assert created.status_code == 201
    data = created.json()
    assert data["email"] == "meera@example.com"

    duplicate = client.post("/customers", json=payload)
    assert duplicate.status_code == 409

    listed = client.get("/customers")
    assert listed.status_code == 200
    assert any(item["id"] == data["id"] for item in listed.json())

    fetched = client.get(f"/customers/{data['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Meera Iyer"

    patched = client.patch(f"/customers/{data['id']}", json={"name": "Meera R. Iyer"})
    assert patched.status_code == 200
    assert patched.json()["name"] == "Meera R. Iyer"

    invalid = client.post("/customers", json={"name": "X", "email": "not-an-email"})
    assert invalid.status_code == 422

    deleted = client.delete(f"/customers/{data['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/customers/{data['id']}").status_code == 404


def test_ticket_crud_and_customer_guard(client, customer, ticket):
    assert ticket["status"] == "open"
    assert ticket["customer_id"] == customer["id"]

    missing_customer = client.post(
        "/tickets",
        json={"customer_id": 999, "subject": "No owner", "description": "Should fail"},
    )
    assert missing_customer.status_code == 404

    filtered = client.get(f"/tickets?customer_id={customer['id']}")
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1

    patched = client.patch(f"/tickets/{ticket['id']}", json={"status": "in_progress"})
    assert patched.status_code == 200
    assert patched.json()["status"] == "in_progress"

    invalid_status = client.patch(f"/tickets/{ticket['id']}", json={"status": "banana"})
    assert invalid_status.status_code == 422

    blocked_delete = client.delete(f"/customers/{customer['id']}")
    assert blocked_delete.status_code == 409

    deleted = client.delete(f"/tickets/{ticket['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/tickets/{ticket['id']}").status_code == 404

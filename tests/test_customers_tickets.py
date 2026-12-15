from app.models import Approval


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


def test_customer_can_close_only_their_open_or_in_progress_tickets(client, customer, ticket):
    other_customer = client.post(
        "/customers", json={"name": "Other Person", "email": "other@example.com"}
    ).json()

    foreign_close = client.post(
        f"/tickets/{ticket['id']}/close", json={"customer_id": other_customer["id"]}
    )
    assert foreign_close.status_code == 404
    assert client.get(f"/tickets/{ticket['id']}").json()["status"] == "open"

    closed = client.post(
        f"/tickets/{ticket['id']}/close", json={"customer_id": customer["id"]}
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"

    already_closed = client.post(
        f"/tickets/{ticket['id']}/close", json={"customer_id": customer["id"]}
    )
    assert already_closed.status_code == 200
    assert already_closed.json()["status"] == "closed"

    second_ticket = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Second issue",
            "description": "A separate issue to close.",
        },
    ).json()
    client.patch(f"/tickets/{second_ticket['id']}", json={"status": "in_progress"})
    in_progress_close = client.post(
        f"/tickets/{second_ticket['id']}/close", json={"customer_id": customer["id"]}
    )
    assert in_progress_close.status_code == 200
    assert in_progress_close.json()["status"] == "closed"

    client.patch(f"/tickets/{second_ticket['id']}", json={"status": "replacement_approved"})
    blocked = client.post(
        f"/tickets/{second_ticket['id']}/close", json={"customer_id": customer["id"]}
    )
    assert blocked.status_code == 409
    assert (
        client.get(f"/tickets/{second_ticket['id']}").json()["status"]
        == "replacement_approved"
    )


def test_customer_cannot_close_ticket_with_pending_replacement_approval(
    client, db_session, customer, ticket
):
    db_session.add(
        Approval(
            thread_id=f"cust-{customer['id']}-test",
            interrupt_id="interrupt-test",
            ticket_id=ticket["id"],
            customer_id=customer["id"],
        )
    )
    db_session.commit()

    response = client.post(
        f"/tickets/{ticket['id']}/close", json={"customer_id": customer["id"]}
    )

    assert response.status_code == 409
    assert client.get(f"/tickets/{ticket['id']}").json()["status"] == "open"

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.services import agent as agent_service

MANAGER = {"X-Manager-Key": "test-manager-key"}


class FakeToolModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def make_agent(messages, checkpointer=None):
    model = FakeToolModel(messages=iter(messages))
    return agent_service.build_support_agent(model, checkpointer or InMemorySaver())


def proposal(customer_id, ticket_id, justification="Battery health is below the policy threshold."):
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "approve_replacement",
                "args": {
                    "ticket_id": ticket_id,
                    "customer_id": customer_id,
                    "justification": justification,
                },
                "id": "call_replace_1",
            }
        ],
    )


def start_pending(client, customer, ticket, monkeypatch, final_message="Approved."):
    fake_agent = make_agent(
        [proposal(customer["id"], ticket["id"]), AIMessage(content=final_message)]
    )
    monkeypatch.setattr(agent_service, "_agent", fake_agent)
    response = client.post(
        "/chat",
        json={
            "customer_id": customer["id"],
            "message": (
                "My laptop battery is failing. Please check the warranty "
                "and approve a replacement."
            ),
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["awaiting_approval"] is True
    assert body["approval"]["status"] == "pending"
    assert body["approval"]["ticket_id"] == ticket["id"]
    return body


def test_pending_approval_does_not_change_ticket_then_approve(
    client, customer, ticket, monkeypatch
):
    body = start_pending(client, customer, ticket, monkeypatch)
    approval_id = body["approval"]["id"]
    thread_id = body["thread_id"]

    ticket_before = client.get(f"/tickets/{ticket['id']}").json()
    assert ticket_before["status"] == "open"

    pending = client.get("/approvals?status=pending", headers=MANAGER)
    assert pending.status_code == 200
    assert pending.json()[0]["customer_name"] == customer["name"]
    assert pending.json()[0]["ticket_subject"] == ticket["subject"]

    approved = client.post(
        f"/approvals/{approval_id}/approve",
        headers=MANAGER,
        json={"reviewer": "Priya Sharma", "note": "Evidence checked."},
    )
    assert approved.status_code == 200, approved.text
    approval = approved.json()["approval"]
    assert approval["status"] == "approved"
    assert approval["decision"] == "approve"
    assert approval["reviewer"] == "Priya Sharma"
    assert approval["decided_at"]
    assert approval["resolution_message"]
    assert "approved" in approved.json()["message"].lower()

    ticket_after = client.get(f"/tickets/{ticket['id']}").json()
    assert ticket_after["status"] == "replacement_approved"

    duplicate = client.post(
        f"/approvals/{approval_id}/approve",
        headers=MANAGER,
        json={"reviewer": "Priya Sharma"},
    )
    assert duplicate.status_code == 409

    history = client.get(
        f"/chat/{thread_id}/history", params={"customer_id": customer["id"]}
    )
    assert history.status_code == 200
    history_body = history.json()
    assert any(message["role"] == "user" for message in history_body["messages"])
    assert history_body["latest_approval"]["status"] == "approved"


def test_reject_never_executes_replacement(client, customer, ticket, monkeypatch):
    body = start_pending(
        client,
        customer,
        ticket,
        monkeypatch,
        final_message="The replacement request was rejected by a manager.",
    )
    approval_id = body["approval"]["id"]

    rejected = client.post(
        f"/approvals/{approval_id}/reject",
        headers=MANAGER,
        json={"reviewer": "Ravi Kumar", "note": "Battery health evidence is insufficient."},
    )
    assert rejected.status_code == 200, rejected.text
    approval = rejected.json()["approval"]
    assert approval["status"] == "rejected"
    assert approval["decision"] == "reject"
    assert approval["decision_note"] == "Battery health evidence is insufficient."

    ticket_after = client.get(f"/tickets/{ticket['id']}").json()
    assert ticket_after["status"] == "open"


def test_edit_approval_executes_edited_args(client, customer, ticket, monkeypatch):
    body = start_pending(
        client,
        customer,
        ticket,
        monkeypatch,
        final_message="The edited replacement request was approved.",
    )
    approval_id = body["approval"]["id"]

    edited = client.post(
        f"/approvals/{approval_id}/edit",
        headers=MANAGER,
        json={
            "reviewer": "Priya Sharma",
            "note": "Clarified justification.",
            "justification": (
                "Edited: battery health is 71 percent, below the 80 percent policy limit."
            ),
        },
    )
    assert edited.status_code == 200, edited.text
    approval = edited.json()["approval"]
    assert approval["status"] == "approved"
    assert approval["decision"] == "edit"
    assert approval["edited_args"]["justification"].startswith("Edited:")
    assert approval["proposed_args"]["justification"] != approval["edited_args"]["justification"]

    ticket_after = client.get(f"/tickets/{ticket['id']}").json()
    assert ticket_after["status"] == "replacement_approved"


def test_invalid_customer_proposal_is_auto_rejected(client, customer, ticket, monkeypatch):
    fake_agent = make_agent(
        [
            proposal(999, ticket["id"]),
            AIMessage(
                content="I could not submit that request because the customer did not match."
            ),
        ]
    )
    monkeypatch.setattr(agent_service, "_agent", fake_agent)

    response = client.post(
        "/chat",
        json={"customer_id": customer["id"], "message": "Please approve a replacement."},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["awaiting_approval"] is False
    assert "could not submit" in body["reply"].lower()

    assert client.get("/approvals", headers=MANAGER).json() == []
    ticket_after = client.get(f"/tickets/{ticket['id']}").json()
    assert ticket_after["status"] == "open"


def test_manager_endpoints_require_key(client, customer, ticket, monkeypatch):
    body = start_pending(client, customer, ticket, monkeypatch)
    approval_id = body["approval"]["id"]
    assert client.get("/approvals").status_code == 401
    assert (
        client.post(
            f"/approvals/{approval_id}/approve", json={"reviewer": "Sneaky"}
        ).status_code
        == 401
    )
    assert client.get("/manager/verify", headers=MANAGER).status_code == 200
    assert client.get("/manager/verify").status_code == 401


def test_history_rejects_other_customer(client, customer, ticket, monkeypatch):
    body = start_pending(client, customer, ticket, monkeypatch)
    other = client.post(
        "/customers", json={"name": "Other Person", "email": "other@example.com"}
    ).json()
    response = client.get(
        f"/chat/{body['thread_id']}/history", params={"customer_id": other["id"]}
    )
    assert response.status_code == 403


def test_agent_closes_ticket_after_explicit_customer_request(client, customer, ticket, monkeypatch):
    fake_agent = make_agent(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "close_ticket",
                        "args": {"ticket_id": ticket["id"]},
                        "id": "call_close_1",
                    }
                ],
            ),
            AIMessage(content=f"Ticket #{ticket['id']} is closed."),
        ]
    )
    monkeypatch.setattr(agent_service, "_agent", fake_agent)

    response = client.post(
        "/chat",
        json={
            "customer_id": customer["id"],
            "message": f"Please close ticket #{ticket['id']}; I no longer need help.",
        },
    )

    assert response.status_code == 200, response.text
    assert client.get(f"/tickets/{ticket['id']}").json()["status"] == "closed"


def test_agent_cannot_close_another_customers_ticket(client, customer, ticket, monkeypatch):
    fake_agent = make_agent(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "close_ticket",
                        "args": {"ticket_id": ticket["id"]},
                        "id": "call_close_2",
                    }
                ],
            ),
            AIMessage(content="That ticket was not found for your account."),
        ]
    )
    monkeypatch.setattr(agent_service, "_agent", fake_agent)
    other_customer = client.post(
        "/customers", json={"name": "Other Person", "email": "other@example.com"}
    ).json()

    response = client.post(
        "/chat",
        json={
            "customer_id": other_customer["id"],
            "message": f"Please close ticket #{ticket['id']}.",
        },
    )

    assert response.status_code == 200, response.text
    assert client.get(f"/tickets/{ticket['id']}").json()["status"] == "open"

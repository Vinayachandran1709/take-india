"""Common questions remain scoped and preserve owner order."""

from app.api.dependencies import get_current_merchant
from app.v1_main import app
from tests.helpers import merchant
from tests.test_vertical_workflows import v1_client as v1_client


async def test_questions_are_ordered_validated_visible_and_tenant_scoped(v1_client, db, monkeypatch):
    first = await merchant(db)
    second = await merchant(db, slug="no-faq", email="no-faq@example.test")
    current = first
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: current)
    path = "/api/v1/merchants/me/faqs"
    payload = [
        {"question": "  Where are you?  ", "answer": "<b>Near the station</b>", "is_active": True},
        {"question": "Can I park?", "answer": "Yes, behind the studio.", "is_active": False},
    ]
    saved = await v1_client.put(path, json=payload)
    assert saved.status_code == 200
    assert [item["question"] for item in saved.json()] == ["Where are you?", "Can I park?"]
    assert (await v1_client.get(path)).json() == saved.json()
    repeated = [payload[0], {**payload[1], "question": "WHERE ARE YOU?"}]
    assert (await v1_client.put(path, json=repeated)).status_code == 400
    assert (await v1_client.put(path, json=payload * 7)).status_code == 400
    assert (await v1_client.put(path, json=[{**payload[0], "answer": " "}])).status_code == 400
    public = await v1_client.get("/api/v1/storefront/" + first.slug)
    assert public.json()["faqs"] == [{
        "question": "Where are you?", "answer": "<b>Near the station</b>",
    }]
    current = second
    assert (await v1_client.get(path)).json() == []
    assert (await v1_client.put(path, json=payload[1:])).status_code == 200
    assert (await v1_client.get("/api/v1/storefront/" + second.slug)).json()["faqs"] == []
    current = first
    assert (await v1_client.get(path)).json() == saved.json()

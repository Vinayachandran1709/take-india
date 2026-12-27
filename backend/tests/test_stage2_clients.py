import io
from uuid import uuid4

from openpyxl import Workbook

from app.api.dependencies import get_current_merchant
from app.v1_main import app
from tests.helpers import merchant
from tests.test_vertical_workflows import v1_client as v1_client


async def test_client_import_preview_write_repeat_and_clinic(v1_client, db, monkeypatch):
    owner = await merchant(db)
    other = await merchant(db, slug="other-clinic", email="other-clinic@example.com")
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    root = "/api/v1/merchants/me/clients"
    data = (
        b"Mobile,Student,Person,Paid upto,Last visit,Note\n"
        b"9876543210,Synthetic Owner,Synthetic Child,,5/2/2029,Short note\n"
        b"123456789,Invalid line,,,,\n"
    )
    preview = await v1_client.post(root + "/import/preview", params={"format": "csv"}, content=data)
    assert preview.status_code == 200
    body = preview.json()
    assert body["ready_count"] == 1 and body["ready"][0]["last_visit"] == "2029-02-05"
    assert "9 digits" in body["errors"][0]["message"]
    empty = await v1_client.get(root)
    assert empty.json()["total"] == 0

    params = {"format": "csv", "request_id": str(uuid4()), "permission": "true"}
    saved = await v1_client.post(root + "/import", params=params, content=data)
    assert saved.json() == {"created": 1, "updated": 0}
    assert (
        await v1_client.post(root + "/import", params=params, content=data)
    ).json() == saved.json()
    params["request_id"] = str(uuid4())
    assert (await v1_client.post(root + "/import", params=params, content=data)).json() == {
        "created": 0,
        "updated": 1,
    }
    found = await v1_client.get(root, params={"search": "Synthetic Child"})
    row = found.json()["items"][0]
    url = root + "/" + row["id"]
    profile = await v1_client.get(url)
    assert profile.headers["Cache-Control"] == "no-store"
    assert profile.json()["people"][0]["note"] == "Short note"
    assert profile.json()["message_allowed"] and not profile.json()["offers_allowed"]
    await v1_client.post(url + "/stop")
    assert not (await v1_client.get(url)).json()["message_allowed"]
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: other)
    assert (await v1_client.get(url)).status_code == 404
    assert (await v1_client.get(root, params={"search": "Synthetic Child"})).json()["total"] == 0


async def test_client_import_rejects_oversize_and_uncached_formula(v1_client, db, monkeypatch):
    owner = await merchant(db)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    path = "/api/v1/merchants/me/clients/import/preview"
    oversized = await v1_client.post(path, params={"format": "csv"}, content=b" " * (2**21 + 1))
    assert (
        oversized.status_code == 400 and oversized.json()["error"]["code"] == "IMPORT_FILE_INVALID"
    )
    workbook = Workbook()
    workbook.active.append(["Name", "Phone"])
    workbook.active.append(["=1+1", "9876543210"])
    result = io.BytesIO()
    workbook.save(result)
    response = await v1_client.post(path, params={"format": "xlsx"}, content=result.getvalue())
    assert response.status_code == 200
    assert response.json()["ready_count"] == 0
    assert "formulas without a saved value" in response.json()["errors"][0]["message"]

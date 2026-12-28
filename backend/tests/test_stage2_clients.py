import io
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook

from app.api.dependencies import get_current_merchant
from app.models import Customer
from app.services import client_import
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

async def test_import_caps_rows_and_unpacked_size(v1_client, db, monkeypatch):
    owner = await merchant(db)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    path = "/api/v1/merchants/me/clients/import/preview"
    rows = b"Name,Phone\n" + b"Sample,9876543210\n" * 2000
    response = await v1_client.post(path, params={"format": "csv"}, content=rows)
    assert response.status_code == 200
    assert response.json()["ready_count"] + len(response.json()["errors"]) == 2000
    over = await v1_client.post(
        path, params={"format": "csv"}, content=rows + b"One more,9876543211",
    )
    assert over.status_code == 400 and over.json()["error"]["code"] == "IMPORT_FILE_INVALID"
    wrong = await v1_client.post(path, params={"format": "pdf"}, content=b"Synthetic file")
    assert wrong.status_code == 400
    # Use a tiny fixture to exercise the size check without building a large archive.
    packed = io.BytesIO()
    with ZipFile(packed, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b" " * 65)
    monkeypatch.setattr(client_import, "UNPACKED_MAX", 64)
    inflated = await v1_client.post(path, params={"format": "xlsx"}, content=packed.getvalue())
    assert inflated.status_code == 400
    assert "too large when opened" in inflated.json()["error"]["message"]

async def test_import_rejects_eleventh_person_and_keeps_the_first_client_name(
    v1_client, db, monkeypatch,
):
    owner = await merchant(db)
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    root = "/api/v1/merchants/me/clients"
    csv = "Name,Phone,Person\n" + "".join(
        f"Parent {index},9000000001,Child {index}\n" for index in range(1, 12)
    )
    preview = await v1_client.post(
        root + "/import/preview", params={"format": "csv"}, content=csv,
    )
    assert preview.json()["ready_count"] == 10
    assert preview.json()["errors"] == [{
        "row": 12, "message": "This phone number already has 10 people.",
    }]
    saved = await v1_client.post(root + "/import", params={
        "format": "csv", "request_id": str(uuid4()),
    }, content=csv)
    assert saved.json() == {"created": 10, "updated": 0}
    profile = (await v1_client.get(root)).json()["items"][0]
    assert profile["full_name"] == "Parent 1"
    update = await v1_client.put(f"{root}/{profile['id']}/people/{uuid4()}", json={
        "name": "Another child", "active": True,
    })
    assert update.status_code == 409 and update.json()["error"]["code"] == "PEOPLE_LIMIT"



async def test_client_contact_duplicate_names_the_local_client_without_merging(
    v1_client, db, monkeypatch,
):
    owner = await merchant(db)
    first = Customer(merchant_id=owner.id, phone_number="+919000000001", full_name="Synthetic One")
    second = Customer(merchant_id=owner.id, phone_number="+919000000002", full_name="Synthetic Two")
    db.add_all([first, second])
    await db.commit()
    monkeypatch.setitem(app.dependency_overrides, get_current_merchant, lambda: owner)
    path = f"/api/v1/merchants/me/clients/{first.id}"
    duplicate = await v1_client.patch(path, json={"name": "Renamed", "phone": second.phone_number})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"] == {
        "code": "PHONE_EXISTS", "message": "This number is already saved for Synthetic Two.",
        "details": {"id": str(second.id), "name": "Synthetic Two"},
    }
    await db.refresh(first)
    assert first.full_name == "Synthetic One"
    saved = await v1_client.patch(path, json={"name": "Renamed", "phone": "9000000003"})
    assert saved.status_code == 200
    await db.refresh(first)
    assert first.full_name == "Renamed"

"""Unbound ORM state only: no engine, database, provider or network access."""

from pydantic import ValidationError
from sqlalchemy.exc import MissingGreenlet
from sqlalchemy.orm import Session, make_transient_to_detached
from sqlalchemy.orm.attributes import set_committed_value

from app.schemas.api import MerchantOut
from unit_tests.test_onboarding import SetupDatabase, first_class, identity
from unit_tests.test_owner_sessions import auth_runtime as auth_runtime
from unit_tests.test_owner_sessions import client_for_auth, login


class ExpiredTimestampDatabase(SetupDatabase):
    def __init__(self):
        super().__init__()
        self.refreshes = 0
        self.implicit_loads = 0
        # Preserve the existing model values before marking the instance persisted.
        for column in self.merchant.__table__.columns:
            setattr(self.merchant, column.key, getattr(self.merchant, column.key))
        make_transient_to_detached(self.merchant)
        self.orm = Session()
        self.orm.add(self.merchant)
        self.orm.get_bind = self.forbid_implicit_io

    def forbid_implicit_io(self, *args, **kwargs):
        self.implicit_loads += 1
        raise MissingGreenlet("Synchronous expired-attribute load is forbidden")

    async def commit(self):
        await super().commit()
        if self.merchant.onboarding_status != "profile":
            # SQL-expression onupdate expires this field even with expire_on_commit=False.
            self.orm.expire(self.merchant, ["updated_at"])

    async def refresh(self, item):
        assert item is self.merchant
        self.refreshes += 1
        set_committed_value(item, "updated_at", self.now)


async def test_onboarding_responses_explicitly_load_server_timestamp_after_each_write(auth_runtime):
    db = ExpiredTimestampDatabase()
    try:
        async with client_for_auth(db) as client:
            nonce = await login(client, db)
            headers = {"X-CSRF-Token": nonce}
            responses = []
            for path, data in (("identity", identity()), ("first-service", first_class()),
                               ("finish", {"change_cutoff_hours": 24})):
                response = await client.post(
                    f"/api/v1/onboarding/{path}", json=data, headers=headers)
                assert response.status_code == 200
                assert response.json()["merchant"]["updated_at"] == db.now.isoformat().replace(
                    "+00:00", "Z")
                responses.append(response.json()["merchant"]["onboarding_status"])
            assert responses == ["service", "policy", "complete"]
            assert db.refreshes == 3
            assert db.implicit_loads == 0
    finally:
        db.orm.close()


def test_expired_server_timestamp_reproduces_serialization_hazard_without_a_database():
    db = ExpiredTimestampDatabase()
    try:
        db.orm.expire(db.merchant, ["updated_at"])
        try:
            MerchantOut.model_validate(db.merchant)
        except ValidationError as error:
            fields = [(item["loc"], item["type"]) for item in error.errors(
                include_input=False, include_context=False)]
        else:
            raise AssertionError("Expired server timestamp must require an explicit load")
        assert (("updated_at",), "get_attribute_error") in fields
        assert db.implicit_loads == 1
    finally:
        db.orm.close()

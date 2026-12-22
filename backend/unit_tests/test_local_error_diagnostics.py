"""Pure test-runner privacy checks; no app/DB/provider execution."""

import importlib.util
from pathlib import Path

source = Path(__file__).resolve().parents[2] / "e2e/server_diagnostics.py"
spec = importlib.util.spec_from_file_location("local_diagnostics", source)
diagnostics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diagnostics)


def test_local_error_diagnostics_only_allow_static_category_state_and_source():
    private = "synthetic-secret-token-and-sql-must-not-escape"
    try:
        exec(compile("raise ValueError('synthetic-private-value')", "onboarding.py", "exec"))
    except ValueError as error:
        result = diagnostics.safe_exception(error, "onboarding.first-service")
    assert result == {"route": "onboarding.first-service", "category": "ValueError",
                      "sqlstate": None, "source": {"file": "onboarding.py", "line": 1}}
    unknown = type("UnlistedPrivateException", (Exception,), {})(private)
    unknown.sqlstate = {"payload": private}
    unknown.statement = private
    unknown.params = {"secret": private}
    result = diagnostics.safe_exception(unknown, private)
    assert result == {"route": "other", "category": "failure", "sqlstate": None, "source": None}
    assert private not in str(result)


def test_local_database_error_state_is_reported_without_sql_or_parameters():
    error = type("IntegrityError", (Exception,), {})("private statement and parameters")
    error.orig = type("SyntheticDriverError", (Exception,), {})()
    error.orig.sqlstate = "23503"
    assert diagnostics.safe_exception(error, "onboarding.first-service") == {
        "route": "onboarding.first-service", "category": "IntegrityError", "sqlstate": "23503",
        "source": None,
    }


def test_only_the_handled_schedule_identity_conflict_is_classified_as_expected():
    private = "synthetic-secret-SQL-payload"
    error = type("IntegrityError", (Exception,), {})(private)
    driver = type("UniqueViolationError", (Exception,), {})(private)
    driver.sqlstate = "23505"
    driver.constraint_name = "uq_batch_schedule_identity"
    error.__cause__ = driver
    value = diagnostics.database_diagnostic(error, "other")
    route = "/api/v1/services/{service_id}/batch-schedules"
    assert private not in str(value)
    assert diagnostics.handled_schedule_conflict(value, route, "POST", 409)
    assert diagnostics.handled_schedule_conflict(value, route + "/{schedule_id}", "PATCH", 409)
    for status in (None, 200, 400, 500):
        assert not diagnostics.handled_schedule_conflict(value, route, "POST", status)
    assert not diagnostics.handled_schedule_conflict(value, route, "DELETE", 409)
    assert not diagnostics.handled_schedule_conflict(
        value, "/api/v1/onboarding/first-service", "POST", 409)
    driver.constraint_name = "another_unique_constraint"
    unknown = diagnostics.database_diagnostic(error, "other")
    assert not diagnostics.handled_schedule_conflict(unknown, route, "POST", 409)
    driver.constraint_name = "uq_batch_schedule_identity"
    driver.sqlstate = "23503"
    wrong_state = diagnostics.database_diagnostic(error, "other")
    assert not diagnostics.handled_schedule_conflict(wrong_state, route, "POST", 409)


async def test_unexpected_database_failure_still_reaches_the_private_error_boundary(monkeypatch):
    import httpx

    from app.core import observability

    error = type("IntegrityError", (Exception,), {})("synthetic-private-SQL")
    error.sqlstate = "23505"
    error.constraint_name = "uq_batch_schedule_identity"
    failures = []

    def captured(exc):
        failures.append(diagnostics.database_diagnostic(exc, "other"))

    async def application(scope, receive, send):
        raise error

    monkeypatch.setattr(observability, "_capture", captured)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(
        app=observability.PrivateErrorBoundary(application)), base_url="http://test") as client:
        response = await client.post("/synthetic")
    assert response.status_code == 500
    assert len(failures) == 1
    assert failures[0]["diagnostic"]["sqlstate"] == "23505"
    assert not diagnostics.handled_schedule_conflict(failures[0],
        "/api/v1/services/{service_id}/batch-schedules", "POST", response.status_code)
    assert "synthetic-private-SQL" not in str(failures) + response.text


def test_conflict_observation_does_not_expose_unknown_constraint_url_or_payload():
    private = "private-synthetic-value"
    result = diagnostics.conflict_observation({"constraint": private, "payload": private},
                                             private, private, 500)
    assert result == {"schedule_conflicts_seen": 1, "schedule_known_constraints": 0,
                      "schedule_conflict_routes": 0, "schedule_http409": 0}
    assert private not in str(result)


def test_schedule_route_metadata_survives_an_outer_scope_without_framework_route():
    identifier = "00000000-0000-4000-8000-000000000001"
    path = f"/api/v1/services/{identifier}/batch-schedules"
    route = diagnostics.schedule_route_template(path, "POST")
    assert route == "/api/v1/services/{service_id}/batch-schedules"
    assert diagnostics.schedule_route_template(path + "/" + identifier, "PATCH") == (
        route + "/{schedule_id}")
    value = {"constraint": "uq_batch_schedule_identity",
             "diagnostic": {"sqlstate": "23505"}}
    assert diagnostics.handled_schedule_conflict(value, route, "POST", 409)
    assert not diagnostics.handled_schedule_conflict(value, route, "POST", 500)
    for invalid in (path + "/", path + "/other", path + "?token=private", "https://private" + path,
                    path.replace(identifier, "private"), "/api/v1/onboarding/first-service"):
        assert diagnostics.schedule_route_template(invalid, "POST") is None
    assert diagnostics.schedule_route_template(path, "GET") is None
    assert diagnostics.schedule_route_template(path, "DELETE") is None


def test_slug_conflict_is_expected_only_for_its_exact_known_handled_route():
    error = type("IntegrityError", (Exception,), {})("private-synthetic-SQL")
    error.sqlstate = "23505"
    error.constraint_name = "uq_merchants_slug"
    value = diagnostics.database_diagnostic(error, "onboarding.identity")
    path = "/api/v1/onboarding/identity"
    assert diagnostics.handled_slug_conflict(value, path, "POST", 409)
    assert not diagnostics.handled_slug_conflict(value, path, "POST", 500)
    assert not diagnostics.handled_slug_conflict(value, path, "PATCH", 409)
    assert not diagnostics.handled_slug_conflict(value, path + "/", "POST", 409)
    assert not diagnostics.handled_slug_conflict(
        value, "/api/v1/onboarding/first-service", "POST", 409)
    error.constraint_name = "unknown_unique_constraint"
    assert not diagnostics.handled_slug_conflict(
        diagnostics.database_diagnostic(error, "onboarding.identity"), path, "POST", 409)
    error.constraint_name = "uq_merchants_slug"
    error.sqlstate = "23503"
    assert not diagnostics.handled_slug_conflict(
        diagnostics.database_diagnostic(error, "onboarding.identity"), path, "POST", 409)
    assert "private-synthetic-SQL" not in str(value)

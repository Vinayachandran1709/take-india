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

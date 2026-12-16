"""Exercise only the native-process functions, never the migration rehearsal."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/rehearse_whatsapp_migration.ps1"
POWERSHELL = shutil.which("powershell.exe")


@pytest.mark.skipif(POWERSHELL is None, reason="Windows PowerShell regression")
def test_native_runner_honours_powershell_location_and_process_result(tmp_path):
    working = tmp_path / "backend with spaces"
    working.mkdir()
    harness = tmp_path / "runner_check.ps1"
    harness.write_text(
        r'''param([string]$Source, [string]$Python, [string]$Working)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    $Source, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count -gt 0) { throw 'Parse failure' }
$functions = @($ast.FindAll({param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
    $node.Name -in @(
        'ConvertTo-NativeArgument', 'Get-NativeFailureKind', 'Invoke-CapturedNative'
    )
}, $true))
if ($functions.Count -ne 3) { throw 'Unexpected function selection' }
# Load function definitions only. Never evaluate the script's top-level body.
foreach ($fn in $functions) { Invoke-Expression $fn.Extent.Text }
Push-Location $Working
try {
    $code = 'import os,sys; print(os.getcwd()); print(repr(sys.argv[1:])); ' +
        'print("synthetic stderr", file=sys.stderr); sys.exit(7)'
    $result = Invoke-CapturedNative $Python @(
        '-I', '-S', '-c', $code, 'value with spaces', '', 'quoted"value', 'trailing space\'
    )
    if ($result.ExitCode -ne 7) { throw 'Exit code lost' }
    if ($result.Output -notcontains $Working) { throw 'Child working directory mismatch' }
    $expected = "['value with spaces', '', 'quoted`"value', 'trailing space\\']"
    if ($result.Output -notcontains $expected) {
        throw 'Native argument round-trip mismatch'
    }
    if ($result.Output -contains 'synthetic stderr') { throw 'Stderr exposed' }
    $examples = [ordered]@{
        'asyncpg.exceptions.InvalidForeignKeyError: synthetic hidden detail' =
            'foreign_key_prerequisite'
        'asyncpg.exceptions.DuplicateTableError: synthetic hidden detail' =
            'table_already_exists'
        'sqlalchemy.exc.CompileError: synthetic hidden detail' = 'ddl_compilation'
        'ModuleNotFoundError: synthetic hidden detail' = 'python_dependency'
        'synthetic unknown error with hidden detail' = 'unclassified'
    }
    foreach ($example in $examples.GetEnumerator()) {
        $diagnostic = Invoke-CapturedNative $Python @(
            '-I', '-S', '-c', 'import sys; print(sys.argv[1],file=sys.stderr); sys.exit(1)',
            $example.Key
        )
        if ($diagnostic.ExitCode -ne 1 -or $diagnostic.FailureKind -ne $example.Value) {
            throw 'Safe diagnostic classification mismatch'
        }
        if ($diagnostic.Output.Count -ne 0 -or $diagnostic.PSObject.Properties['Stderr']) {
            throw 'Native error detail exposed'
        }
    }
    Write-Output 'NATIVE_RUNNER_CHECK=PASS'
} finally { Pop-Location }
''',
        encoding="utf-8",
    )
    result = subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(harness),
         "-Source", str(SCRIPT), "-Python", sys.executable, "-Working", str(working)],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "NATIVE_RUNNER_CHECK=PASS"

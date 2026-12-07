#requires -Version 5.1
param(
    [string]$Python = 'C:\Github_folder\take-india\backend\.venv\Scripts\python.exe'
)

$ErrorActionPreference = 'Stop'
$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$backendDir = Join-Path $repoRoot 'backend'
$probe = Join-Path $PSScriptRoot 'rehearsal_probe.py'
$containerId = $null
$containerName = $null
$step = 'prerequisites'
$failed = $false

function Assert-Exit([int]$Code) {
    if ($Code -ne 0) { throw 'Step failed; details withheld' }
}

function Invoke-Probe([string]$Phase) {
    $expected = 'REHEARSAL {0}: PASS' -f $Phase
    $result = @(& $Python $probe $Phase 2>$null)
    Assert-Exit $LASTEXITCODE
    if ($result -notcontains $expected) { throw 'Probe result missing' }
    Write-Output $expected
}

try {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        throw 'Python prerequisite missing'
    }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker prerequisite missing'
    }
    & docker info *> $null
    Assert-Exit $LASTEXITCODE
    & docker image inspect postgres:16 *> $null
    Assert-Exit $LASTEXITCODE

    # This child process must never inherit a staging URL or outbound credential.
    foreach ($name in @(
        'DATABASE_URL', 'DIRECT_DATABASE_URL', 'TEST_DATABASE_URL',
        'WHATSAPP_API_TOKEN', 'WHATSAPP_PHONE_NUMBER_ID', 'RESEND_API_KEY',
        'RAZORPAY_KEY_ID', 'RAZORPAY_KEY_SECRET', 'RAZORPAY_WEBHOOK_SECRET',
        'RAZORPAY_PLAN_ID', 'META_APP_SECRET', 'META_WEBHOOK_VERIFY_TOKEN',
        'WHATSAPP_APP_SECRET', 'WHATSAPP_WEBHOOK_VERIFY_TOKEN'
    )) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    $disabledEnv = Join-Path $repoRoot '__NO_ENV_FILE_FOR_REHEARSAL__'
    if (Test-Path -LiteralPath $disabledEnv) {
        throw 'Disabled environment-file path unexpectedly exists'
    }
    $env:TAKE_INDIA_ENV_FILE = $disabledEnv
    $env:ENVIRONMENT = 'test'
    $env:ALLOW_TEST_DATABASE_RESET = 'true'
    $env:BILLING_TRIAL_DAYS = '30'

    $suffix = [guid]::NewGuid().ToString('N').Substring(0, 12)
    $containerName = 'typein-wa-rehearsal-' + $suffix
    $database = 'typein_wa_rehearsal_' + $suffix
    $user = 'typein_rehearsal'
    $bytes = New-Object byte[] 16
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $password = 'local-' + ([System.BitConverter]::ToString($bytes) -replace '-', '')
    $env:POSTGRES_USER = $user
    $env:POSTGRES_PASSWORD = $password
    $env:POSTGRES_DB = $database

    $step = 'create fresh local container'
    # Let Docker finish before selecting its output: a live Select-Object -First
    # pipeline can stop the native process and report exit code -1 in PowerShell 5.1.
    $containerOutput = @(& docker run --detach --rm --pull never --name $containerName --env POSTGRES_USER --env POSTGRES_PASSWORD --env POSTGRES_DB --publish '127.0.0.1::5432' postgres:16 2>$null)
    $containerExitCode = $LASTEXITCODE
    $containerId = $containerOutput | Select-Object -First 1
    Assert-Exit $containerExitCode
    if ($containerId -notmatch '^[0-9a-f]{64}$') {
        throw 'Container creation returned an invalid identifier'
    }

    $portLines = @(& docker port $containerId 5432/tcp 2>$null)
    Assert-Exit $LASTEXITCODE
    $localBinding = @($portLines | Where-Object { $_ -match '^127\.0\.0\.1:[0-9]+$' })
    if ($localBinding.Count -ne 1) {
        throw 'Container is not bound exclusively to localhost'
    }
    $port = [int]($localBinding[0].Split(':')[-1])
    if ($port -lt 1024 -or $port -gt 65535) {
        throw 'Invalid local port'
    }
    $env:TEST_DATABASE_URL = 'postgresql://{0}:{1}@127.0.0.1:{2}/{3}' -f $user, $password, $port, $database

    $step = 'wait for fresh local database'
    $ready = $false
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        & docker exec $containerId pg_isready -U $user -d $database *> $null
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw 'Local database did not become ready' }

    Push-Location $backendDir
    try {
        $step = 'fresh database preflight'
        Invoke-Probe 'preflight'

        $step = 'apply baseline migrations locally'
        & $Python -m alembic -c alembic.ini upgrade a81d7e4c902b *> $null
        Assert-Exit $LASTEXITCODE
        Write-Output 'REHEARSAL baseline migration: PASS'

        $step = 'seed synthetic rows'
        Invoke-Probe 'seed'

        $step = 'apply WhatsApp revision locally'
        & $Python -m alembic -c alembic.ini upgrade c82a6d91e5f0 *> $null
        Assert-Exit $LASTEXITCODE
        Invoke-Probe 'upgraded'

        $step = 'downgrade only WhatsApp revision locally'
        & $Python -m alembic -c alembic.ini downgrade a81d7e4c902b *> $null
        Assert-Exit $LASTEXITCODE
        Invoke-Probe 'downgraded'

        $step = 'reapply WhatsApp revision locally'
        & $Python -m alembic -c alembic.ini upgrade c82a6d91e5f0 *> $null
        Assert-Exit $LASTEXITCODE
        Invoke-Probe 'reupgraded'
    }
    finally {
        Pop-Location
    }
}
catch {
    $failed = $true
    Write-Output ('REHEARSAL FAILED at {0}; details withheld' -f $step)
}
finally {
    if ($containerId -and $containerId -match '^[0-9a-f]{64}$') {
        try {
            & docker rm --force $containerId *> $null
            if ($LASTEXITCODE -ne 0) { throw 'Cleanup failed' }
        }
        catch {
            $failed = $true
            Write-Output ('REHEARSAL cleanup FAILED for container {0}' -f $containerName)
        }
    }
    foreach ($name in @(
        'TEST_DATABASE_URL', 'POSTGRES_PASSWORD', 'POSTGRES_USER',
        'POSTGRES_DB', 'ALLOW_TEST_DATABASE_RESET', 'TAKE_INDIA_ENV_FILE'
    )) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
}
if ($failed) { exit 1 }
Write-Output 'REHEARSAL complete; temporary container removed'

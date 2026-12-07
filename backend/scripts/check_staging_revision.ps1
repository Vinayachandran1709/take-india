#requires -Version 5.1
param(
    [string]$Python = 'C:\Github_folder\take-india\backend\.venv\Scripts\python.exe'
)

$ErrorActionPreference = 'Stop'
$projectId = '4c4826a8-0f8d-4ca3-8414-9f0cec36fed7'
$environmentId = 'f995342c-d25e-4167-b926-18a59712c17e'
$serviceId = '04aa0697-24aa-4a9f-a6f2-16aff7916a42'
$probe = Join-Path $PSScriptRoot 'staging_revision_probe.py'
$step = 'prerequisites'

try {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        throw 'Python prerequisite missing'
    }
    if (-not (Get-Command railway -ErrorAction SilentlyContinue)) {
        throw 'Railway CLI prerequisite missing'
    }
    if (Get-ChildItem -LiteralPath $PSScriptRoot -Force -Name -Filter '.env*') {
        throw 'Environment file found beside the script'
    }

    # Explicit IDs avoid any linked project or service in the user's shell.
    # Running from this script directory avoids application .env files.
    Push-Location $PSScriptRoot
    try {
        $step = 'Railway target identity'
        $rawStatus = & railway status --project $projectId --environment $environmentId --json 2>$null
        if ($LASTEXITCODE -ne 0) { throw 'Railway status failed' }
        $status = $rawStatus | ConvertFrom-Json
        if ($status.id -ne $projectId -or $status.name -ne 'take-india') {
            throw 'Project mismatch'
        }
        $environments = @($status.environments.edges | ForEach-Object { $_.node } | Where-Object {
            $_.id -eq $environmentId -and $_.name -eq 'staging'
        })
        if ($environments.Count -ne 1) { throw 'Environment mismatch' }
        $instances = @($environments[0].serviceInstances.edges | ForEach-Object { $_.node } | Where-Object {
            $_.serviceId -eq $serviceId -and $_.serviceName -eq 'typein-v1-api' -and
            $_.environmentId -eq $environmentId
        })
        if ($instances.Count -ne 1) { throw 'Service instance mismatch' }
        Write-Output 'TARGET_OK project=take-india environment=staging service=typein-v1-api'

        # Do not let inherited URLs or tokens become the child process's source.
        foreach ($name in @(
            'DATABASE_URL', 'DIRECT_DATABASE_URL', 'TEST_DATABASE_URL',
            'RAILWAY_PROJECT_ID', 'RAILWAY_ENVIRONMENT_ID', 'RAILWAY_SERVICE_ID',
            'WHATSAPP_API_TOKEN', 'RESEND_API_KEY', 'RAZORPAY_KEY_SECRET'
        )) {
            [Environment]::SetEnvironmentVariable($name, $null, 'Process')
        }
        $disabledEnv = Join-Path $PSScriptRoot '__NO_ENV_FILE_FOR_STAGING_INSPECTION__'
        if (Test-Path -LiteralPath $disabledEnv) {
            throw 'Disabled environment-file path unexpectedly exists'
        }
        $env:TAKE_INDIA_ENV_FILE = $disabledEnv
        $env:ALLOW_TEST_DATABASE_RESET = 'false'

        $step = 'read-only staging revision query'
        $lines = @(& railway run --project $projectId --environment $environmentId --service $serviceId --no-local -- $Python $probe 2>$null)
        if ($LASTEXITCODE -ne 0) { throw 'Railway run or probe failed' }
        $reports = @($lines | Where-Object { $_ -match '^STAGING_REVISION_REPORT=\{' })
        if ($reports.Count -ne 1) { throw 'Expected safe report was not returned' }
        Write-Output $reports[0]
    }
    finally {
        Pop-Location
    }
}
catch {
    Write-Output ('STAGING_REVISION_CHECK=FAILED at {0}; details withheld' -f $step)
    exit 1
}

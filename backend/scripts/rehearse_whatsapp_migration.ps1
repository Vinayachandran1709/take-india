#requires -Version 5.1
param(
    [string]$Python = 'C:\Github_folder\take-india\backend\.venv\Scripts\python.exe',
    [string]$Docker = '',
    [switch]$CheckPrerequisitesOnly
)

$ErrorActionPreference = 'Stop'
$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$backendDir = Join-Path $repoRoot 'backend'
$probe = Join-Path $PSScriptRoot 'rehearsal_probe.py'
$containerId = $null
$containerName = $null
$step = 'prerequisites'
$failed = $false
$failureExitCode = $null

function Assert-Exit([int]$Code) {
    if ($Code -ne 0) {
        $script:failureExitCode = $Code
        throw 'Step failed; details withheld'
    }
}

function ConvertTo-NativeArgument([AllowEmptyString()][string]$Value) {
    if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') { return $Value }
    $escaped = [regex]::Replace($Value, '(\\*)"', '$1$1\"')
    $escaped = [regex]::Replace($escaped, '(\\+)$', '$1$1')
    return '"' + $escaped + '"'
}

function Invoke-CapturedNative([string]$Executable, [string[]]$NativeArguments) {
    # Capture both streams without PowerShell interpreting harmless stderr as an
    # error or stopping a native process before its real exit code is available.
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $Executable
    # Push-Location changes PowerShell's location, not the native process cwd.
    # Alembic resolves both alembic.ini and script_location from its child cwd.
    $startInfo.WorkingDirectory = (Get-Location).ProviderPath
    $startInfo.Arguments = ($NativeArguments | ForEach-Object { ConvertTo-NativeArgument $_ }) -join ' '
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $startInfo
    try {
        [void]$process.Start()
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        $process.WaitForExit()
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        [void]$stderrTask.GetAwaiter().GetResult()
        return [PSCustomObject]@{
            ExitCode = $process.ExitCode
            Output = @($stdout -split '\r?\n' | Where-Object { $_.Length -gt 0 })
        }
    }
    finally {
        $process.Dispose()
    }
}

function Invoke-Probe([string]$Phase) {
    $expected = 'REHEARSAL {0}: PASS' -f $Phase
    $result = Invoke-CapturedNative $Python @($probe, $Phase)
    Assert-Exit $result.ExitCode
    if ($result.Output -notcontains $expected) { throw 'Probe result missing' }
    Write-Output $expected
}

try {
    $step = 'locate Python executable'
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        throw 'Python prerequisite missing'
    }
    $step = 'locate Docker CLI (open Docker Desktop or supply -Docker)'
    if (-not $Docker) {
        $dockerCommand = Get-Command docker.exe -CommandType Application -ErrorAction SilentlyContinue
        if ($dockerCommand) { $Docker = $dockerCommand.Source }
    }
    if (-not $Docker) {
        $dockerCandidates = @(
            (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Programs\DockerDesktop\resources\bin\docker.exe'),
            (Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'Docker\Docker\resources\bin\docker.exe')
        )
        foreach ($candidate in $dockerCandidates) {
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $Docker = $candidate; break }
        }
    }
    if (-not $Docker -or -not (Test-Path -LiteralPath $Docker -PathType Leaf)) {
        throw 'Docker prerequisite missing'
    }
    $step = 'Docker engine availability (start Docker Desktop)'
    $dockerInfo = Invoke-CapturedNative $Docker @('info', '--format', '{{.OSType}}')
    Assert-Exit $dockerInfo.ExitCode
    $step = 'Docker Linux container mode'
    if ($dockerInfo.Output -notcontains 'linux') { throw 'Linux containers are required' }
    $step = 'postgres:16 image availability (run docker pull postgres:16)'
    $dockerImage = Invoke-CapturedNative $Docker @('image', 'inspect', 'postgres:16', '--format', '{{.Id}}')
    Assert-Exit $dockerImage.ExitCode
    Write-Output 'REHEARSAL prerequisites: PASS'
    if ($CheckPrerequisitesOnly) { return }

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
    $containerResult = Invoke-CapturedNative $Docker @(
        'run', '--detach', '--rm', '--pull', 'never', '--name', $containerName,
        '--env', 'POSTGRES_USER', '--env', 'POSTGRES_PASSWORD', '--env', 'POSTGRES_DB',
        '--publish', '127.0.0.1::5432', 'postgres:16'
    )
    $containerId = $containerResult.Output | Select-Object -First 1
    Assert-Exit $containerResult.ExitCode
    if ($containerId -notmatch '^[0-9a-f]{64}$') {
        throw 'Container creation returned an invalid identifier'
    }

    $portResult = Invoke-CapturedNative $Docker @('port', $containerId, '5432/tcp')
    Assert-Exit $portResult.ExitCode
    $portLines = $portResult.Output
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
        $readyResult = Invoke-CapturedNative $Docker @('exec', $containerId, 'pg_isready', '-U', $user, '-d', $database)
        if ($readyResult.ExitCode -eq 0) { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw 'Local database did not become ready' }

    Push-Location $backendDir
    try {
        $step = 'fresh database preflight'
        Invoke-Probe 'preflight'

        $step = 'apply baseline migrations locally'
        $migrationResult = Invoke-CapturedNative $Python @('-m', 'alembic', '-c', 'alembic.ini', 'upgrade', 'a81d7e4c902b')
        Assert-Exit $migrationResult.ExitCode
        Write-Output 'REHEARSAL baseline migration: PASS'

        $step = 'seed synthetic rows'
        Invoke-Probe 'seed'

        $step = 'apply WhatsApp revision locally'
        $migrationResult = Invoke-CapturedNative $Python @('-m', 'alembic', '-c', 'alembic.ini', 'upgrade', 'c82a6d91e5f0')
        Assert-Exit $migrationResult.ExitCode
        Invoke-Probe 'upgraded'

        $step = 'downgrade only WhatsApp revision locally'
        $migrationResult = Invoke-CapturedNative $Python @('-m', 'alembic', '-c', 'alembic.ini', 'downgrade', 'a81d7e4c902b')
        Assert-Exit $migrationResult.ExitCode
        Invoke-Probe 'downgraded'

        $step = 'reapply WhatsApp revision locally'
        $migrationResult = Invoke-CapturedNative $Python @('-m', 'alembic', '-c', 'alembic.ini', 'upgrade', 'c82a6d91e5f0')
        Assert-Exit $migrationResult.ExitCode
        Invoke-Probe 'reupgraded'
    }
    finally {
        Pop-Location
    }
}
catch {
    $failed = $true
    $exitDetail = if ($null -ne $failureExitCode) { '; exit code ' + $failureExitCode } else { '' }
    Write-Output ('REHEARSAL FAILED at {0}{1}; details withheld' -f $step, $exitDetail)
}
finally {
    if ($containerId -and $containerId -match '^[0-9a-f]{64}$') {
        try {
            $cleanupResult = Invoke-CapturedNative $Docker @('rm', '--force', $containerId)
            if ($cleanupResult.ExitCode -ne 0) { throw 'Cleanup failed' }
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

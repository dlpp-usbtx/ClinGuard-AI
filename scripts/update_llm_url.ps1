<#
.SYNOPSIS
    Validate and update LLM_BASE_URL in .env, then recreate the backend container.

.EXAMPLE
    .\scripts\update_llm_url.ps1 -Url "https://example-tunnel.trycloudflare.com/v1"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Url,

    [string]$EnvFile = "",

    [switch]$SkipRestart
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($EnvFile)) {
    $EnvFile = Join-Path $repoRoot ".env"
}

$cleaned = $Url.Trim()
if ([string]::IsNullOrWhiteSpace($cleaned)) {
    Write-Error "URL LLM khong duoc de trong."
    exit 1
}
if ($cleaned -match "\s") {
    Write-Error "URL LLM khong duoc chua khoang trang."
    exit 1
}

[System.Uri]$uri = $null
if (-not [System.Uri]::TryCreate($cleaned, [System.UriKind]::Absolute, [ref]$uri)) {
    Write-Error "URL LLM khong hop le: $cleaned"
    exit 1
}
if ($uri.Scheme -notin @("http", "https")) {
    Write-Error "URL LLM phai bat dau bang http:// hoac https://."
    exit 1
}
if ([string]::IsNullOrWhiteSpace($uri.Host)) {
    Write-Error "URL LLM thieu ten mien hoac dia chi may chu."
    exit 1
}
if (-not [string]::IsNullOrEmpty($uri.UserInfo)) {
    Write-Error "URL LLM khong duoc chua thong tin dang nhap."
    exit 1
}
if (-not [string]::IsNullOrEmpty($uri.Query) -or -not [string]::IsNullOrEmpty($uri.Fragment)) {
    Write-Error "URL LLM khong duoc chua query string (?) hoac fragment (#)."
    exit 1
}

$path = $uri.AbsolutePath.TrimEnd("/")
if ($path.ToLowerInvariant().EndsWith("/chat/completions")) {
    $path = $path.Substring(0, $path.Length - "/chat/completions".Length).TrimEnd("/")
}
elseif ($path.ToLowerInvariant().EndsWith("/models")) {
    $path = $path.Substring(0, $path.Length - "/models".Length).TrimEnd("/")
}
if (-not $path.ToLowerInvariant().EndsWith("/v1")) {
    $path = if ([string]::IsNullOrEmpty($path)) { "/v1" } else { "$path/v1" }
}

$authority = $uri.GetLeftPart([System.UriPartial]::Authority)
$normalizedUrl = "$authority$path"

if (-not (Test-Path -LiteralPath $EnvFile)) {
    Write-Error "Khong tim thay file .env tai '$EnvFile'. Hay sao chep tu .env.example truoc."
    exit 1
}

$lines = [System.IO.File]::ReadAllLines($EnvFile, [System.Text.Encoding]::UTF8)
$updated = $false
$hasAllowRemoteTrue = $false
$outputLines = New-Object System.Collections.Generic.List[string]

foreach ($line in $lines) {
    if ($line -match "^\s*ALLOW_REMOTE_LLM\s*=\s*(true|1|yes|on)\s*$") {
        $hasAllowRemoteTrue = $true
    }
    if (-not $updated -and $line -match "^\s*LLM_BASE_URL\s*=") {
        $outputLines.Add("LLM_BASE_URL=$normalizedUrl")
        $updated = $true
    }
    else {
        $outputLines.Add($line)
    }
}

if (-not $updated) {
    $outputLines.Add("LLM_BASE_URL=$normalizedUrl")
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($EnvFile, $outputLines, $utf8NoBom)
Write-Host "Da cap nhat LLM_BASE_URL=$normalizedUrl trong $EnvFile" -ForegroundColor Green

$runtimeOverride = Join-Path (Join-Path $repoRoot "work") "llm_runtime.json"
if (Test-Path -LiteralPath $runtimeOverride) {
    Remove-Item -LiteralPath $runtimeOverride -Force
    Write-Host "Da xoa override cu tai work\llm_runtime.json de dong bo voi .env." -ForegroundColor Yellow
}

if ($uri.Host -notin @("localhost", "127.0.0.1", "::1") -and -not $hasAllowRemoteTrue) {
    Write-Warning "Luu y: URL khong phai localhost nhung ALLOW_REMOTE_LLM chua bat 'true' trong .env."
}

if ($SkipRestart) {
    Write-Host "Bo qua buoc restart Docker (-SkipRestart)." -ForegroundColor Cyan
    exit 0
}

Write-Host "Dang khoi dong lai container backend..." -ForegroundColor Cyan
Push-Location $repoRoot
try {
    docker compose up -d --force-recreate backend
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Lenh docker compose that bai (exit code $LASTEXITCODE)."
        exit $LASTEXITCODE
    }
    Write-Host "Hoan tat! Backend da ap dung LLM_BASE_URL=$normalizedUrl" -ForegroundColor Green
}
finally {
    Pop-Location
}

param([string]$OutputDirectory = "backups")
$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $OutputDirectory)) { New-Item -ItemType Directory -Path $OutputDirectory | Out-Null }
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$databaseUrl = $env:DATABASE_URL
if (-not $databaseUrl) { $databaseUrl = "sqlite:///./promobot.db" }
if ($databaseUrl.StartsWith("sqlite:///")) {
    $dbPath = $databaseUrl.Substring("sqlite:///".Length)
    if (-not [System.IO.Path]::IsPathRooted($dbPath)) { $dbPath = Join-Path (Get-Location) $dbPath }
    if (-not (Test-Path -LiteralPath $dbPath)) { throw "SQLite database not found: $dbPath" }
    $destination = Join-Path $OutputDirectory "promobot-$stamp.db"
    Copy-Item -LiteralPath $dbPath -Destination $destination
} elseif ($databaseUrl.StartsWith("postgresql")) {
    $destination = Join-Path $OutputDirectory "promobot-$stamp.dump"
    & pg_dump --format=custom --file=$destination $databaseUrl
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }
} else { throw "DATABASE_URL must use sqlite or postgresql" }
Write-Output "Backup created: $destination"

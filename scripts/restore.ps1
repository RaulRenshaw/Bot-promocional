param([Parameter(Mandatory=$true)][string]$BackupFile)
$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $BackupFile)) { throw "Backup file not found: $BackupFile" }
$databaseUrl = $env:DATABASE_URL
if (-not $databaseUrl) { $databaseUrl = "sqlite:///./promobot.db" }
$answer = Read-Host "This replaces the configured database contents. Type RESTORE to continue"
if ($answer -cne "RESTORE") { throw "Restore cancelled" }
if ($databaseUrl.StartsWith("sqlite:///")) {
    if (-not $BackupFile.EndsWith(".db")) { throw "SQLite restore requires a .db backup" }
    $dbPath = $databaseUrl.Substring("sqlite:///".Length)
    if (-not [System.IO.Path]::IsPathRooted($dbPath)) { $dbPath = Join-Path (Get-Location) $dbPath }
    Copy-Item -LiteralPath $BackupFile -Destination $dbPath -Force
} elseif ($databaseUrl.StartsWith("postgresql")) {
    & pg_restore --clean --if-exists --no-owner --dbname=$databaseUrl $BackupFile
    if ($LASTEXITCODE -ne 0) { throw "pg_restore failed with exit code $LASTEXITCODE" }
} else { throw "DATABASE_URL must use sqlite or postgresql" }
Write-Output "Restore completed. Restart the API and worker."

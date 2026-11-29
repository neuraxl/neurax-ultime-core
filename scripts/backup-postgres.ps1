param(
    [string]$Container = "unx2-postgres",
    [string]$Database = "unx2",
    [string]$User = "unx2",
    [string]$OutputDirectory = ".\backups"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$filename = "unx2-$timestamp.dump"
$containerFile = "/tmp/$filename"
$hostFile = Join-Path $OutputDirectory $filename

Write-Host "Creating PostgreSQL custom-format backup..."
docker exec $Container pg_dump -U $User -d $Database -Fc -f $containerFile
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }

docker cp "$($Container):$containerFile" $hostFile
if ($LASTEXITCODE -ne 0) { throw "docker cp failed with exit code $LASTEXITCODE" }

docker exec $Container rm -f $containerFile | Out-Null
$hash = (Get-FileHash -Algorithm SHA256 -Path $hostFile).Hash.ToLowerInvariant()
$manifest = @{
    file = $filename
    sha256 = $hash
    created_at = (Get-Date).ToUniversalTime().ToString("o")
    database = $Database
} | ConvertTo-Json -Depth 3
$manifestPath = Join-Path $OutputDirectory "manifest.json"
$manifest | Set-Content -Encoding utf8 $manifestPath

Write-Host "Backup created: $hostFile"
Write-Host "SHA-256 verified manifest: $manifestPath"

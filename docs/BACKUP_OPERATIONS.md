# Backup operations

## Create a local PostgreSQL backup (Windows PowerShell)

Run from the repository root after the Docker stack is healthy:

```powershell
.\scripts\backup-postgres.ps1
```

Optional parameters:

```powershell
.\scripts\backup-postgres.ps1 -Container unx2-postgres -Database unx2 -User unx2
```

The script creates a PostgreSQL custom-format dump in `./backups` and writes `manifest.json` with the SHA-256 checksum. The API mounts this directory read-only and verifies the checksum through `GET /api/v1/sentinel/data-guard/status`.

Keep backup files outside Git. The checksum confirms file integrity, not restorability; periodically perform a real restore drill into a separate disposable database.

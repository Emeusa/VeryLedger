# Security Notes

This parser processes untrusted financial documents locally. Treat source
statements, review exports, parsed JSON, and generated PDFs as private data.
Raw PDF/XLSX bank statements under `test_statements/` are local-only fixtures
and must not be committed. Keep only `test_statements/.gitkeep` in version
control unless a fixture has been fully anonymized or synthetically generated.

## Dependency Audit

Use the pinned lock file for reproducible installs:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

Run a dependency advisory scan before releases:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip_audit --cache-dir .\.pip-audit-cache --disable-pip --no-deps -r requirements-lock.txt
```

`requirements-lock.txt` is the audited source of truth. Update it before
running a release audit, and do not rely on the loose runtime requirements file
for advisory checks.

## File Processing Controls

The parser enforces statement size, PDF page, OCR page, profile size, and review
correction size limits. PDF extraction runs in a worker process with a hard
timeout so a malformed or hostile PDF can be terminated. Do not remove these
limits if this tool is exposed to uploaded files or automated batch ingestion.

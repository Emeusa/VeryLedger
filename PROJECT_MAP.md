# Project Map

## Frontend

Path: `frontend/`

High-value files:

- `src/app/page.tsx`: public landing page
- `src/components/layout/PublicNavbar.tsx`: public navbar
- `src/app/(auth)/login/page.tsx`: login page
- `src/app/(auth)/register/page.tsx`: register page
- `src/app/(dashboard)/layout.tsx`: dashboard shell
- `src/components/layout/Sidebar.tsx`: dashboard sidebar
- `src/app/(dashboard)/upload/page.tsx`: upload page
- `src/components/upload/DropZone.tsx`: upload flow
- `src/lib/api/`: backend API clients
- `src/lib/supabase/`: Supabase clients
- `src/lib/types/`: API and report TypeScript types
- `public/brand-icons/`: local bank and platform logos

Avoid: `node_modules/`, `.next/`, `.npm-cache*/`, `logs/`, screenshots, and
test reports unless the task specifically needs them.

## Backend

Path: `backend/`

High-value files:

- `app/main.py`: FastAPI app, middleware, CORS, errors
- `app/config.py`: settings and environment validation
- `app/routers/statements.py`: upload, jobs, downloads, corrections
- `app/routers/health.py`: database and Redis health checks
- `app/services/auth_service.py`: Supabase token verification
- `app/services/storage_service.py`: R2/S3 storage
- `app/tasks/parse_tasks.py`: Celery parser workflow
- `tests/`: backend tests

Avoid: `venv/`, `.venv/`, `.pip-audit-cache/`, `uploads/`, `output/`, `tmp/`,
`temp/`, and `logs/`.

## Statement Parser

Path: `statement-parser/`

High-value files:

- `CONTEXT.md`: current project status, production rules, backend backlog
- `SECURITY.md`: parser security notes
- `tests/`: parser tests
- parser source files as needed for parser-specific tasks

Avoid: `.venv/`, `output/`, `test_statements/`, `__pycache__/`, and local logs
unless the task explicitly requires parser fixtures or generated outputs.

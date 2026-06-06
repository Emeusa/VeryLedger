# BStatAnalysis Agent Guide

Work with minimal context. Use `rg` first, then read only the files directly
related to the task.

Avoid reading dependency folders, build output, virtual environments, generated
reports, raw statements, logs, and caches unless the user explicitly asks:

- `frontend/node_modules/`, `frontend/.next/`, `frontend/.npm-cache*/`
- `backend/venv/`, `backend/.venv/`
- `statement-parser/.venv/`
- `backend/uploads/`, `backend/output/`, `statement-parser/output/`
- `statement-parser/test_statements/`
- `logs/`, `frontend/logs/`, `backend/logs/`, `statement-parser/logs/`

Important folders:

- `frontend/`: Next.js App Router app, TypeScript, Tailwind v4, shadcn/ui.
- `backend/`: FastAPI API, Supabase auth, R2/S3 storage, Redis, Celery.
- `statement-parser/`: Bank statement parser and report generation.

Frontend checks:

```powershell
cd frontend
npm.cmd run lint
npm.cmd run build
```

Backend checks:

```powershell
cd backend
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe -m compileall -q app celery_worker.py
```

Production reminders:

- Check `statement-parser/CONTEXT.md` before any push, deploy, production, or
  go-live work.
- Never commit `.env`, raw statements, generated reports, logs, or financial
  PII.

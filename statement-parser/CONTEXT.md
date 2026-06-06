FULL PARSER LAYER COMPLETE

platform_detector.py  COMPLETE AND VERIFIED
excel_extractor.py    COMPLETE AND VERIFIED
pdf_extractor.py      COMPLETE AND VERIFIED
narration_parser.py   COMPLETE AND VERIFIED
reconciler.py         COMPLETE AND VERIFIED
schema.py             COMPLETE AND VERIFIED
classifier.py         COMPLETE AND VERIFIED
report_generator.py   COMPLETE AND VERIFIED
parser.py             FULLY WIRED - END TO END PIPELINE COMPLETE


classifier.py  COMPLETE AND VERIFIED
Purpose: Maps transaction_type from narration_parser to formal
         accounting categories with P&L inclusion rules.

Depends on: narration_parser.py
Used by:    parser.py, report_generator.py

Classifier Verification:
- CATEGORIES defined and validated
- Full TYPE_TO_CATEGORY mapping
- All 7 classification rules working
- Self transfer exclusion: confirmed
- POS exclusion: confirmed
- Betting isolation: confirmed
- Community collection override: confirmed
- Large transfer review flag: confirmed (threshold NGN 20,000)
- Verified against 576 OPay transactions

Key classifier rules:
- Self transfers never enter P&L
- POS withdrawals are cash movements, not expenses
- Betting is isolated and shown as net position
- Loans are liabilities, not income
- Community collections are liabilities, not income
- Unclassified transfers above NGN 20,000 require user confirmation
- Unresolved items are surfaced for review


report_generator.py  COMPLETE AND VERIFIED
Purpose: Takes classifier output and produces three formats:
         1. Cash flow statement (structured dict)
         2. Dashboard summary JSON
         3. PDF report (downloadable)

Depends on: classifier.py, reconciler.py, schema.py
Input:      List of classified transactions + metadata + reconciliation report
Output:     cash_flow_statement dict, dashboard_summary dict, PDF file

Verified functions:
- build_cash_flow_statement: working
- build_dashboard_summary: working
- build_pdf_report: working
- All three statements produce PDF reports
- Cash flow totals verified against classified transactions
- Gambling net position correctly isolated
- Unresolved transactions surfaced, not hidden
- Disclaimer on every PDF page

Key accounting rules enforced:
- Cash basis only - stated on every output
- Betting shown as NET position only in main report
- POS withdrawals shown separately - not as expenses
- Self transfers excluded from P&L outputs
- Unresolved items shown explicitly - never silently dropped
- Period stated on every output
- "This is not a complete financial statement" included on every PDF page

Library dependency:
- reportlab


parser.py  FULLY WIRED - END TO END PIPELINE COMPLETE
Purpose: Runs the complete statement parsing, classification, reconciliation,
         report generation, JSON output, and PDF output pipeline.

Stable Public API:
- parse_statement(filepath, save_output=True) -> dict

Current Production Pipeline:
1. platform_detector.py detects file type and platform
2. excel_extractor.py or pdf_extractor.py extracts raw metadata and transactions
3. schema.py normalizes metadata and transactions
4. narration_parser.py assigns transaction_type and narration fields
5. reconciler.py validates balances, totals, reversals, and statement quality
6. classifier.py assigns formal accounting categories and P&L treatment
7. report_generator.py builds cash flow statement
8. report_generator.py builds dashboard summary
9. report_generator.py builds PDF report
10. parser.py saves parsed JSON output when save_output=True

Parser output includes:
- parser_version
- parsed_at
- source_file
- metadata
- transactions with classification fields
- reconciliation
- cash_flow_statement
- dashboard_summary
- pdf_report_path
- summary

Classifier Output Contract:
- accounting_category
- category_display
- category_group
- category_subgroup
- in_pnl
- pnl_side
- classification_note
- requires_user_review


Verified Regression Fixtures:
- OPay Excel: 576 transactions | PASS | 100.0% classified | PDF generated
- Access PDF: 259 transactions | PASS | 99.2% classified | PDF generated
- PalmPay PDF: 125 transactions | PASS_WITH_WARNINGS | 100.0% classified | PDF generated

Generated PDF reports verified:
- output/7026995207_2026-01-01_2026-05-19_report.pdf
- output/0823154036_2025-01-01_2025-12-30_report.pdf
- output/09024403225_2025-05-01_2025-12-31_report.pdf

Additional Accounting Invariant:
- Cash movement, internal transfer, and liability movement must not be counted as income/expense P&L.


STARTING: FastAPI Backend
Purpose: Expose the complete parser pipeline as a secure REST API.

Architecture decisions:
- FastAPI (async, fast, auto-documentation)
- PostgreSQL (user data, job tracking, classifications)
- Redis (job queue, rate limiting, caching)
- Celery (async task processing - statements can be large)
- Supabase Auth (authentication - saves weeks of work)
- AWS S3 / Cloudflare R2 (file storage - never store on server)
- Paystack (payments)

Security requirements:
- Never store raw statement files permanently
- Delete files from storage after processing
- All endpoints require authentication except /health and /auth
- Rate limiting on all upload endpoints
- File type validation (magic bytes not just extension)
- Maximum file size: 10MB
- No PII in logs
- Environment variables for all secrets
- HTTPS only in production

Performance requirements:
- Statement parsing runs as background job (not blocking HTTP)
- User gets job ID immediately, polls for result
- Cache completed reports for 24 hours
- Database connection pooling

Coding standards:
- Type hints on every function
- Pydantic models for all request/response shapes
- Dependency injection for DB, auth, storage
- Structured logging (JSON format)
- Comprehensive error handling
- Never expose internal errors to client


backend/  COMPLETE AND VERIFIED
- app/config.py                 Settings with env validation
- app/models/                   StatementJob, UserProfile, UserCorrection
- app/utils/file_validator.py   Magic byte validation, size limits
- app/services/storage_service.py  R2/S3 with encryption, presigned URLs
- app/tasks/parse_tasks.py      Celery async processing with cleanup
- app/routers/statements.py     Upload, status, download, corrections
- app/routers/health.py         Database + Redis health checks
- app/main.py                   Security headers, CORS, error handling,
                                rate limiting

Backend security verified:
- Magic byte file validation
- Auth on all statement endpoints
- Security headers on all responses
- Raw statement files deleted after processing
- Presigned URLs; storage keys are never exposed to clients
- No PII in logs
- Global error handler prevents internal errors from being exposed


BACKEND PRODUCTION BACKLOG
This backlog is mandatory before any real user onboarding, production deploy,
or public push intended for production readiness.

Current backend status:
- End-to-end upload flow works with Supabase Auth, Cloudflare R2, Redis,
  Celery, and PostgreSQL.
- Uploaded raw statement files are deleted after processing.
- JSON and PDF reports are uploaded and exposed through presigned URLs.
- Backend tests, pip check, and pip-audit pass.
- Plan-limit enforcement is disabled for development only; successful uploads
  still increment usage counters for later billing/onboarding.

Required before production:
- Remove parser and Celery PII logs, especially account name, account number,
  balances, and statement period.
- Replace startup Base.metadata.create_all with Alembic migrations.
- Add Pydantic request/response schemas for stable frontend/API contracts.
- Use managed PostgreSQL and managed Redis in deployed environments.
- Create production process or container setup for the API and Celery worker.
- Re-enable plan/payment rules when onboarding users.
- Configure production CORS, Sentry, secrets, HTTPS, and API docs policy.
- Run full parser regression tests, backend tests, pip check, and pip-audit.

Frontend development can proceed now, but the backend is not production-ready
until this backlog is completed.


STARTING: Frontend - Next.js
Purpose: User-facing web application

Pages needed:
- /                    Landing page
- /login               Sign in
- /register            Sign up
- /dashboard           Main user dashboard
- /upload              Statement upload
- /reports/[jobId]     Report viewer
- /reports/[jobId]/transactions  Transaction list
- /pricing             Plans and pricing
- /settings            User profile and preferences

Tech stack:
- Framework:     Next.js App Router
- Language:      TypeScript
- Styling:       Tailwind CSS
- UI Components: shadcn/ui
- Auth:          Supabase Auth client side
- State:         Zustand
- Data fetching: TanStack Query / React Query
- Charts:        Recharts
- Forms:         React Hook Form + Zod
- Animations:    Framer Motion
- Icons:         Lucide React
- PDF viewer:    react-pdf

Backend API:
- https://api.yourdomain.com


PRODUCTION PUSH RULES
These rules are mandatory for any future "push", "deploy", "production",
or "go live" request, even if they are not restated.

Deployment rules:
- Production must not rely on manual local service startup.
- Use managed PostgreSQL for deployed environments: Supabase Postgres,
  AWS RDS, Neon, or equivalent.
- Use managed Redis for deployed environments: Upstash, ElastiCache,
  Redis Cloud, or equivalent.
- Do not run uvicorn with --reload in production.
- Production deployment should use a real process manager or container
  platform, not an interactive terminal.

Database and migration rules:
- Do not run Base.metadata.create_all as the production migration strategy.
- Use Alembic migrations before production push/deploy.
- Run migrations separately from app startup.
- App startup may fail fast if required infrastructure is unavailable, but
  readiness/health checks must clearly report DB and Redis status.

Security and privacy rules:
- Raw statement files must never be stored permanently.
- Uploaded statement files must be deleted after processing.
- Secrets must come only from environment variables or managed secret storage.
- No .env, raw statements, generated reports, or financial PII should be
  committed.

Checks before push/deploy:
- .gitignore protects .env, raw statements, outputs, venvs, caches, and
  local logs.
- Backend starts against a real PostgreSQL URL.
- Redis is configured and /health reports DB and Redis correctly.
- Alembic migration path exists and replaces startup table creation for
  production.
- API docs are disabled in production unless explicitly enabled.
- CORS origins are locked to real frontend domains.
- Sentry DSN is valid or disabled; placeholder values must not break startup.
- Upload endpoint has auth, file validation, size limits, duplicate detection,
  rate limiting, and background processing.
- Parser worker has required parser dependencies and can access storage, DB,
  and Redis.
- Before push/deploy, run dependency audit, tests, parser regression checks,
  and backend import/startup checks.

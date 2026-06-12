# VeryLedger Deployment Guide

This guide deploys VeryLedger with:

- Frontend: Vercel, serving the Next.js app in `frontend/`.
- Backend API: Railway web service, serving FastAPI from `backend/`.
- Worker: Railway worker service, running Celery from `backend/`.
- Database: managed PostgreSQL.
- Redis: managed Redis.
- Auth: Supabase Auth.
- Storage: Cloudflare R2 through the S3-compatible API.
- Payments: Paystack.
- Bot protection: Cloudflare Turnstile.
- Monitoring/email: Sentry and Resend.

Keep the Railway services rooted at the repository root. Do not set Railway root
directory to `backend/`, because the backend imports the sibling
`statement-parser/` folder at runtime.

Useful official docs:

- Railway monorepo services: https://docs.railway.com/deployments/monorepo
- Railway start commands: https://docs.railway.com/deployments/start-command
- Vercel environment variables: https://vercel.com/docs/environment-variables
- Supabase API keys: https://supabase.com/docs/guides/getting-started/api-keys
- Supabase redirect URLs: https://supabase.com/docs/guides/auth/redirect-urls
- Cloudflare R2 API tokens: https://developers.cloudflare.com/r2/api/tokens/
- Upstash Redis REST API: https://upstash.com/docs/redis/features/restapi
- Paystack subscriptions: https://paystack.com/docs/payments/subscriptions/
- Paystack webhooks: https://paystack.com/docs/payments/webhooks/

## 1. Prepare The GitHub Repository

1. Push `main` to GitHub.
2. Confirm the repository does not contain secrets:
   - no `.env`
   - no `.env.local`
   - no `logs/`
   - no generated reports
   - no raw statements
   - no virtual environments
   - no `node_modules`
3. In GitHub, open the repository settings and confirm branch protection if you
   want required reviews before production deploys.

## 2. Create Production Domains

Choose final URLs before configuring auth, CORS, and payment callbacks:

- Frontend: `https://app.yourdomain.com`
- Backend API: `https://api.yourdomain.com`

You can start with the generated Vercel and Railway URLs, then replace them with
custom domains later. When you change domains, update every environment variable
and provider dashboard setting listed below.

## 3. Supabase Setup

Supabase provides Auth and can also provide managed Postgres.

1. Go to https://supabase.com/dashboard.
2. Create a new project.
3. Save the database password in a password manager.
4. Get API values:
   - Open your project.
   - Go to **Project Settings > API Keys**.
   - Copy the **Project URL**.
   - Copy the public client key:
     - For newer Supabase projects, use the **Publishable key**.
     - For legacy projects, use the **anon public** key.
   - Copy the server key:
     - For newer Supabase projects, use the **Secret key**.
     - For legacy projects, use the **service_role** key.
5. Map these to env vars:
   - `SUPABASE_URL`: Project URL
   - `SUPABASE_ANON_KEY`: publishable or anon key
   - `SUPABASE_SERVICE_KEY`: secret or service_role key
   - `NEXT_PUBLIC_SUPABASE_URL`: Project URL
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`: publishable or anon key
6. Configure auth URLs:
   - Go to **Authentication > URL Configuration**.
   - Set **Site URL** to `https://app.yourdomain.com`.
   - Add redirect URLs:
     - `https://app.yourdomain.com/**`
     - your Vercel preview pattern if you use preview deploys
     - `http://localhost:3000/**` for local development
7. If using email confirmation or password reset, update Supabase email
   templates so links point to the frontend domain.

### Google OAuth Provider

Google sign-in is handled by Supabase. Do not add the Google client secret to
Vercel, Railway, or this repository.

1. In Supabase, open **Authentication > Providers > Google**.
2. Copy the callback URL shown by Supabase. It normally looks like:
   `https://<supabase-project-ref>.supabase.co/auth/v1/callback`.
3. Go to https://console.cloud.google.com.
4. Select or create the Google Cloud project for VeryLedger.
5. Configure consent:
   - Open **APIs & Services > OAuth consent screen**.
   - Choose the correct user type for your launch.
   - Add app name, support email, developer contact email, logo, and domain.
   - Add the scopes requested by Supabase for basic profile/email login.
   - Keep the app in testing until you are ready to publish externally.
6. Create credentials:
   - Open **APIs & Services > Credentials**.
   - Click **Create credentials > OAuth client ID**.
   - Application type: **Web application**.
   - Authorized JavaScript origins:
     - `https://app.yourdomain.com`
     - your Vercel preview origin if you allow preview OAuth
     - `http://localhost:3000`
   - Authorized redirect URI:
     - paste the Supabase callback URL from step 2.
7. Copy the Google client ID and client secret.
8. Return to Supabase **Authentication > Providers > Google**.
9. Enable Google and paste the client ID/client secret.
10. Save the provider.
11. Confirm Supabase redirect URLs still include:
    - `https://app.yourdomain.com/**`
    - `http://localhost:3000/**`
    - Vercel preview URLs if preview OAuth is supported.
12. Test:
    - Open `/login`.
    - Click **Continue with Google**.
    - Complete Google auth.
    - Confirm the app redirects to `/dashboard`.

## 4. PostgreSQL Setup

You can use Supabase Postgres, Railway Postgres, Neon, RDS, or another managed
PostgreSQL provider.

Required backend env:

```env
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:PORT/DATABASE
DATABASE_POOL_SIZE=10
DATABASE_MAX_OVERFLOW=20
```

Provider-specific notes:

1. Supabase Postgres:
   - Open **Project Settings > Database**.
   - Copy the connection string.
   - Replace `[YOUR-PASSWORD]`.
   - Convert the driver prefix to `postgresql+asyncpg://`.
2. Railway Postgres:
   - Add a PostgreSQL service.
   - Open the service variables.
   - Use the public or private connection URL as appropriate.
   - Convert the driver prefix to `postgresql+asyncpg://`.
3. Run migrations before opening the app to users:
   - From a local trusted environment or Railway one-off command:
     `cd backend && alembic upgrade head`
   - Do not rely on automatic table creation as the production migration
     strategy.

## 5. Redis Setup

The backend uses Redis for Celery broker/result backend, caching, and rate
limits. Use Railway Redis, Upstash Redis, Redis Cloud, or another managed Redis.

Backend env:

```env
REDIS_URL=redis://USER:PASSWORD@HOST:PORT/0
RATE_LIMIT_STORAGE_URL=redis://USER:PASSWORD@HOST:PORT/3
CELERY_BROKER_URL=redis://USER:PASSWORD@HOST:PORT/1
CELERY_RESULT_BACKEND=redis://USER:PASSWORD@HOST:PORT/2
```

Frontend server auth rate limiting can use Upstash REST:

```env
UPSTASH_REDIS_REST_URL=https://your-database.upstash.io
UPSTASH_REDIS_REST_TOKEN=your-upstash-token
```

Where to find Upstash values:

1. Go to https://console.upstash.com.
2. Open your Redis database.
3. In the REST API section, copy the HTTPS endpoint.
4. Copy the standard token for server-side use.
5. Do not expose the standard token in browser code.

## 6. Cloudflare R2 Storage

R2 stores raw uploads temporarily and generated JSON/PDF reports.

1. Go to https://dash.cloudflare.com.
2. Open **R2 Object Storage**.
3. Create a bucket, for example `veryledger-statements`.
4. Create S3-compatible credentials:
   - In R2, open **Manage API Tokens**.
   - Create an account or user API token.
   - Scope it to the VeryLedger bucket when possible.
   - Grant Object Read and Write permissions.
   - Copy both values immediately:
     - Access Key ID
     - Secret Access Key
5. Get your account ID:
   - Open the Cloudflare dashboard.
   - Copy the account ID from the right sidebar or URL/account details.
6. Backend env:

```env
STORAGE_PROVIDER=r2
STORAGE_BUCKET_NAME=veryledger-statements
STORAGE_ACCESS_KEY=your-r2-access-key-id
STORAGE_SECRET_KEY=your-r2-secret-access-key
STORAGE_ENDPOINT_URL=https://your-account-id.r2.cloudflarestorage.com
STORAGE_REGION=auto
STATEMENT_FILE_TTL_HOURS=24
```

7. Configure bucket lifecycle rules if available:
   - Expire temporary raw upload objects after the retention window.
   - Keep generated reports according to your retention policy.

## 7. Paystack Setup

Paystack powers Business and Practice subscriptions.

1. Go to https://dashboard.paystack.com.
2. Use test mode first.
3. Get keys:
   - Open **Settings > API Keys & Webhooks**.
   - Copy Secret Key to `PAYSTACK_SECRET_KEY`.
   - Copy Public Key to `PAYSTACK_PUBLIC_KEY` and
     `NEXT_PUBLIC_PAYSTACK_PUBLIC_KEY`.
4. Create subscription plans:
   - Go to **Subscriptions > Plans > Create Plan**.
   - Create **Business Plan**:
     - Amount: `800000` kobo
     - Interval: monthly
     - Currency: NGN
   - Create **Practice Plan**:
     - Amount: `2000000` kobo
     - Interval: monthly
     - Currency: NGN
   - Copy each plan code.
5. Backend env:

```env
PAYSTACK_SECRET_KEY=sk_test_or_live_xxxxx
PAYSTACK_PUBLIC_KEY=pk_test_or_live_xxxxx
PAYSTACK_BUSINESS_PLAN_CODE=PLN_xxxxx
PAYSTACK_PRACTICE_PLAN_CODE=PLN_xxxxx
PAYSTACK_WEBHOOK_SECRET=use-the-same-secret-key-unless-you-add-dedicated-secret-support
FRONTEND_URL=https://app.yourdomain.com
```

6. Configure webhooks:
   - Go to **Settings > API Keys & Webhooks**.
   - Add webhook URL:
     `https://api.yourdomain.com/api/v1/subscriptions/webhook`
   - Enable events used by the app:
     - `subscription.create`
     - `invoice.payment_failed`
     - `invoice.update`
     - `subscription.disable`
   - Paystack signs webhooks with `x-paystack-signature`; the backend verifies
     it before processing.
7. Before switching live:
   - Replace test keys with live keys.
   - Confirm live plan codes.
   - Run one real low-risk payment flow.

## 8. Cloudflare Turnstile Setup

Turnstile protects login/register forms.

1. Go to https://dash.cloudflare.com.
2. Open **Turnstile**.
3. Create a widget.
4. Add hostnames:
   - `app.yourdomain.com`
   - `localhost` for local development if needed
5. Copy:
   - Site key to `NEXT_PUBLIC_TURNSTILE_SITE_KEY`
   - Secret key to `TURNSTILE_SECRET_KEY`
6. Add `TURNSTILE_SECRET_KEY` to both:
   - Vercel, because Next route handlers validate Turnstile.
   - Railway backend, if backend Turnstile checks are used.

## 9. Sentry And Resend

Sentry:

1. Go to https://sentry.io.
2. Create projects for frontend and backend if desired.
3. Copy the DSN.
4. Backend env:

```env
SENTRY_DSN=https://your-sentry-dsn
```

Resend:

1. Go to https://resend.com.
2. Verify your sending domain.
3. Create an API key.
4. Backend env:

```env
RESEND_API_KEY=re_xxxxx
FROM_EMAIL=noreply@yourdomain.com
```

## 10. Railway Backend Deployment

Create two Railway services from the same GitHub repo.

### Web Service

1. Go to https://railway.app.
2. Create a new project.
3. Choose **Deploy from GitHub repo**.
4. Select the VeryLedger repo.
5. Do not set root directory to `backend/`.
6. Set the service name to `veryledger-api`.
7. In service settings:
   - Build command:
     `pip install -r backend/requirements.txt`
   - Start command:
     `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
8. Add variables:

```env
APP_NAME=VeryLedger
APP_ENV=production
DEBUG=false
SECRET_KEY=replace-with-random-32-plus-character-secret
ALLOWED_ORIGINS=https://app.yourdomain.com
DATABASE_URL=postgresql+asyncpg://...
DATABASE_POOL_SIZE=10
DATABASE_MAX_OVERFLOW=20
REDIS_URL=redis://...
RATE_LIMIT_STORAGE_URL=redis://...
CELERY_BROKER_URL=redis://...
CELERY_RESULT_BACKEND=redis://...
STORAGE_PROVIDER=r2
STORAGE_BUCKET_NAME=veryledger-statements
STORAGE_ACCESS_KEY=...
STORAGE_SECRET_KEY=...
STORAGE_ENDPOINT_URL=https://your-account-id.r2.cloudflarestorage.com
STORAGE_REGION=auto
SUPABASE_URL=...
SUPABASE_ANON_KEY=...
SUPABASE_SERVICE_KEY=...
PAYSTACK_SECRET_KEY=...
PAYSTACK_PUBLIC_KEY=...
PAYSTACK_BUSINESS_PLAN_CODE=...
PAYSTACK_PRACTICE_PLAN_CODE=...
PAYSTACK_WEBHOOK_SECRET=...
FRONTEND_URL=https://app.yourdomain.com
MAX_FILE_SIZE_MB=10
ALLOWED_FILE_TYPES=application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
STATEMENT_FILE_TTL_HOURS=24
SENTRY_DSN=
SECURITY_LOG_SALT=replace-with-random-secret
TURNSTILE_SECRET_KEY=...
RESEND_API_KEY=...
FROM_EMAIL=noreply@yourdomain.com
```

9. Add a custom domain:
   - Railway service settings > Networking > Custom Domain.
   - Add `api.yourdomain.com`.
   - Create the DNS record Railway provides.
10. Health check:
    - Open `https://api.yourdomain.com/health`.
    - Expected response includes database and Redis as `ok`.

### Worker Service

1. In the same Railway project, create another service from the same GitHub repo.
2. Name it `veryledger-worker`.
3. Do not set root directory to `backend/`.
4. Build command:
   `pip install -r backend/requirements.txt`
5. Start command:
   `cd backend && celery -A app.tasks.parse_tasks.celery_app worker --loglevel=info --concurrency=2`
6. Copy the same backend variables used by the web service, especially:
   - `DATABASE_URL`
   - `REDIS_URL`
   - `CELERY_BROKER_URL`
   - `CELERY_RESULT_BACKEND`
   - storage variables
   - Supabase variables
7. Confirm the worker logs show it connected to Redis and registered
   `parse_statement`.

## 11. Vercel Frontend Deployment

1. Go to https://vercel.com.
2. Create a new project from the GitHub repo.
3. Set **Root Directory** to `frontend`.
4. Framework preset: Next.js.
5. Build command: `npm run build`.
6. Output directory: use Vercel default for Next.js.
7. Add production environment variables:

```env
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-publishable-or-anon-key
NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1
NEXT_PUBLIC_SITE_URL=https://app.yourdomain.com
NEXT_PUBLIC_APP_NAME=VeryLedger
NEXT_PUBLIC_APP_URL=https://app.yourdomain.com
NEXT_PUBLIC_PAYSTACK_PUBLIC_KEY=pk_live_or_test_xxxxx
NEXT_PUBLIC_TURNSTILE_SITE_KEY=your-turnstile-site-key
TURNSTILE_SECRET_KEY=your-turnstile-secret-key
UPSTASH_REDIS_REST_URL=https://your-upstash-database.upstash.io
UPSTASH_REDIS_REST_TOKEN=your-upstash-standard-token
```

8. Deploy.
9. Add custom domain:
   - Vercel Project > Settings > Domains.
   - Add `app.yourdomain.com`.
   - Create the DNS record Vercel provides.
10. After Vercel gives the production URL, update:
    - Railway `ALLOWED_ORIGINS`
    - Railway `FRONTEND_URL`
    - Supabase Site URL and redirect URLs
    - Paystack callback expectations if needed

## 12. Production Smoke Test

Run these checks after deployment:

1. API health:

```powershell
curl.exe https://api.yourdomain.com/health
```

Expected:

```json
{"status":"healthy","checks":{"database":"ok","redis":"ok"},"version":"1.0.0"}
```

2. Frontend:
   - Open `https://app.yourdomain.com`.
   - Confirm the VeryLedger landing page loads.
   - Open `/login`.
   - Register or log in with a test account.
3. Authenticated dashboard:
   - Confirm `/dashboard` loads.
   - Confirm no redirect loop.
4. Upload:
   - Upload one valid PDF or XLSX bank statement.
   - Confirm the upload creates a job.
   - Confirm the worker processes it.
   - Confirm the report opens.
   - Confirm raw upload cleanup still happens.
5. Non-statement upload:
   - Upload a readable PDF/XLSX that is not a bank statement.
   - Confirm the app shows the safe non-statement message.
6. Subscription:
   - In test mode, initiate Business and Practice.
   - Confirm Paystack returns a checkout URL.
   - Confirm webhook endpoint rejects invalid signatures.
7. Export:
   - Open a completed report.
   - Download PDF and one non-PDF export available on the user plan.
8. Logs:
   - Confirm no raw account numbers, raw statements, storage keys, tokens, or
     passwords appear in Railway or Vercel logs.

## 13. Rollback

Frontend rollback:

1. In Vercel, open the project.
2. Go to Deployments.
3. Choose the previous healthy deployment.
4. Click **Promote to Production**.

Backend rollback:

1. In Railway, open the API service.
2. Open Deployments.
3. Select the previous healthy deployment.
4. Redeploy or rollback depending on Railway UI options.
5. Repeat for the worker service.

Database rollback:

1. Prefer forward-only migrations.
2. If rollback is unavoidable, restore from a managed database backup.
3. Never run destructive SQL without a verified backup.

## 14. Required Production Values Checklist

Frontend:

- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `NEXT_PUBLIC_API_URL`
- `NEXT_PUBLIC_SITE_URL`
- `NEXT_PUBLIC_APP_NAME`
- `NEXT_PUBLIC_APP_URL`
- `NEXT_PUBLIC_PAYSTACK_PUBLIC_KEY`
- `NEXT_PUBLIC_TURNSTILE_SITE_KEY`
- `TURNSTILE_SECRET_KEY`
- `UPSTASH_REDIS_REST_URL`
- `UPSTASH_REDIS_REST_TOKEN`

Backend:

- `APP_ENV=production`
- `DEBUG=false`
- `SECRET_KEY`
- `ALLOWED_ORIGINS`
- `DATABASE_URL`
- `REDIS_URL`
- `RATE_LIMIT_STORAGE_URL`
- `CELERY_BROKER_URL`
- `CELERY_RESULT_BACKEND`
- `STORAGE_BUCKET_NAME`
- `STORAGE_ACCESS_KEY`
- `STORAGE_SECRET_KEY`
- `STORAGE_ENDPOINT_URL`
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_KEY`
- `PAYSTACK_SECRET_KEY`
- `PAYSTACK_PUBLIC_KEY`
- `PAYSTACK_BUSINESS_PLAN_CODE`
- `PAYSTACK_PRACTICE_PLAN_CODE`
- `PAYSTACK_WEBHOOK_SECRET`
- `FRONTEND_URL`
- `SECURITY_LOG_SALT`
- `TURNSTILE_SECRET_KEY`
- `SENTRY_DSN`
- `RESEND_API_KEY`
- `FROM_EMAIL`

Final production rule: if any value is still a placeholder, do not open the app
to real users.

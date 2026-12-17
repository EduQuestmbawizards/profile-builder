# AI Profile Builder (Phase 1)

Personalised college-profile report and roadmap builder for students and counsellors.

## 1. Database Migration (Run Yourself in Supabase SQL Editor)

> **Important:** This project shares a Supabase database with another application. All objects created by this app use the `pb_` prefix. Do **not** run `supabase db push` or `supabase db reset`.

1. Open your Supabase project -> **SQL Editor**.
2. Confirm `pgvector` is enabled (if `vector` extension is not enabled yet, enable it first or ask before running).
3. Run each migration **once, in order**, in the SQL Editor:
   - First: [`db/pb_migrations/001_pb_initial_schema.sql`](db/pb_migrations/001_pb_initial_schema.sql)
   - Second: [`db/pb_migrations/002_pb_admin.sql`](db/pb_migrations/002_pb_admin.sql)
   - Both run inside a single `BEGIN; ... COMMIT;` transaction and fail cleanly on any name clash. Never edit or re-run an applied migration.
   - Separate rollback scripts are provided at [`db/pb_migrations/001_pb_initial_schema_rollback.sql`](db/pb_migrations/001_pb_initial_schema_rollback.sql) and [`db/pb_migrations/002_pb_admin_rollback.sql`](db/pb_migrations/002_pb_admin_rollback.sql) if you ever need to revert them.

## 2. Creating the First Admin & Approving Counsellors

Counsellors sign up with `counsellor_status = 'pending'`, and `/api/auth/bootstrap` rejects `role = 'admin'`. Run the following SQL in the Supabase SQL Editor to promote your first admin and approve counsellors:

### Make the first admin
1. Sign up normally in the app (or create the user in Supabase Auth and log in once so their `pb_users` row exists).
2. Run in the SQL Editor:
```sql
UPDATE pb_users
SET role = 'admin',
    counsellor_status = NULL,
    updated_at = now()
WHERE email = 'admin@example.com';
```

### Approve (or reject) a pending counsellor
```sql
-- Approve a counsellor
UPDATE pb_users
SET counsellor_status = 'approved',
    updated_at = now()
WHERE email = 'counsellor@example.com'
  AND role = 'counsellor';

-- Reject a counsellor
UPDATE pb_users
SET counsellor_status = 'rejected',
    updated_at = now()
WHERE email = 'counsellor@example.com'
  AND role = 'counsellor';
```

## 3. Environment Setup

Copy [`.env.example`](.env.example):
- To `backend/.env` (fill `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `APP_ENV=development`).
- To `frontend/.env.local` (fill `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_API_URL=http://localhost:8000`).

## 4. Run Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Health check: `http://localhost:8000/api/health`

## 5. Run Frontend (Next.js)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## 6. Run Tests (Real Local Postgres RLS & API Tests)

Tests run against a **real local Postgres database** (never the remote Supabase project).

```powershell
cd backend
$env:TEST_DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:54329/pb_test"
.\.venv\Scripts\pytest.exe -v
```

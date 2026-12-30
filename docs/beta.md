# Entivra beta

## License and feature access

Choose an application, open Entitlements, and create a feature. Give it a
stable code such as `pdf_export`. You can change the name and description
later. Deleting a feature removes all of its license assignments.

In Licenses, choose Generate license. Enter a future time in your local
time zone or leave the field empty. Save the key in a secure location
before closing the dialog. Entivra retains only the key hash.

![License management on desktop](licenses.webp)

Use Features on a license to assign or remove access. Changes are saved
immediately. A suspended or expired license grants no access. Restoration
does not extend an expiration date. Revocation is permanent.

Use POST /licenses/verify with application_id and license_key to verify a
license. For POST /entitlements/verify include entitlement_code as well.
Read the valid or authorized boolean even when the response is HTTP 200.
Keep keys out of URLs, logs and screenshots.

![Mobile license management](licenses-mobile.webp)

## Update a Windows checkout

In VS Code save all editor buffers first. Run these commands in the project
root on main. Confirm that origin points to GodspowerG/Entivra. The first
fetch makes the new helper available before it exists in the local checkout.

```powershell
git remote get-url origin
git status --short --branch
git fetch origin main
git show FETCH_HEAD:scripts/sync_local.py
```

After reviewing the helper, run the following in PowerShell.

```powershell
git show FETCH_HEAD:scripts/sync_local.py | python -
```

The helper stops for a different origin, a different branch, local edits,
untracked files or divergent history. For a fast-forward it creates a
local backup branch at the old commit. It does not back up your database,
ignored files, unsaved buffers or secrets. Keep a separate database backup.
If the helper stops, review the reported condition before continuing.

Activate your Python 3.12 virtual environment. Keep the existing .env private.
Review [token settings](access-tokens.md) and [rate limits](rate-limits.md).
Set DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, MIGRATION_DB_USER,
MIGRATION_DB_PASSWORD, JWT_SECRET_KEY, JWT_ALGORITHM and
JWT_ACCESS_TOKEN_EXPIRE_MINUTES. The default migration target is DB_NAME.

```powershell
python -m pip install -r requirements.txt
python -m alembic current
python -m alembic heads
```

The expected revision is e82070b59662. The frontend adds no migrations.
For a new empty database run `python -m alembic upgrade head`. If an existing
database has tables without a revision, review its schema before migrating.
Start with `python -m uvicorn backend.main:app --port 8001` and open
[Entivra](http://localhost:8001/). Sign in again after updating.

## Run the full checks

Use a separate test environment with Python 3.12 and PostgreSQL binaries on
PATH. The runner creates a temporary database and random test credentials.

```sh
python -m pip install -r requirements.txt httpx==0.29.0 playwright==1.66.1
python -m playwright install chromium
python scripts/test_postgres.py --browser
```

This checks migrations, schema drift, the API suite, concurrent database
writes and Chromium behavior. See [test setup](phase-9-testing.md).

## Render beta deployment

Use the repository's render.yaml Blueprint on main with a fresh database.
Review the resource plan before creating services. It selects one free web
instance and a free PostgreSQL database. Render's [free tier](https://render.com/docs/free)
expires the database after 30 days and does not include backups. Use test
data only. Export data before expiry or arrange persistent hosting first.

The service is public once deployed. Registration is open. The setup runs
migrations before starting one API worker. It uses the default database
role for both migrations and runtime in the disposable beta. Keep automatic
deploys off until changes have passed the suite. After deployment check
/status, register a test account, generate a temporary license and verify
assignment, suspension, restoration and revocation before inviting testers.

Before production, use durable storage and backups, separate database roles,
verify proxy client addresses and rate limits, configure log retention and
test recovery. Session sign-out removes the local token. It does not revoke
individual issued tokens on the server.

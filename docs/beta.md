# Entivra beta

## Registration

Registration stays open by default. To restrict a future beta, set
`ENTIVRA_INVITE_CODE` privately on the service and restart. For local
development, leave it unset for open registration or set it in your private
.env file to test invitations. Generate a random value with
`python -c "import secrets; print(secrets.token_urlsafe(24))"`.
Blank values, spaces and codes outside 16–128 visible ASCII characters
prevent startup.

Check `GET /status` for `"invite_required": true` before sharing access.
Send the code privately to selected testers. Anyone with the code can reuse
it to register. Rotate it and restart the service to block future signups
with the old code. Existing accounts retain access.

When enabled, the registration dialog asks for the code and API clients
must include `invite_code` in the JSON body of `POST /register`. Missing or
incorrect codes return HTTP 403. Never put the code in a URL or a public
repository. Sign-in does not require a code.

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

The expected revision is e2895a7c13d2. Back up existing databases first.
For a database at e82070b59662 run `python -m alembic upgrade head`.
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

The service is public once deployed. Check that /status reports invite_required as false for open registration. The setup runs
migrations before starting one API worker. It uses the default database
role for both migrations and runtime in the disposable beta. Keep automatic
deploys off until changes have passed the suite. After deployment check
/status, register a test account, generate a temporary license and verify
assignment, suspension, restoration and revocation before inviting testers.

Before production, use durable storage and backups, separate database roles,
verify proxy client addresses and rate limits, configure log retention and
test recovery. See [active sessions](access-tokens.md#active-sessions) for remote sign-out.

## Phase 12.3 — Verify an email address

Run `python -m alembic upgrade head` after backing up the database. Existing
and new accounts start unverified. Verification is optional and sign-in
continues to work without an email provider.

Configure RESEND_API_KEY and ENTIVRA_EMAIL_FROM privately on the server.
Use a sender authorized in Resend. The test sender only delivers to the
Resend account owner. Restart the service after setting these values.
Never put the key in frontend files, Git or screenshots.

From Account, choose Send verification code and enter the 12-character
code from the latest message. It expires after 15 minutes. Wait at least
60 seconds before requesting another code, including after a delivery
error. Each new request replaces the previous code. Confirmation is
bound to the signed-in account and its email. GET /me returns email_verified.
Only a digest and expiry are saved for a pending code.

Automated tests replace delivery with a local test double. Before enabling
for testers, check real delivery, expiry and resend with a mailbox you own.

## Phase 12.4 — Forgot password

Before signing out, verify your address under Account. Only previously
verified addresses can receive reset codes. Accounts created before email
verification was introduced must also complete that step. Recovery uses the
same private sender settings as verification.

Choose Sign in, then Forgot password. Enter your registered email and
paste the latest 20-character code. Enter the new password twice.
If you closed the dialog, choose I already have a code. After a reset,
sign in again. All earlier access tokens are invalidated.

POST /password/request accepts email. A 202 response does not confirm
delivery or account existence. Delivery runs in an in-process background
task with no automatic retries. Wait at least one minute before requesting
a replacement. If the provider is unconfigured the endpoint returns 503
for all addresses. POST /password/reset accepts email, code and new_password.
Codes expire after 15 minutes and are invalidated by replacement, successful
reset or a signed-in password change. Only a digest is stored. A successful
reset returns 204. Both routes use the existing single-worker request limits.
Before releasing, test delivery to a verified mailbox you control.

## Phase 12.6 — Authenticator app

Set a stable, separate ENTIVRA_FACTOR_KEY in the server environment. The
Blueprint generates one for a new service. For a local installation use
`python -c "import secrets; print(secrets.token_urlsafe(48))"`. Keep the
value private and back it up separately from the database. Do not replace
it during routine deploys. Changing it makes enrolled app secrets unreadable.
The status endpoint reports configuration presence, not successful delivery
or the validity of a key. Verify that the existing service has its key before
allowing enrollment.

In Account, choose Set up. Confirm your password and scan the private QR
code in an authenticator app or enter the manual key. Within ten minutes,
enter a fresh six-digit code and save all eight backup codes privately.
Each backup code works once. The codes are displayed only at enrollment.
Enabling and disabling sign out every existing session. Wait for the next
code after enrollment before signing in. Use another unused code to turn
the factor off. If you lose your phone, use your backup codes to sign in
and disable the old authenticator before pairing a new one. Reserve at
least two codes for that process. Password recovery keeps two-factor
authentication enabled.

POST /me/2fa/setup accepts password and returns setup, secret and a base64
SVG named qr. Never log these values. POST /me/2fa/enable accepts setup and
code. It returns backup_codes once. POST /login with a correct password and
a missing second factor returns 403 for an enrolled account. Repeat with
username, password and code. POST /me/2fa/disable requires password and code.
The login service accepts one adjacent 30-second time step on either side
for clock drift, and rejects steps at or before the last accepted counter.

## Phase 12.7 — Account deletion

Account → Delete account requires the current password, the exact phrase
DELETE followed by a space and the username, and a fresh factor or backup
code when enrolled. POST /me/delete accepts password, confirmation and,
if needed, code. It permanently deletes the account, all its applications,
licenses, features, assignments and sessions in one transaction. Externally
retained audit logs and backups have separate retention schedules.

## Upgrade checklist

1. Back up the database and check that the current migration is known.
2. Confirm the intended registration setting and the persistent factor key.
   Set the two sender variables privately to enable verification and recovery.
3. Run the disposable suite. It creates a test account and license on
   e82070b59662, migrates that sample to head and checks access. The full
   downgrade test runs only in the isolated temporary cluster.
4. Deploy the web service, then check /status and sign in again. Confirm
   that existing applications still appear. Use only a disposable account
   for deletion testing. Test mail in a real inbox before relying on recovery.
5. If deployment fails, avoid rolling back to a version without the second
   factor check once users have enrolled. Stop traffic and fix forward.

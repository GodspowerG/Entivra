# Access tokens

Before starting the updated backend, check these settings in your local
environment or private .env file.

- Set JWT_ALGORITHM to HS256.
- Set JWT_ACCESS_TOKEN_EXPIRE_MINUTES to an integer from 1 to 60. Use 15 for development.
- Keep JWT_SECRET_KEY private and stable across workers. Use a separate random key
  for each environment. The application checks for at least 32 bytes after trimming
  surrounding whitespace. To create a new value locally, run
  `python -c "import secrets; print(secrets.token_urlsafe(32))"` in a private terminal.
  Never commit the key or share the output.

Restart the API after configuration changes. Tokens issued before this update
will return 401. Sign in again using POST /login and send the new access_token
as a Bearer token to GET /me. Run migrations before starting the service.

The API requires the entivra issuer, entivra-api audience, access purpose,
user ID, issue time, expiry and token ID. Keep server clocks synchronized.
## Active sessions

Each sign-in creates a login_sessions row identified by the JWT identifier.
The bearer token itself is never saved there. Each protected request checks
the row, its owner, expiry and account version. Older tokens without a
matching row require a new sign-in. Expired rows are removed on later logins.

GET /me/sessions lists your active logins. The device name comes from the
browser and is only a hint. DELETE /me/sessions/current signs out this login.
DELETE /me/sessions/{session_id} removes a selected login belonging to you.
The endpoint returns 204 even for missing or unrelated sessions. An open tab
will notice remote sign-out when it next contacts the API. Closing a tab or
reloading discards the local token but the session may remain listed until
expiry. If sign-out cannot reach the server, the UI warns you.

## Account settings

Choose Account in the dashboard to review the username, email and join date.
Changing the password requires the current password and a different new one.
POST /me/password accepts current_password and new_password in a JSON body
with a bearer token. Success returns 204 and increments the account session
version in the same transaction. All earlier tokens fail on their next
authenticated request. Requests already in progress may still complete.
For forgotten passwords see the recovery instructions in beta.md.

Before deploying, back up the database and apply all migrations through the current head.
Existing users start at version zero. Tokens issued by older builds lack
the version claim, so everyone needs to sign in again. If rolling back to
the older token validator, rotate the signing key to invalidate old tokens.

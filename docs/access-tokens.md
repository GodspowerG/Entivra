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
as a Bearer token to GET /me. No database migration is required.

The API requires the entivra issuer, entivra-api audience, access purpose,
user ID, issue time, expiry and token ID. Keep server clocks synchronized.
Token IDs distinguish sessions. There is no per-session revocation store yet.
Signing out clears the client copy. A valid token can still be used until expiry
unless the password changes, the key rotates or the account is removed.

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

# Entivra landing page

Start the configured backend from the repository root with
`python -m uvicorn backend.main:app --port 8001`. Open
[the landing page](http://localhost:8001/) in a browser. The API still
returns the original JSON welcome message to clients that do not request HTML.
The frontend assets live in frontend/ and require no Node build.

The dashboard preview uses sample records. Adding an application there only
changes the current page. Registration and login use the real API. The account
dialog lists the signed-in user's applications. The access token stays in
memory until sign-out or reload. Signing out does not revoke the token on the
server. Administrative editing is outside this landing page.

## Desktop
![Desktop landing page](landing-desktop.webp)

## Mobile
![Mobile landing page](landing-mobile.webp)

## Registration and sign-in

![Create account on desktop](create-account.webp)

![Sign in on a mobile screen](sign-in.webp)

Registration keeps the username for sign-in and clears the password. If the
API returns a rate limit, the submit button counts down using Retry-After.
The account dialog checks the signed-in profile and applications on each
open. A 401 from either request clears the in-memory session and displays
the sign-in form again. The page does not refresh expired tokens silently.

### Browser regression checklist

Use an isolated test database. Open the registration form, submit empty
values, and check all three inline errors. Register a fresh username and
verify that the password is cleared. Try duplicate registration and check
the conflict message. Toggle password visibility, sign in with an incorrect
password, then sign in successfully. Confirm that the account dialog shows
the correct profile and excludes demo data. Close it, let the test session
expire and reopen Account. Check that sign-in is offered again. Sign back
in and sign out. Confirm that the login cooldown disables submission and
that switching dialogs does not erase the remaining wait.

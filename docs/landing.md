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

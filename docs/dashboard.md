# Developer dashboard

Sign in from the landing page. The preview is replaced by the signed-in
workspace, which loads GET /dashboard with a bearer token. The screenshots
below use records created in a disposable test database.

![Desktop dashboard](dashboard-desktop.webp)

- Search filters application names. Summary totals still cover all owned apps.
- Active licenses exclude expired, suspended and revoked licenses.
- Defined entitlements are features configured for the application.
  Assigned counts distinct features attached to at least one license,
  regardless of license status. This is a configuration count, not a
  verification of current customer access.
- Select a row for a summary. New application saves a name to the account.
  Refresh reloads the totals without reloading the browser tab.
- Sign out returns to the demo. Reloading the page clears the in-memory
  session. An expired session returns to sign-in on the next API request.

The Licenses and Entitlements tabs show counts grouped by application.
Individual record management is planned for later phases.

## Mobile
![Mobile dashboard](dashboard-mobile.webp)

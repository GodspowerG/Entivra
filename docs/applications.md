# Application management

Sign in and choose **New application** to create an application. Names can
contain up to 100 characters. The optional description accepts up to 2,000
characters. Select an application in the dashboard to see its details.

![Application details on desktop](application-desktop.webp)

Choose **Edit application** to rename the app or change its description.
Clear the description and save to remove it. Editing keeps the application
ID and existing license and entitlement relationships intact.

Deletion requires a separate confirmation showing the name and ID. Cancel
returns to the application without changing anything. Apps with licenses or
entitlements cannot be deleted, even if all licenses are suspended, expired
or revoked. The API checks this restriction independently of the interface.

Use **Back to dashboard** or the browser back button to return to the list.
The application view uses a URL fragment within the signed-in session.
Reloading clears the in-memory session. The public demo remains separate.

## Mobile

![Application details on mobile](application-mobile.webp)

## Browser checks

Use disposable records. Create an application with a description, rename it,
clear the description and confirm both changes in the list and detail view.
Check that a blank name is rejected. Cancel deletion once before confirming
it on the empty test app. Check that a linked application has deletion disabled.
Sign out from the detail view and sign in with a second account to confirm the
original details are gone.

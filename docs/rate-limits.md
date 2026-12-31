# Public API rate limits

Each client IP has a separate rolling 60-second window for each POST route.
The initial limits in backend/rate_limit.py are 10 requests for /login,
5 each for /register and /me/password, and 60 each for /licenses/verify and /entitlements/verify.
Email verification permits 3 requests at /me/email/request and 5 attempts at /me/email/confirm per minute per IP.
All attempts count, including invalid requests. Rejected attempts do not
extend the wait. On HTTP 429, wait the number of seconds in Retry-After
before trying again. Keep the form available and pause automatic retries.

## Deployment

Run one API worker for these limits. Each process keeps its own counters
and resets them on restart. Before scaling out, enforce shared limits at
the gateway or use a shared atomic store. Configure the server to trust
forwarded client addresses only from known reverse proxies. Clients behind
one public IP share a quota. Review limits against actual usage before release.

The middleware tracks up to 10,000 active IPs per route. At capacity, new
IPs receive 429 until space becomes available. Existing clients keep their
windows. Idle records expire after 60 seconds and are removed on the next
request to that route.

## Verification

Install requirements.txt and httpx, then run
`python -m unittest discover -s tests -v` from the repository root.

## Login attempts per username

The login route also allows five failed or pending password checks per
exact username in a rolling minute across IP addresses. The same rule
applies to unknown usernames. Successful authentication clears recorded
failures for that username. Database errors release the pending slot.
A blocked login returns 429 with Retry-After and does not extend the wait.
The independent IP limit still counts every request.

These in-memory limits can temporarily delay a legitimate user on a shared
account or IP. Monitor rejection rates and tune before deployment. The
username guard caps tracked entries at 10,000 and asks new clients to retry
after one second if full. Use a shared store before adding workers.
Password recovery permits 3 requests at /password/request and 5 attempts at /password/reset per minute per IP.

Each of /me/2fa/setup, /me/2fa/enable, /me/2fa/disable and /me/delete allows
five POSTs per IP per minute. The login endpoint retains its per-IP limit
and per-username guard. The code prompt and the follow-up each use one request.

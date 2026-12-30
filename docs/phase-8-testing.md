# Phase 8 validation and audit checks

Run from the repository root with Python 3.12 in a virtual environment.

```sh
python -m pip install -r requirements.txt httpx==0.29.0
python -m unittest discover -s tests -v
```

The default suite uses temporary SQLite tables with foreign keys enabled for
integration tests. It covers registration, login, protected resources, two
separate owners, license issuance, feature assignment, suspension, restoration,
revocation, request validation, throttling, token checks and audit redaction.

For PostgreSQL, set ENTIVRA_TEST_POSTGRES_URL in the test process to a private
postgresql+psycopg:// connection URL for a disposable test database with schema
creation permission. Run the same command. Each integration test creates an
isolated schema in a transaction and rolls it back. The suite creates tables
from ORM models. Alembic migration tests and concurrent database writes remain
separate release checks.

## API behavior

- Send positive integer IDs up to 2147483647. JSON IDs must be numbers.
- Use printable usernames without leading or trailing spaces for new accounts.
  Passwords retain spaces. A password made entirely of whitespace is invalid
  at registration.
- Descriptions accept up to 2,000 characters. PATCH requires at least one
  field. Send null to clear a description. Names cannot be null.
- Validation failures return 422 with at most ten errors. Database integrity
  conflicts return 409. Other SQLAlchemy failures return a generic 503.
- Use the X-Request-ID response header to correlate errors with audit events.

## Logging and rollout

The entivra.audit logger emits one JSON line to stderr for each API request
except successful home and status checks. Events include the UTC time,
request ID, route template, method, status, known actor ID, numeric resource
IDs from the path and outcome. A verification denial can have HTTP status 200,
so check the result field. The audit logger omits request bodies, credentials,
query strings, raw URLs and database exception details.

Configure log collection, access controls and retention in the deployment
environment. Review server and proxy access logs separately. Check the access
token and rate limit guides before deploying. No database migration is needed
for these changes.

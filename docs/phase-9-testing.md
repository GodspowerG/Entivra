# Phase 9 backend checks

Use Python 3.12 in a virtual environment from the repository root.
Install the packages with `python -m pip install -r requirements.txt httpx==0.29.0`.

## Fast checks

Run `python -m unittest discover -s tests -v`. With ENTIVRA_TEST_POSTGRES_URL
unset, the integration tests use SQLite. The suite also checks the OpenAPI
account responses and authentication requirements of every protected route.

## PostgreSQL checks

With PostgreSQL server binaries including initdb and pg_ctl on PATH, run
`python scripts/test_postgres.py` as an ordinary user. The runner was tested
on Linux with PostgreSQL 16.2. It needs a writable temporary directory and
a local TCP port. It creates a disposable database, generates temporary
credentials, and overrides the application and migration connection settings
in child processes. No existing database is needed.

The runner applies both migrations, checks for model drift, rolls the empty
schema back to base, and upgrades again. It reruns the standard suite with
PostgreSQL integration tables in temporary schemas. Six additional tests call
the API using the actual migrated tables and independent database sessions.
They exercise application changes, expiry and key storage, feature assignment
and removal, application boundaries, competing assignments, and revocation
during a concurrent status update. Run the wrapper only. The migrated API
module writes test records and is intended solely for the disposable cluster.

These checks use a local test role and FastAPI TestClient. They do not measure
production throughput, validate deployment permissions, or test browser flows.

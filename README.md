# Entivra

**Every identity. Every entitlement.**

Entivra is a dashboard and REST API for developers who need to issue software licenses and control which features each license unlocks. I built it to learn how access decisions travel from a browser through a Python API to PostgreSQL.

[Dashboard tour](docs/dashboard.md) · [Application management](docs/applications.md) · [Setup and testing](docs/beta.md) · [Render beta](https://entivra-beta.onrender.com/)

![Entivra license management screen with status and feature controls](docs/licenses.webp)

## Can a valid license still be denied access?

Yes. Consider a music app called BassCipher. A developer creates the feature `ai_transcription` and issues a license. The license can be valid before the developer assigns that feature. Entivra lets the developer change access without issuing another key.

| License state | Transcription assigned | License valid | Transcription authorized |
| --- | --- | --- | --- |
| Active and unexpired | No | Yes | No |
| Active and unexpired | Yes | Yes | Yes |
| Suspended, expired or revoked | Yes | No | No |

A client can ask Entivra for a decision with `POST /entitlements/verify`. The values below are illustrative. Use a test license for your own application.

```json
{
  "application_id": 1,
  "license_key": "ENT-REPLACE_WITH_TEST_KEY",
  "entitlement_code": "ai_transcription"
}
```

Example response for a valid license without that feature

```json
{"authorized": false, "message": "Access denied"}
```

Check the response body even when the HTTP status is 200. The calling application must enforce the result. For a license check alone, use `POST /licenses/verify` and read `valid`. Keep real keys out of URLs, logs, issues and screenshots.

## How it works

- **Dashboard** — HTML, CSS and JavaScript let owners register, manage applications, generate keys and assign features.
- **API** — FastAPI routes and Pydantic schemas handle requests. Protected routes check the signed-in user and resource ownership.
- **Database** — SQLAlchemy maps six PostgreSQL tables. Composite foreign keys prevent a license in one application from receiving a feature from another. Alembic tracks schema changes.
- **Account controls** — Argon2id password hashing, signed JWTs, revocable sessions, password changes, optional authenticator codes, single-use backup codes and account deletion.
- **License lifecycle** — Entivra displays a generated key once and stores its SHA-256 hash. Owners can suspend, restore or permanently revoke a license. Restoration does not extend its expiration.

## Run locally

Use Python 3.12 and an empty development PostgreSQL database. Create and activate a virtual environment.

```sh
git clone https://github.com/GodspowerG/Entivra.git
cd Entivra
python -m venv .venv
```

Activate with `.\.venv\Scripts\Activate.ps1` in Windows PowerShell or `source .venv/bin/activate` on macOS or Linux.

```sh
python -m pip install -r requirements.txt
```

Create a private `.env` in the project root. Replace the placeholders with local values. The migration role must be able to create tables and the application role needs access to them.

```dotenv
DB_HOST=localhost
DB_PORT=5432
DB_NAME=entivra
DB_USER=<local-application-role>
DB_PASSWORD=<local-password>
MIGRATION_DB_USER=<local-migration-role>
MIGRATION_DB_PASSWORD=<local-migration-password>
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15
JWT_SECRET_KEY=<random-signing-key>
ENTIVRA_FACTOR_KEY=<separate-random-encryption-key>
```

Run `python -c "import secrets; print(secrets.token_urlsafe(32))"` twice in a private terminal, once per key. Keep both values stable and private. Never commit your environment file.

```sh
python -m alembic upgrade head
python -m uvicorn backend.main:app --reload --port 8001
```

Open the [dashboard](http://localhost:8001/) or [interactive API docs](http://localhost:8001/docs). See [token settings](docs/access-tokens.md) and [rate limits](docs/rate-limits.md).

## Run the checks

Use a separate test environment with PostgreSQL binaries on your PATH. The runner creates a temporary database.

```sh
python -m pip install -r requirements.txt httpx==0.29.0 playwright==1.66.1
python -m playwright install chromium
python scripts/test_postgres.py --browser
```

The suite covers migrations, API behavior, application boundaries, concurrent requests and browser workflows. See [database integration tests](scripts/migrated_api.py) for examples.

## Project status and contributions

This is a completed portfolio project. Active development is paused. The Render deployment is a temporary beta with no uptime guarantee. Use sample data only. Email verification and password reset require a configured sender. In-memory rate limits assume one API worker.

Feedback and pull requests are welcome. Fork the repository, use a separate branch and describe the change and how you tested it. Please omit credentials and personal data.

## Author

[Godspower Government](https://github.com/GodspowerG) · Computer Science student

I used AI to study concepts, work through implementation choices, write and debug code, and assist with automated testing and deployment. I also tested the deployed dashboard manually.

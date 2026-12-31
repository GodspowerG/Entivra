# Entivra

**Every identity. Every entitlement.**

Entivra is a developer dashboard and REST API for managing software licenses and feature access.

It allows developers to manage their applications, issue software licenses, assign feature permissions, and verify customer access through a REST API.

[Landing page](docs/landing.md) · [Dashboard](docs/dashboard.md) · [Application management](docs/applications.md) · [Beta guide and setup](docs/beta.md)

![Entivra dashboard](docs/licenses.webp)

## Current Features

- User registration and authentication
- Account profile and password changes with automatic sign-out on all devices
- Active session management and remote sign-out
- Optional authenticator app and one-time backup codes
- Email verification and password recovery with a configured sender
- Account deletion with password and confirmation checks
- Argon2id password hashing
- JWT-based authentication
- Protected administrative endpoints
- Application management
- Software license generation and verification
- SHA-256 license key hashing
- License expiration, suspension, and revocation
- Entitlement management
- License-based feature assignments
- Feature-based authorization
- Multi-tenant resource isolation
- Database integrity constraints
- Alembic database migrations

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| FastAPI | REST API framework |
| PostgreSQL | Relational database |
| SQLAlchemy | Database ORM |
| Alembic | Database migrations |
| Pydantic | Request and response validation |
| PyJWT | JWT authentication |
| Argon2id | Password hashing |
| Git and GitHub | Version control |

## Database Architecture

Entivra uses six database tables:

- users
- applications
- licenses
- entitlements
- license_entitlements
- login_sessions

Composite foreign keys enforce application boundaries and prevent invalid license-entitlement relationships.

## API Documentation

Interactive API documentation is available through Swagger UI when the development server is running.

http://localhost:8001/docs

## Development Setup

Clone the repository and create a Python virtual environment.

Install dependencies:

`python -m pip install -r requirements.txt`

Configure PostgreSQL and the required environment variables locally. Database credentials and JWT secrets must not be committed to the repository.

Apply database migrations using an appropriately configured migration account:

`python -m alembic upgrade head`

Start the development server:

`python -m uvicorn backend.main:app --reload --port 8001`

## Beta release

The dashboard supports account registration, application management, license
issuance and status changes, and entitlement assignment. Read the
[beta guide](docs/beta.md) for local updates, PostgreSQL and browser testing,
Render deployment and release limitations.

## Developer

Godspower Government

Computer Science Student and Software Engineering Developer

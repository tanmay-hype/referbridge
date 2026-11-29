# ReferBridge

ReferBridge is a privacy-first platform for connecting job candidates with
employee referrers. This repository is being built in working, verifiable
increments; see [progress.md](./progress.md) for phase status and
[memory.md](./memory.md) for durable project invariants.

## Current status

Phases 1–3 provide the runnable foundation, account lifecycle, and candidate/
referrer onboarding. Phase 4 is underway: blind discovery and referral
requests are being added. See [progress.md](./progress.md) for phase status.

## Prerequisites

- Docker with the Compose plugin
- Node.js 20+
- Python 3.12+ and `uv`
- GNU Make (optional convenience wrapper)

## Quick start

1. Copy `.env.example` to `.env` and adjust local-only values if needed.
2. Start the API, web app, PostgreSQL, and Redis:

   ```sh
   make dev
   ```

3. Open <http://localhost:3000>. Check the API at
   <http://localhost:8000/api/v1/health>.
4. Open <http://localhost:8025> to inspect local verification and reset emails.
5. Stop the services with `make down`.

Create an account with `POST /api/v1/auth/register`, read its code in Mailpit,
and verify it with `POST /api/v1/auth/email-verification/confirm`. Auth routes,
request bodies, session-cookie/CSRF behavior, and rate limits are documented in
[docs/API.md](./docs/API.md).
After signing in, use `/onboarding` to create a candidate or referrer profile.
Referrers verify work-email access with a code delivered to that address; this
proves mailbox/domain control, not employment independently.
Candidates use `/candidate` for discovery and request tracking; referrers use
`/referrer` to review and decide on requests.

The MinIO, ClamAV, and Mailpit support services are behind the `support`
Compose profile so the initial development loop stays lightweight. They are
not wired into product flows yet.

## Local checks

```sh
make test
make integration-test
make lint
```

`make integration-test` requires the local Compose PostgreSQL and Redis
services. `make test` includes both focused auth tests and those service-backed
integration checks.

Without GNU Make, run the underlying checks directly:

```sh
cd backend && uv run --extra dev pytest
cd backend && uv run --extra dev ruff check app tests
cd backend && uv run --extra dev mypy app tests
cd backend && uv run --extra dev pip-audit
cd frontend && npm run lint && npm audit
```

See [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) for the initial architecture
and [docs/API.md](./docs/API.md) for the API baseline.

## Repository map

- `backend/` — Python API, domain modules, workers, and tests
- `frontend/` — Next.js App Router application
- `docs/` — architecture, security, privacy, API, and operational guidance
- `infra/` — container, reverse proxy, and operational assets

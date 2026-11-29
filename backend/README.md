# Backend

The API is a FastAPI application. Keep cross-cutting configuration and
security under `app/core/`, persistence primitives under `app/db/`, and
feature-specific routes, schemas, services, and models together under
`app/modules/<domain>/`. Add migrations, background jobs, and tests with the
feature that introduces them.

The empty module directories are intentional scaffolding; domain behavior is
delivered in the phases listed in `../progress.md`.

Authentication schema changes are managed with Alembic. Local Compose applies
`alembic upgrade head` before starting the API. Apply migrations with
`make migrate` while the local services are available. See
`../docs/API.md` for the auth endpoint and cookie contract.
